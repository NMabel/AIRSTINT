using System.Diagnostics;
using System.IO.Pipes;
using System.Net;
using System.Net.Sockets;
using System.Security.AccessControl;
using System.Security.Cryptography;
using System.Security.Principal;
using System.ServiceProcess;
using System.Text;
using System.Text.Json;

// The installer owns this directory and configuration. Clients supply no paths,
// executable names, command lines, ports, or driver descriptors.
ServiceBase.Run(new WheelService());

/// <summary>The one wheel host this service keeps alive. It owns the virtual wheel; apps only borrow it.</summary>
sealed class WheelHost
{
    public required Process Process { get; init; }
    public required int Port { get; init; }
    /// <summary>Known only to the service. Lets it rekey (hand the wheel to a new owner) or stop the host.</summary>
    public required string Secret { get; init; }
}

sealed class WheelService : ServiceBase
{
    CancellationTokenSource? lifetime;
    Task? worker;
    internal const string PipeName = @"ProtectedPrefix\Administrators\AIRSTINT.Wheel.v1";
    static readonly string DataRoot = Path.Combine(AppContext.BaseDirectory, "data");

    // A virtual wheel lives and dies with the process that created it, and a game that has it open keeps the removed device alive
    // (the same wheel cannot be created again until the game lets go). So the wheel is kept while an app is using it and for a short
    // grace afterwards (an app that restarts is handed the existing one under a fresh token). When no app has held it for IdleGrace
    // - it was closed, or it crashed - the wheel is removed, so the controller does not linger in Game Controllers. It is also
    // removed when this service stops.
    static readonly TimeSpan IdleGrace = TimeSpan.FromSeconds(15);
    static int sessionCount;                  // counts apps that asked for the wheel, so a delayed removal can tell whether anyone came back
    static WheelHost? host;
    static readonly SemaphoreSlim hostGate = new(1, 1);
    static readonly object ownerLock = new();
    static CancellationTokenSource? owner;
    static int liveInstances;
    static readonly List<Task> sessions = new();

    public WheelService() { ServiceName = "AirstintWheelService"; CanStop = true; AutoLog = true; }
    protected override void OnStart(string[] args)
    {
        // Invalid/missing configuration fails startup, rather than granting everyone access.
        var sid = new SecurityIdentifier(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "allowed-user.sid")).Trim());
        ProcessLifetime.Initialize();
        lifetime = new CancellationTokenSource();
        worker = Task.Run(() => Serve(sid, lifetime.Token));
    }
    protected override void OnStop()
    {
        lifetime?.Cancel();
        RequestAdditionalTime(45000);
        worker?.GetAwaiter().GetResult();
        StopHost().GetAwaiter().GetResult();
        lifetime?.Dispose();
    }
    static void Note(string text)
    {
        try { File.AppendAllText(Path.Combine(DataRoot, "service.log"), $"{DateTimeOffset.UtcNow:O} {text}\n"); }
        catch { }
    }
    static void Log(Exception error)
    {
        try { File.AppendAllText(Path.Combine(DataRoot, "service.log"), $"{DateTimeOffset.UtcNow:O} {error}\n"); }
        catch { /* Event/service failure handling must not depend on writable logging. */ }
    }
    static async Task Serve(SecurityIdentifier user, CancellationToken stop)
    {
        var acl = new PipeSecurity();
        acl.SetAccessRuleProtection(true, false);
        acl.AddAccessRule(new PipeAccessRule(new SecurityIdentifier(WellKnownSidType.LocalSystemSid, null), PipeAccessRights.FullControl, AccessControlType.Allow));
        acl.AddAccessRule(new PipeAccessRule(user, PipeAccessRights.ReadWrite, AccessControlType.Allow));
        // Network tokens must never use this local control channel.
        acl.AddAccessRule(new PipeAccessRule(new SecurityIdentifier(WellKnownSidType.NetworkSid, null), PipeAccessRights.FullControl, AccessControlType.Deny));
        while (!stop.IsCancellationRequested)
        {
            NamedPipeServerStream? pipe = null;
            try
            {
                // Only the very first instance claims the name (so nothing else can squat it); later ones join it. Several can
                // exist at once so that a newer app can connect while an older one is still being let go.
                var options = PipeOptions.Asynchronous | (Volatile.Read(ref liveInstances) == 0 ? PipeOptions.FirstPipeInstance : PipeOptions.None);
                pipe = NamedPipeServerStreamAcl.Create(PipeName, PipeDirection.InOut, 8, PipeTransmissionMode.Byte, options, 4096, 4096, acl);
                Interlocked.Increment(ref liveInstances);
                await pipe.WaitForConnectionAsync(stop);
            }
            catch (OperationCanceledException) when (stop.IsCancellationRequested)
            {
                if (pipe is not null) { pipe.Dispose(); Interlocked.Decrement(ref liveInstances); }
                break;
            }
            catch (Exception error)
            {
                Log(error);
                if (pipe is not null) { pipe.Dispose(); Interlocked.Decrement(ref liveInstances); }
                try { await Task.Delay(500, stop); } catch (OperationCanceledException) { break; }
                continue;
            }
            var connected = pipe;
            var task = Task.Run(async () =>
            {
                try { await Session(connected, stop); }
                catch (OperationCanceledException) { /* superseded by a newer app, or the service is stopping */ }
                catch (EndOfStreamException) { Note("the app holding the wheel disconnected"); }
                catch (Exception error) { Log(error); }
                finally { connected.Dispose(); Interlocked.Decrement(ref liveInstances); }
            });
            lock (sessions) { sessions.RemoveAll(t => t.IsCompleted); sessions.Add(task); }
        }
        Task[] pending;
        lock (sessions) pending = sessions.ToArray();
        await Task.WhenAny(Task.WhenAll(pending), Task.Delay(5000));
    }
    static async Task<byte> ReadByte(Stream pipe, CancellationToken stop, int timeoutSeconds)
    {
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(stop);
        deadline.CancelAfter(TimeSpan.FromSeconds(timeoutSeconds));
        var one = new byte[1];
        if (await pipe.ReadAsync(one, deadline.Token) != 1) throw new EndOfStreamException();
        return one[0];
    }
    static async Task Reply(Stream pipe, object value, CancellationToken stop)
    {
        var bytes = Encoding.UTF8.GetBytes(JsonSerializer.Serialize(value) + "\n");
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(stop);
        deadline.CancelAfter(TimeSpan.FromSeconds(5));
        await pipe.WriteAsync(bytes, deadline.Token);
        await pipe.FlushAsync(deadline.Token);
    }

    /// <summary>The running wheel host, starting one if there is none.</summary>
    static async Task<WheelHost> EnsureHost(CancellationToken stop)
    {
        await hostGate.WaitAsync(stop);
        try
        {
            if (host is not null && !host.Process.HasExited) return host;
            if (host is not null)
            {
                Note($"wheel host (pid {host.Process.Id}) is gone (code {host.Process.ExitCode}); starting a new one");
                host.Process.Dispose();
                host = null;
            }
            int port;
            using (var reservation = new UdpClient(new IPEndPoint(IPAddress.Loopback, 0)))
                port = ((IPEndPoint)reservation.Client.LocalEndPoint!).Port;
            var secret = Convert.ToHexString(RandomNumberGenerator.GetBytes(32));
            var ready = Path.Combine(DataRoot, "ready-" + Guid.NewGuid().ToString("N"));
            var start = new ProcessStartInfo(Path.Combine(AppContext.BaseDirectory, "host", "AirstintWheelHost.exe"))
            { UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = DataRoot };
            start.ArgumentList.Add(port.ToString()); start.ArgumentList.Add(secret); start.ArgumentList.Add(ready);
            var process = Process.Start(start) ?? throw new IOException("Could not launch the wheel host.");
            try
            {
                var deadline = Stopwatch.StartNew();
                while (!File.Exists(ready))
                {
                    if (File.Exists(ready + ".error")) throw new IOException(File.ReadAllText(ready + ".error"));
                    if (process.HasExited) throw new IOException($"Wheel host exited with code {process.ExitCode}.");
                    if (deadline.Elapsed > TimeSpan.FromSeconds(45)) throw new System.TimeoutException("Wheel creation timed out.");
                    await Task.Delay(100, stop);
                }
            }
            catch
            {
                // Before READY there is no wheel yet, so ending the host cannot leave one behind; after READY, let it remove its own.
                if (!process.HasExited && !File.Exists(ready)) { try { process.Kill(entireProcessTree: true); } catch { } }
                else await StopProcess(process, port, secret);
                process.Dispose();
                throw;
            }
            finally { try { File.Delete(ready); File.Delete(ready + ".error"); } catch { } }
            host = new WheelHost { Process = process, Port = port, Secret = secret };
            Note($"wheel host started (pid {process.Id}, port {port})");
            return host;
        }
        finally { hostGate.Release(); }
    }

    /// <summary>Hands the wheel to whoever holds <paramref name="token"/> and locks out every earlier owner.</summary>
    static async Task Rekey(WheelHost wheel, string token, CancellationToken stop)
    {
        using var udp = new UdpClient(new IPEndPoint(IPAddress.Loopback, 0));
        var message = JsonSerializer.SerializeToUtf8Bytes(new { token = wheel.Secret, rekey = token });
        for (var attempt = 0; attempt < 6; attempt++)
        {
            await udp.SendAsync(message, new IPEndPoint(IPAddress.Loopback, wheel.Port), stop);
            using var wait = CancellationTokenSource.CreateLinkedTokenSource(stop);
            wait.CancelAfter(TimeSpan.FromMilliseconds(600));
            try
            {
                var reply = await udp.ReceiveAsync(wait.Token);
                using var doc = JsonDocument.Parse(reply.Buffer);
                if (doc.RootElement.TryGetProperty("nonce", out var nonce) && nonce.GetString() == token) return;
            }
            catch (OperationCanceledException) when (!stop.IsCancellationRequested) { /* no answer yet: ask again */ }
            catch (JsonException) { }
        }
        throw new IOException("The wheel host did not accept the new session.");
    }

    static async Task Session(NamedPipeServerStream pipe, CancellationToken stop)
    {
        if (await ReadByte(pipe, stop, 5) != 1) return;
        using var mine = CancellationTokenSource.CreateLinkedTokenSource(stop);
        CancellationTokenSource? previous;
        lock (ownerLock) { previous = owner; owner = mine; sessionCount++; }
        if (previous is not null)
        {
            Note("a newer app took over the wheel; the previous owner was let go");
            try { previous.Cancel(); } catch (ObjectDisposedException) { }
        }
        WheelHost? wheel = null;
        try
        {
            wheel = await EnsureHost(mine.Token);
            var token = Convert.ToHexString(RandomNumberGenerator.GetBytes(32));
            await Rekey(wheel, token, mine.Token);
            await Reply(pipe, new { ok = true, protocol = 1, port = wheel.Port, token }, mine.Token);
            // The owning app keeps this connection alive; a crash/disconnect or lost heartbeat ends its session, and the
            // wheel goes back to neutral. The wheel itself stays for the games that have it open.
            while (!wheel.Process.HasExited && await ReadByte(pipe, mine.Token, 5) == 2) { }
        }
        catch (Exception error) when (error is not OperationCanceledException && error is not EndOfStreamException)
        {
            Log(error);
            try { await Reply(pipe, new { ok = false, error = error.Message }, stop); } catch { }
        }
        finally
        {
            bool stillOwner;
            lock (ownerLock) { stillOwner = ReferenceEquals(owner, mine); if (stillOwner) owner = null; }
            // Nobody may drive the wheel now. (If a newer app took over, it already holds the fresh token; leave it alone.)
            if (stillOwner && wheel is not null && !wheel.Process.HasExited && !stop.IsCancellationRequested)
            {
                try
                {
                    using var quick = new CancellationTokenSource(TimeSpan.FromSeconds(3));
                    await Rekey(wheel, Convert.ToHexString(RandomNumberGenerator.GetBytes(32)), quick.Token);
                }
                catch (Exception) { }
            }
            if (stillOwner && !stop.IsCancellationRequested) RemoveWhenUnused();
        }
    }

    /// <summary>After the owning app is gone: if nobody has asked for the wheel again within IdleGrace, remove it.</summary>
    static void RemoveWhenUnused()
    {
        int seen;
        lock (ownerLock) seen = sessionCount;
        _ = Task.Run(async () =>
        {
            try
            {
                await Task.Delay(IdleGrace);
                Note($"no app has held the wheel for {IdleGrace.TotalSeconds:0} s; removing it");
                await StopHost(() => { lock (ownerLock) return owner is null && sessionCount == seen; });
            }
            catch (Exception error) { Log(error); }
        });
    }

    /// <summary>Asks a host to remove its wheel and exit, giving it time: killing it first would leave the wheel behind.</summary>
    static async Task StopProcess(Process process, int port, string secret)
    {
        if (process.HasExited) return;
        using var udp = new UdpClient();
        var message = JsonSerializer.SerializeToUtf8Bytes(new { token = secret, stop = true });
        for (var i = 0; i < 3; i++)
            try { await udp.SendAsync(message, new IPEndPoint(IPAddress.Loopback, port)); } catch (SocketException) { }
        var stopping = Stopwatch.StartNew();
        using var grace = new CancellationTokenSource(TimeSpan.FromSeconds(20));
        try { await process.WaitForExitAsync(grace.Token); Note($"wheel host stopped cleanly in {stopping.ElapsedMilliseconds} ms"); }
        catch (OperationCanceledException)
        {
            if (!process.HasExited) { Note("wheel host did not stop within 20 s and was ended by force; its wheel may linger"); process.Kill(entireProcessTree: true); }
            await process.WaitForExitAsync();
        }
    }

    /// <summary>Stops the wheel host. With `onlyIf`, only when it still holds once the host gate is taken (an app may have come back meanwhile).</summary>
    static async Task StopHost(Func<bool>? onlyIf = null)
    {
        WheelHost? current;
        await hostGate.WaitAsync();
        try
        {
            if (onlyIf is not null && !onlyIf()) return;
            current = host; host = null;
        }
        finally { hostGate.Release(); }
        if (current is null) return;
        await StopProcess(current.Process, current.Port, current.Secret);
        current.Process.Dispose();
    }
}
