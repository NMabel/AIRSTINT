$ErrorActionPreference = 'Stop'
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
if (-not ([Security.Principal.WindowsPrincipal]$identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Run this uninstaller as administrator.' }
. (Join-Path $PSScriptRoot 'Service-Protection.ps1')
$target = [IO.Path]::GetFullPath((Join-Path $env:ProgramFiles 'AIRSTINT Wheel Service'))
if (Test-Path -LiteralPath $target) {
    $resolved = (Resolve-Path -LiteralPath $target).ProviderPath
    if (-not $resolved.Equals($target,[StringComparison]::OrdinalIgnoreCase) -or (Split-Path $resolved -Leaf) -ne 'AIRSTINT Wheel Service') { throw 'Unexpected uninstall path.' }
    Assert-ProtectedTree $target
}
$service = Get-Service AirstintWheelService -ErrorAction SilentlyContinue
if ($service) {
    Stop-Service AirstintWheelService
    $service.WaitForStatus('Stopped',[TimeSpan]::FromSeconds(30))
    $service.Dispose()
    & sc.exe delete AirstintWheelService
    if ($LASTEXITCODE) { throw 'Service registration removal failed.' }
}
if (Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $target -Recurse -Force }
Write-Host 'AIRSTINT Wheel Service removed. Shared HIDMaestro drivers were preserved.'
