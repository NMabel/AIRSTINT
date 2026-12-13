param([Parameter(Mandatory=$true)][ValidateSet('Exe','Zip')][string]$Mode)
$ErrorActionPreference = 'Stop'
$project = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
Set-Location -LiteralPath $project
$python = Join-Path $project '.build\venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Build environment not found. Run scripts\build\build.ps1 once to create it.' }
$existingExe = Join-Path $project 'AIRSTINT.exe'
if (Test-Path -LiteralPath $existingExe) {
    try { $file = [IO.File]::Open($existingExe, [IO.FileMode]::Open, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None); $file.Dispose() }
    catch { throw 'The existing AIRSTINT.exe is in use or cannot be replaced. Close AIRSTINT and try again.' }
}
Write-Host 'Running the full test suite...'
& $python scripts\fast_tests.py --full
if ($LASTEXITCODE -ne 0) { throw 'Tests failed. Build stopped.' }
if ($Mode -eq 'Exe') {
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'build.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'EXE build failed.' }
    $exe = Join-Path $project 'AIRSTINT.exe'
    $dist = Join-Path $project '.build\dist\AIRSTINT.exe'
    if (-not (Test-Path -LiteralPath $exe) -or (Get-Item -LiteralPath $exe).Length -eq 0) { throw 'Built EXE is missing or empty.' }
    if ((Get-FileHash -LiteralPath $exe).Hash -ne (Get-FileHash -LiteralPath $dist).Hash) { throw 'Project EXE differs from the build output.' }
    Write-Host "Verified EXE: $exe"
} else {
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'release.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Release build failed.' }
    $match = Select-String -LiteralPath (Join-Path $project 'src\launcher.py') -Pattern "^VERSION = '([^']+)'"
    if (-not $match) { throw 'Version not found.' }
    $version = $match.Matches[0].Groups[1].Value
    $zip = Join-Path $project ".build\release\AIRSTINT-$version.zip"
    $checksum = (Get-Content -LiteralPath "$zip.sha256" -Raw).Trim().Split(' ')[0]
    if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $checksum) { throw 'ZIP checksum mismatch.' }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [IO.Compression.ZipFile]::OpenRead($zip)
    try {
        $names = @($archive.Entries | ForEach-Object { $_.FullName.Replace('\','/') })
        foreach ($required in @('AIRSTINT.exe','actions.json','virtual-cockpit.vrmanifest','Install-AIRSTINT-Wheel.cmd','wheel-service/package-manifest.json')) {
            if ($required -notin $names) { throw "ZIP is missing $required" }
        }
        if (@($names | Where-Object { $_ -match '(^|/)(settings\.json|airstint\.log|data/)' }).Count) { throw 'ZIP contains user data or logs.' }
    } finally { $archive.Dispose() }
    Write-Host "Verified ZIP: $zip"
    Write-Host "SHA-256: $checksum"
}
