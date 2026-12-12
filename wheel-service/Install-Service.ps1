param([Parameter(Mandatory=$true)][string]$AllowedUserSid)
$ErrorActionPreference = 'Stop'
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
if (-not ([Security.Principal.WindowsPrincipal]$identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Run this installer as administrator.' }
$userSid = New-Object Security.Principal.SecurityIdentifier($AllowedUserSid)
$null = $userSid.Translate([Security.Principal.NTAccount])
$target = Join-Path $env:ProgramFiles 'AIRSTINT Wheel Service'
$package = Join-Path $PSScriptRoot 'package'
$manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'package-manifest.json') -Raw | ConvertFrom-Json
. (Join-Path $PSScriptRoot 'Service-Protection.ps1')
# Verify all payloads before modifying the installed service.
foreach ($entry in $manifest) {
    $source = [IO.Path]::GetFullPath((Join-Path $package $entry.path))
    if (-not $source.StartsWith($package + '\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Invalid manifest path.' }
    if ((Get-Item -LiteralPath $source).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Linked payload refused.' }
    if ((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash -ne $entry.sha256) { throw "Payload hash mismatch: $($entry.path)" }
}
if (Test-Path -LiteralPath $target) { Assert-ProtectedTree $target }
else {
    $null = New-Item -ItemType Directory -Path $target
    $acl = New-Object Security.AccessControl.DirectorySecurity
    $acl.SetAccessRuleProtection($true,$false)
    $acl.SetOwner((New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')))
    foreach ($sid in @('S-1-5-18','S-1-5-32-544')) {
        $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule((New-Object Security.Principal.SecurityIdentifier($sid)),'FullControl','ContainerInherit,ObjectInherit','None','Allow')))
    }
    $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule((New-Object Security.Principal.SecurityIdentifier('S-1-5-32-545')),'ReadAndExecute','ContainerInherit,ObjectInherit','None','Allow')))
    Set-Acl -LiteralPath $target -AclObject $acl
}
$service = Get-Service AirstintWheelService -ErrorAction SilentlyContinue
if ($service) { Stop-Service AirstintWheelService; $service.WaitForStatus('Stopped',[TimeSpan]::FromSeconds(30)) }
# Copy only manifest entries to the fixed protected destination.
foreach ($entry in $manifest) {
    $destination = Join-Path $target $entry.path
    $null = New-Item -ItemType Directory -Force -Path (Split-Path $destination -Parent)
    Copy-Item -LiteralPath (Join-Path $package $entry.path) -Destination $destination -Force
    if ((Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash -ne $entry.sha256) { throw 'Installed payload verification failed.' }
}
[IO.File]::WriteAllText((Join-Path $target 'allowed-user.sid'),$userSid.Value)
$null = New-Item -ItemType Directory -Force -Path (Join-Path $target 'data')
Assert-ProtectedTree $target
if (-not $service) {
    New-Service -Name AirstintWheelService -BinaryPathName ('"'+(Join-Path $target 'AirstintWheelService.exe')+'"') -DisplayName 'AIRSTINT Wheel Service' -StartupType Automatic | Out-Null
}
# Let the allowed user start and stop the service without a Windows prompt (query, start, stop, interrogate and read the rules; nothing that changes it).
$sd = ((sc.exe sdshow AirstintWheelService) | Where-Object { $_ -match '^D:' }) -join ''
if ($sd -and ($sd -notmatch [regex]::Escape($userSid.Value))) {
    $sd = [regex]::Replace($sd, '^(D:(?:[A-Z]+)?)', ('$1(A;;LCRPWPLORC;;;' + $userSid.Value + ')'))
    sc.exe sdset AirstintWheelService $sd | Out-Null
}
Start-Service AirstintWheelService
(Get-Service AirstintWheelService).WaitForStatus('Running',[TimeSpan]::FromSeconds(15))
Write-Host 'AIRSTINT Wheel Service installed and running.'
