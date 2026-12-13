param()
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$env:TEMP = Join-Path $project '.build'
$env:TMP = $env:TEMP
$env:NUGET_PACKAGES = Join-Path $project '.build\nuget'
$env:NUGET_HTTP_CACHE_PATH = Join-Path $project '.build\nuget-http'
$dotnet = Join-Path $project 'hidmaestro-probe\dotnet\dotnet.exe'
if (-not (Test-Path -LiteralPath $dotnet)) { $found = Get-Command dotnet -ErrorAction SilentlyContinue; if ($found) { $dotnet = $found.Source } }   # a public clone has no local SDK folder: use the installed .NET 10 SDK
$package = Join-Path $PSScriptRoot 'package'
& $dotnet publish (Join-Path $PSScriptRoot 'AirstintWheelService.csproj') -c Release -r win-x64 --self-contained true -o $package
if ($LASTEXITCODE) { throw 'Service publish failed.' }
& $dotnet publish (Join-Path $project 'hidmaestro-probe\live-host\live-host.csproj') -c Release -r win-x64 --self-contained true -p:AssemblyName=AirstintWheelHost -o (Join-Path $package 'host')
if ($LASTEXITCODE) { throw 'Wheel host publish failed.' }
Get-ChildItem -LiteralPath $package -File -Recurse | ForEach-Object {
    [pscustomobject]@{path=$_.FullName.Substring($package.Length+1);sha256=(Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash}
} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'package-manifest.json') -Encoding UTF8
Write-Host 'Service package ready.'
