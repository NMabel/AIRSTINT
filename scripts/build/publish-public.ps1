# Prepare one reviewed public commit from the current committed private snapshot.
# This updates public source only; it does not create a GitHub Release.
$ErrorActionPreference = 'Stop'
$project = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
Set-Location -LiteralPath $project
foreach ($cmd in @('git','gh','tar','robocopy')) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { throw "$cmd is required." }
}
# The generated diagnostics report is private and never enters the public snapshot.
if (@(& git status --porcelain --untracked-files=all -- . ':(exclude)airstint-diagnostics.txt').Count -ne 0) { throw 'Commit or set aside all tracked and untracked changes before publishing (the private diagnostics report is exempt).' }
& gh auth status
if ($LASTEXITCODE -ne 0) { throw 'GitHub CLI authentication failed.' }
$python = Join-Path $project '.build\venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Build environment missing; run build.ps1 first.' }
& $python scripts\fast_tests.py --full
if ($LASTEXITCODE -ne 0) { throw 'Tests failed. Public update stopped.' }
$head = (& git rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Cannot identify the source commit.' }
$work = Join-Path $project ('.build\public-update-' + [guid]::NewGuid().ToString('N'))
$source = Join-Path $work 'source'
$snapshot = Join-Path $work 'snapshot'
$checkout = Join-Path $work 'public'
New-Item -ItemType Directory -Path $source -Force | Out-Null
$tar = Join-Path $work 'source.tar'
& git archive --format=tar -o $tar $head
if ($LASTEXITCODE -ne 0) { throw 'Could not archive the approved commit.' }
& tar -xf $tar -C $source
if ($LASTEXITCODE -ne 0) { throw 'Could not extract the approved commit.' }
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $source 'scripts\build\prepare-public-repo.ps1') -Target $snapshot
if ($LASTEXITCODE -ne 0) { throw 'Public snapshot preparation failed.' }
foreach ($forbidden in @('docs\dev','assets\steering-wheel-reference','airstint-diagnostics.txt','settings.json','data')) {
    if (Test-Path -LiteralPath (Join-Path $snapshot $forbidden)) { throw "Private item found in public snapshot: $forbidden" }
}
& git clone --single-branch --branch main https://github.com/NMabel/AIRSTINT.git $checkout
if ($LASTEXITCODE -ne 0) { throw 'Could not clone the public repository.' }
# Stage removals in the isolated clone; the full diff is reviewed before push.
Push-Location $checkout
try {
    $publicFiles = @(& git ls-files)
    if ($LASTEXITCODE -ne 0) { throw 'Could not list public files.' }
    $missing = @($publicFiles | Where-Object { -not (Test-Path -LiteralPath (Join-Path $snapshot $_)) })
    if ($missing.Count) {
        Write-Host 'Staging public files removed from the approved source snapshot:'
        $missing | ForEach-Object { Write-Host "  $_" }
        & git rm -- $missing
        if ($LASTEXITCODE -ne 0) { throw 'Could not stage removed public files.' }
    }
    & robocopy $snapshot $checkout /E /NFL /NDL /NJH /NJS /NP
    if ($LASTEXITCODE -ge 8) { throw 'Could not copy the public snapshot.' }
    & git add -A
    if ($LASTEXITCODE -ne 0) { throw 'Could not stage public files.' }
    & (Join-Path $PSScriptRoot 'verify-public-staging.ps1') -Snapshot $snapshot -Checkout $checkout
    & git diff --cached --check
    if ($LASTEXITCODE -ne 0) { throw 'Public diff has whitespace errors.' }
    & git diff --cached --quiet
    if ($LASTEXITCODE -eq 0) { Write-Host 'Public repository already matches the snapshot.'; exit 0 }
    if ($LASTEXITCODE -ne 1) { throw 'Could not inspect the public diff.' }
    Write-Host "`n=== Public update review ===" -ForegroundColor Cyan
    Write-Host "Source commit: $head"
    Write-Host "Destination: NMabel/AIRSTINT (main)"
    Write-Host "Review copy: $checkout"
    & git --no-pager diff --cached --stat
    if ($LASTEXITCODE -ne 0) { throw 'Could not show the public change summary.' }
    $diffFile = Join-Path $work 'public-changes.diff'
    Write-Host "`nFull changes (also saved to $diffFile):" -ForegroundColor Cyan
    & git --no-pager diff --cached --no-color | Tee-Object -FilePath $diffFile
    if ($LASTEXITCODE -ne 0) { throw 'Could not show the public changes.' }
    Write-Host "`n=== Ready to publish ===" -ForegroundColor Cyan
    Write-Host 'This pushes source to the public repository. It does not upload a release or ZIP.'
    do {
        $answer = (Read-Host 'Would you like to publish it now? [y/n]').Trim().ToLowerInvariant()
    } while ($answer -notin @('y', 'n'))
    if ($answer -eq 'n') { Write-Host "Publication cancelled. Review copy remains at $checkout"; exit 2 }
    & git commit -m "AIRSTINT public update" -m "Source commit: $head"
    if ($LASTEXITCODE -ne 0) { throw 'Public commit failed.' }
    & git push origin HEAD:main
    if ($LASTEXITCODE -ne 0) { throw "Push failed; public commit remains at $checkout" }
    Write-Host 'Public source update pushed. No release or asset was published.'
} finally { Pop-Location }
