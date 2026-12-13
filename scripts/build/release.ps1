# Builds the release zip: AIRSTINT.exe, the wheel service package, the installer, docs and a SHA-256 checksum.
# Run from the project folder:  powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build\release.ps1
param([switch]$SkipBuild)
$ErrorActionPreference = 'Stop'
$project = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$version = (Select-String -Path (Join-Path $project 'src\launcher.py') -Pattern "^VERSION = '([^']+)'").Matches[0].Groups[1].Value
if (-not $SkipBuild) {
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'build.ps1')
    if ($LASTEXITCODE) { throw 'build.ps1 failed.' }
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $project 'wheel-service\Build-Service.ps1')
    if ($LASTEXITCODE) { throw 'Build-Service.ps1 failed.' }
}
$out = Join-Path $project ".build\release\AIRSTINT-$version"
if (Test-Path -LiteralPath $out) { Remove-Item -LiteralPath $out -Recurse -Force }
$null = New-Item -ItemType Directory -Force -Path $out
Copy-Item -LiteralPath (Join-Path $project 'AIRSTINT.exe') -Destination $out
foreach ($f in 'actions.json','bindings_index.json','bindings_index_assign.json','virtual-cockpit.vrmanifest') {
    Copy-Item -LiteralPath (Join-Path $project "steamvr\$f") -Destination $out    # these sit beside the exe in the zip
}
Copy-Item -LiteralPath (Join-Path $project 'installer\Install-AIRSTINT-Wheel.cmd') -Destination $out    # zip root, beside wheel-service\
foreach ($f in 'README.md','LICENSE','THIRD-PARTY-NOTICES.md','CHANGELOG.md','CONTRIBUTING.md') {
    Copy-Item -LiteralPath (Join-Path $project $f) -Destination $out
}
Copy-Item -LiteralPath (Join-Path $project 'docs\OPERATIONS.md') -Destination $out
$svc = Join-Path $out 'wheel-service'
$null = New-Item -ItemType Directory -Force -Path $svc
foreach ($f in 'Install-Service.ps1','Uninstall-Service.ps1','Service-Protection.ps1','package-manifest.json','README.md') {
    Copy-Item -LiteralPath (Join-Path $project "wheel-service\$f") -Destination $svc
}
Copy-Item -LiteralPath (Join-Path $project 'wheel-service\package') -Destination (Join-Path $svc 'package') -Recurse
# a fresh install must not carry the developer's own settings or data
foreach ($leftover in 'settings.json','data','airstint.log') { $p = Join-Path $out $leftover; if (Test-Path $p) { Remove-Item $p -Recurse -Force } }
$zip = Join-Path $project ".build\release\AIRSTINT-$version.zip"
if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }
Compress-Archive -Path (Join-Path $out '*') -DestinationPath $zip
$hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash
"$hash  AIRSTINT-$version.zip" | Set-Content -LiteralPath "$zip.sha256" -Encoding ASCII
$notes = Join-Path $project "docs\releases\RELEASE-NOTES-$version.md"
if (Test-Path -LiteralPath $notes) {
    $text = [IO.File]::ReadAllText($notes)
    $pattern = '(?m)^(SHA-256 \(AIRSTINT-' + [regex]::Escape($version) + '\.zip\):[ \t]*)(?:TO BE FILLED BY release\.ps1|[0-9A-Fa-f]{64})[ \t]*\r?$'
    if ([regex]::IsMatch($text, $pattern)) {
        $text = [regex]::Replace($text, $pattern, { param($m) $m.Groups[1].Value + $hash })
        [IO.File]::WriteAllText($notes, $text, (New-Object Text.UTF8Encoding($false)))
        Write-Host "Filled the SHA-256 in $notes."
    } else { throw "No matching SHA-256 line in $notes; update the release notes before publishing." }
}
Write-Host "Release zip: $zip"
Write-Host "SHA-256: $hash"
