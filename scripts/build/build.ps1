$ErrorActionPreference = 'Stop'
$project = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$build = Join-Path $project '.build'
$venv = Join-Path $build 'venv'
$python = Join-Path $venv 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    & python -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the build environment.' }
}
$previousSkip = $env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL
try {
    $env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL = 'true'
    $dotnet = Join-Path $project 'hidmaestro-probe\dotnet\dotnet.exe'
    if (-not (Test-Path -LiteralPath $dotnet)) { $found = Get-Command dotnet -ErrorAction SilentlyContinue; if ($found) { $dotnet = $found.Source } }   # a public clone has no local SDK folder: use the installed .NET 10 SDK
    $wheelHost = Join-Path $project 'hidmaestro-probe\live-host\live-host.csproj'
    if (-not (Test-Path -LiteralPath $dotnet)) { throw 'The .NET 10 SDK is required to build the HIDMaestro wheel host (install it, or put it in hidmaestro-probe\dotnet).' }
    & $dotnet build $wheelHost --configuration Release
    if ($LASTEXITCODE -ne 0) { throw 'HIDMaestro wheel host build failed.' }
    & $python -m pip install -r (Join-Path $project 'requirements-build.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Could not install build dependencies.' }
    & $python -m PyInstaller --noconfirm --onefile --windowed --name AIRSTINT `
        --collect-all openvr --collect-all vgamepad --collect-all moderngl --collect-all glcontext --collect-all webview `
        --add-data "$(Join-Path $project 'web');web" `
        --add-data "$(Join-Path $project 'assets\branding\airstint');assets/branding/airstint" `
        --add-data "$(Join-Path $project 'assets\wheels');assets/wheels" `
        --add-data "$(Join-Path $project 'assets\fonts');assets/fonts" `
        --icon (Join-Path $project 'assets\branding\airstint\app.ico') `
        --distpath (Join-Path $build 'dist') --workpath (Join-Path $build 'work') `
        --paths (Join-Path $project 'src') `
        --specpath $build (Join-Path $project 'src\launcher.py')
    if ($LASTEXITCODE -ne 0) { throw 'Executable build failed.' }
    Copy-Item -LiteralPath (Join-Path $build 'dist\AIRSTINT.exe') `
        -Destination (Join-Path $project 'AIRSTINT.exe') -Force
    $legacy = Join-Path $project 'Virtual-Cockpit.exe'
    if (Test-Path -LiteralPath $legacy) {
        $archive = Join-Path $build 'legacy'
        New-Item -ItemType Directory -Force -Path $archive | Out-Null
        $archivedExe = Join-Path $archive 'Virtual-Cockpit.exe'
        if (Test-Path -LiteralPath $archivedExe) {
            $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
            $archivedExe = Join-Path $archive "Virtual-Cockpit-$stamp.exe"
        }
        Move-Item -LiteralPath $legacy -Destination $archivedExe
        Write-Host "Archived the previous executable at $archivedExe."
    }
    Write-Host 'Built AIRSTINT.exe. Keep the files from the steamvr folder (manifest, actions, bindings) beside it, or leave it in the project folder: the app finds steamvr\\ there. AIRSTINT is portable: its data lives in the data folder beside the exe.'
} finally {
    $env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL = $previousSkip
}
