param([Parameter(Mandatory=$true)][string]$Snapshot, [Parameter(Mandatory=$true)][string]$Checkout)
$ErrorActionPreference = 'Stop'
$snapshotRoot = (Resolve-Path -LiteralPath $Snapshot).Path.TrimEnd('\') + '\'
$required = 'assets/branding/airstint/startup-obsidian-120.zip'
if (-not (Test-Path -LiteralPath (Join-Path $snapshotRoot $required) -PathType Leaf)) { throw "Required animation missing from public snapshot: $required" }
Push-Location -LiteralPath $Checkout
try {
    $tracked = @(& git ls-files --cached)
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect staged public files.' }
    $staged = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach ($path in $tracked) { [void]$staged.Add($path.Replace('\','/')) }
    $missing = @(Get-ChildItem -LiteralPath $snapshotRoot -Recurse -File -Force | ForEach-Object {
        $relative = $_.FullName.Substring($snapshotRoot.Length).Replace('\','/')
        if (-not $staged.Contains($relative)) { $relative }
    })
    if ($missing.Count) {
        $missing | ForEach-Object { Write-Host "Not staged: $_" }
        throw 'Public snapshot contains files Git did not stage. Correct the ignore rules before publishing.'
    }
    Write-Host 'Verified every public snapshot file is staged, including the startup animation.'
} finally { Pop-Location }
