# Copies only what belongs in the PUBLIC repository into a new, empty folder, ready for `git init`.
# Usage:  powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build\prepare-public-repo.ps1 -Target C:\Temp\airstint-public
param([Parameter(Mandatory=$true)][string]$Target)
$ErrorActionPreference = 'Stop'
$src = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
if ((Test-Path -LiteralPath $Target) -and (Get-ChildItem -LiteralPath $Target -Force | Select-Object -First 1)) { throw "$Target must be empty or not exist." }
$null = New-Item -ItemType Directory -Force -Path $Target
$skipDirs = 'local-tools','.git','.build','__pycache__','design','Screenshots','screenshots','bin','obj','dotnet','release','package','data','hidmaestro-probe\layout-probe','docs\dev','assets\steering-wheel-reference','DirectInputCheck','git-import'
$skipFiles = '*.exe','*.zip','*.log','*.log.1','airstint-diagnostics.txt','settings.json','web-window.json','*-result.json','spike_*.py','*_probe.py','ffb_replay.py','*.blend*','dotnet-install.ps1','package-manifest.json','*.stop-*','.arg-*','Run-Headless-Checks.ps1','current-list.png'
$privateWheelArt = @('assets\SteeringWheel_.psd', 'assets\SteeringWheel_FullModule(GamePad&Labels).png', 'assets\SteeringWheel_FullModule(GamePad&NoLabels).png', 'assets\SteeringWheel_Simple&Rpm.png', 'assets\SteeringWheel_Simple.png')
$keepProbe = 'hidmaestro-probe\live-host'
Get-ChildItem -LiteralPath $src -Recurse -File -Force | ForEach-Object {
    $rel = $_.FullName.Substring($src.Length + 1)
    $parts = $rel.Split('\')
    $keepShots = $rel.StartsWith('docs\screenshots\', [StringComparison]::OrdinalIgnoreCase)    # the README's screenshots, rendered by the app
    if (-not $keepShots -and ($parts | Where-Object { $skipDirs -contains $_ })) { return }
    foreach ($d in $skipDirs) { if ($d.Contains('\') -and $rel.StartsWith($d + '\', [StringComparison]::OrdinalIgnoreCase)) { return } }
    if ($privateWheelArt -contains $rel) { return }
    if ($rel.StartsWith('hidmaestro-probe\') -and -not $rel.StartsWith($keepProbe + '\')) { return }
    $brandPack = $rel -like 'assets\branding\*.zip'                    # the start-up animation pack the app plays (brand_motion.py)
    foreach ($pattern in $skipFiles) { if ($_.Name -like $pattern -and -not $brandPack) { return } }
    $dest = Join-Path $Target $rel
    $null = New-Item -ItemType Directory -Force -Path (Split-Path $dest -Parent)
    Copy-Item -LiteralPath $_.FullName -Destination $dest
}
# the tests and the screenshots the README shows are kept; branding the app needs at runtime is under assets\branding
foreach ($f in 'LICENSE','CONTRIBUTING.md','THIRD-PARTY-NOTICES.md','CHANGELOG.md','README.md','steamvr\actions.json','steamvr\virtual-cockpit.vrmanifest','installer\Install-AIRSTINT-Wheel.cmd','scripts\build\release.ps1','assets\branding\airstint\startup-obsidian-120.zip','assets\wheels\airstint.png') {
    if (-not (Test-Path -LiteralPath (Join-Path $Target $f))) { throw "$f is missing from $Target." }
}
Write-Host "Copied to $Target. Review it, then:  git init -b main; git add .; git commit -m 'AIRSTINT 0.9.0'"
Write-Host 'Search it once for personal paths:  Select-String -Path (Get-ChildItem -Recurse -File).FullName -Pattern "<your project folder name>"'
