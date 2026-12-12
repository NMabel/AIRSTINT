using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Collections.Concurrent;
using System.Text.Json;
using HIDMaestro;

if (args.Length != 3 || !int.TryParse(args[0], out var port))
{
    Console.Error.WriteLine("usage: VirtualCockpitWheelHost <port> <service-secret> <ready-file>");
    return 2;
}
try
{
    return Run(args, port);
}
catch (Exception error)
{
    var message = error is InvalidOperationException && error.Message.Contains("previous life's", StringComparison.Ordinal)
        ? "The previous virtual wheel is still in use. Close F1 2013 (and any Windows controller Properties window), then start controls before reopening the game."
        : error is UnauthorizedAccessException
            ? "The wheel helper needs administrator approval. Approve the Windows elevation prompt when starting controls."
            : $"The wheel helper could not start: {error.Message}";
    try
    {
        File.WriteAllText(args[2] + ".error", message);
        File.WriteAllText(Path.Combine(Path.GetDirectoryName(Path.GetFullPath(args[2]))!, "wheel-host-error.log"), error.ToString());
    }
    catch (Exception) { /* Preserve the original error on stderr if logging is unavailable. */ }
    Console.Error.WriteLine(message);
    return 1;
}

static int Run(string[] args, int port)
{
// The secret belongs to the wheel service alone. It hands the wheel to each new owner by giving the host a fresh client token ("rekey"),
// so an app that lost the wheel (closed, crashed or replaced by a newer copy) can no longer drive it. The wheel itself keeps existing between
// owners, which is what lets a game that has it open keep it while the app restarts.
var secret = args[1];
var clientToken = Convert.ToHexString(System.Security.Cryptography.RandomNumberGenerator.GetBytes(32));
using var context = new HMContext();
context.LoadDefaultProfiles();
context.InstallDriver();
// What Windows makes of this (checked with a test device and DirectInput): steering is the Z axis, throttle the Slider and brake the Z rotation,
// so each is a bar of its own; the left thumbstick is X and Y (the cross box), the right one X and Y rotation; the two hats are POV 1 and 2.
// The state call can only fill one hat, so every report is written here (see Report) and sent raw.
var descriptor = new HidDescriptorBuilder().Joystick()
    .AddAxis(HMAxis.Wheel, 16, -32768, 32767)
    .AddAxis(HMAxis.Slider, 8)
    .AddAxis(HMAxis.Brake, 8)
    .AddAxis(HMAxis.X, 16, -32768, 32767)
    .AddAxis(HMAxis.Y, 16, -32768, 32767)
    .AddAxis(HMAxis.Rx, 16, -32768, 32767)
    .AddAxis(HMAxis.Ry, 16, -32768, 32767)
    .AddHat().AddHat().AddButtons(32).AddPidFfbBlock();
var profile = new HMProfileBuilder().Id("airstint-wheel-controller-v4").Name("AIRSTINT Wheel Controller")
    .Vendor("AIRSTINT").Vid(0x1209).Pid(0x5645).ProductString("AIRSTINT Wheel Controller")
    .ManufacturerString("AIRSTINT").Type("wheel").Connection("usb")
    .FromDescriptorBuilder(descriptor).Build();
var dataDirectory = Path.GetDirectoryName(Path.GetFullPath(args[2])) ?? Environment.CurrentDirectory;
HMController controller;
try { controller = CreateWhenFree(context, profile, dataDirectory); }
catch (Exception createError)
{
    // Say why in words the app can show (the service reads this file), instead of leaving only an exit code.
    HostLog(dataDirectory, $"could not create the wheel: {createError.Message}");
    var why = createError.Message.Contains("previous life's", StringComparison.Ordinal)
        ? "The previous AIRSTINT wheel is still open in another program (the Game Controllers window or a game). Close it, then start the controls again."
        : "The wheel could not be created: " + createError.Message;
    try { File.WriteAllText(args[2] + ".error", why); } catch (IOException) { }
    return 1;
}
try
{
controller.PublishPidPool(0x0400, 16, false, false);
var ffbTracePath = Path.Combine(Path.GetDirectoryName(Path.GetFullPath(args[2])) ?? Environment.CurrentDirectory, "ffb-output.log");
using var ffbTrace = new StreamWriter(new FileStream(ffbTracePath, FileMode.Create, FileAccess.Write, FileShare.Read));
var ffbPackets = new ConcurrentQueue<string>();
var feedbackPackets = new ConcurrentQueue<byte[]>();
controller.OutputReceived += (sender, packet) =>
{
    // Keep the HIDMaestro callback short; file I/O happens on the host loop.
    var line = $"{DateTimeOffset.UtcNow:O}\tseq={packet.SeqNo}\tsource={packet.Source}\treport=0x{packet.ReportId:X2}\tdata={Convert.ToHexString(packet.Data.Span)}";
    feedbackPackets.Enqueue(JsonSerializer.SerializeToUtf8Bytes(new { token = clientToken, kind="ffb", report=(int)packet.ReportId, source=packet.Source.ToString(), data=Convert.ToHexString(packet.Data.Span), seq=packet.SeqNo }));
    while (feedbackPackets.Count > 2048) feedbackPackets.TryDequeue(out _);
    ffbPackets.Enqueue(line);
    while (ffbPackets.Count > 2048) ffbPackets.TryDequeue(out _);
};
File.WriteAllText(args[2], "READY");
using var udp = new UdpClient(new IPEndPoint(IPAddress.Loopback, port));
udp.Client.ReceiveTimeout = 250;
var remote = new IPEndPoint(IPAddress.Any, 0);
IPEndPoint? feedbackPeer = null;
var lastHeartbeat = DateTime.MinValue;
var last = DateTime.UtcNow;
Console.WriteLine($"READY {port}");
while (true)
{
    try
    {
        var packet = udp.Receive(ref remote);
        using var doc = JsonDocument.Parse(packet);
        var root = doc.RootElement;
        if (!root.TryGetProperty("token", out var received)) continue;
        var presented = received.GetString();
        if (presented is not null && presented == secret)
        {
            if (root.TryGetProperty("stop", out var serviceStop) && serviceStop.GetBoolean()) break;
            if (root.TryGetProperty("rekey", out var rekey) && rekey.GetString() is { Length: 64 } fresh)
            {
                clientToken = fresh;
                feedbackPeer = null;
                while (feedbackPackets.TryDequeue(out _)) { }
                controller.SubmitRawReport(Neutral());
                last = DateTime.UtcNow;
                var ack = JsonSerializer.SerializeToUtf8Bytes(new { kind = "rekeyed", nonce = fresh });
                udp.Send(ack, ack.Length, new IPEndPoint(remote.Address, remote.Port));
                HostLog(dataDirectory, "wheel handed to a new owner");
            }
            continue;
        }
        if (presented is null || presented != clientToken) continue;
        feedbackPeer = new IPEndPoint(remote.Address, remote.Port);
        // An app that asks to stop only lets go of the wheel: it stays alive, neutral, for the games that have it open.
        if (root.TryGetProperty("stop", out var stop) && stop.GetBoolean()) { controller.SubmitRawReport(Neutral()); last = DateTime.UtcNow; continue; }
        var healthy = root.TryGetProperty("healthy", out var h) && h.GetBoolean();
        var steering = healthy ? Math.Clamp(root.GetProperty("steering").GetSingle(), -1f, 1f) : 0f;
        var throttle = healthy ? Math.Clamp(root.GetProperty("throttle").GetSingle(), 0f, 1f) : 0f;
        var brake = healthy ? Math.Clamp(root.GetProperty("brake").GetSingle(), 0f, 1f) : 0f;
        uint buttonMask = 0;
        if (healthy && root.TryGetProperty("buttons", out var buttonList) && buttonList.ValueKind == JsonValueKind.Array)
            foreach (var item in buttonList.EnumerateArray())
                if (item.TryGetInt32(out var button) && button >= 1 && button <= 32)
                    buttonMask |= 1u << (button-1);
        // The two hats (left pad, right pad): 0 centred, then 1 north (up) clockwise to 8 north-west.
        var hat = healthy && root.TryGetProperty("hat", out var hatJson) && hatJson.TryGetInt32(out var hatValue) && hatValue >= 0 && hatValue <= 8 ? hatValue : 0;
        var hat2 = healthy && root.TryGetProperty("hat2", out var hat2Json) && hat2Json.TryGetInt32(out var hat2Value) && hat2Value >= 0 && hat2Value <= 8 ? hat2Value : 0;
        var leftX = healthy && root.TryGetProperty("left_stick_x", out var leftXJson) ? Math.Clamp(leftXJson.GetSingle(), -1f, 1f) : 0f;
        var leftY = healthy && root.TryGetProperty("left_stick_y", out var leftYJson) ? Math.Clamp(leftYJson.GetSingle(), -1f, 1f) : 0f;
        var rightX = healthy && root.TryGetProperty("right_stick_x", out var rightXJson) ? Math.Clamp(rightXJson.GetSingle(), -1f, 1f) : 0f;
        var rightY = healthy && root.TryGetProperty("right_stick_y", out var rightYJson) ? Math.Clamp(rightYJson.GetSingle(), -1f, 1f) : 0f;
        controller.SubmitRawReport(Report(steering, throttle, brake, leftX, leftY, rightX, rightY, hat, hat2, buttonMask));
        last = DateTime.UtcNow;
    }
    catch (SocketException)
    {
        if ((DateTime.UtcNow - last).TotalSeconds > 0.5)
        {
            controller.SubmitRawReport(Neutral());
            last = DateTime.UtcNow;
        }
    }
    catch (Exception error) when (error is JsonException or InvalidOperationException or KeyNotFoundException or FormatException) { }
    if (feedbackPeer is not null)
    {
        while (feedbackPackets.TryDequeue(out var feedback)) udp.Send(feedback, feedback.Length, feedbackPeer);
        if ((DateTime.UtcNow-lastHeartbeat).TotalSeconds >= 0.1)
        {
            var heartbeat = JsonSerializer.SerializeToUtf8Bytes(new { token = clientToken, kind="ffb_heartbeat" });
            udp.Send(heartbeat, heartbeat.Length, feedbackPeer);
            lastHeartbeat = DateTime.UtcNow;
        }
    }
    var wroteTrace = false;
    while (ffbPackets.TryDequeue(out var traceLine))
    {
        ffbTrace.WriteLine(traceLine);
        wroteTrace = true;
    }
    if (wroteTrace) ffbTrace.Flush();
}
while (ffbPackets.TryDequeue(out var finalTraceLine)) ffbTrace.WriteLine(finalTraceLine);
ffbTrace.Flush();
try { File.Delete(args[2]); } catch (IOException) { }
return 0;
}
finally
{
    // Remove the wheel here, on purpose, while this process is still alive: the owner's own removal can still go ahead when a game
    // has the wheel open, while the removal of a dead owner's wheel cannot. How long it took is logged for the next investigation.
    var removal = Stopwatch.StartNew();
    try { controller.Dispose(); HostLog(dataDirectory, $"wheel removed in {removal.ElapsedMilliseconds} ms"); }
    catch (Exception error) { HostLog(dataDirectory, $"wheel removal failed after {removal.ElapsedMilliseconds} ms: {error.Message}"); throw; }
}
}

// The input report without its report id (the driver adds it; a report that carries its own comes out shifted by a byte): wheel i16, throttle u8, brake u8,
// X i16, Y i16, Rx i16, Ry i16, hat 1 u8, hat 2 u8, buttons u32. A hat is 0 north .. 7 north-west, anything else centred.
static byte[] Report(float steering, float throttle, float brake, float leftX, float leftY, float rightX, float rightY, int hat, int hat2, uint buttons)
{
    var bytes = new byte[18];
    var at = 0;
    void Signed(float value) { BitConverter.TryWriteBytes(bytes.AsSpan(at, 2), (short)Math.Round(Math.Clamp(value, -1f, 1f) * 32767f)); at += 2; }
    void Unsigned(float value) { bytes[at++] = (byte)Math.Round(Math.Clamp(value, 0f, 1f) * 255f); }
    Signed(steering); Unsigned(throttle); Unsigned(brake); Signed(leftX); Signed(leftY); Signed(rightX); Signed(rightY);
    bytes[at++] = hat is >= 1 and <= 8 ? (byte)(hat - 1) : (byte)0xFF;
    bytes[at++] = hat2 is >= 1 and <= 8 ? (byte)(hat2 - 1) : (byte)0xFF;
    BitConverter.TryWriteBytes(bytes.AsSpan(at, 4), buttons);
    return bytes;
}

static byte[] Neutral() => Report(0, 0, 0, 0, 0, 0, 0, 0, 0, 0);

static void HostLog(string directory, string text)
{
    try { File.AppendAllText(Path.Combine(directory, "host.log"), $"{DateTimeOffset.UtcNow:O} {text}\n"); }
    catch (Exception) { /* logging is best effort */ }
}

// A wheel left by an earlier owner is removed by Windows once the program holding it lets go (a game does when its reads fail).
// Wait for that for a little while instead of giving up on the first refusal.
static HMController CreateWhenFree(HMContext context, HMProfile profile, string dataDirectory)
{
    var waited = Stopwatch.StartNew();
    for (var attempt = 1; ; attempt++)
    {
        try
        {
            var created = context.CreateController(profile);
            if (attempt > 1) HostLog(dataDirectory, $"wheel created on attempt {attempt} after {waited.ElapsedMilliseconds} ms");
            return created;
        }
        catch (InvalidOperationException error) when (error.Message.Contains("previous life's", StringComparison.Ordinal) && waited.Elapsed < TimeSpan.FromSeconds(40))
        {
            if (attempt == 1) HostLog(dataDirectory, "an earlier wheel is still held open by a program; waiting for it to let go");
            Thread.Sleep(1000);
        }
    }
}
