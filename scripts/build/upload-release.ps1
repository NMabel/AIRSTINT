param(
    [ValidateSet('Package','Prerelease','Release')][string]$Mode,
    [string]$Tag,
    [string]$NotesPath,
    [switch]$ConfirmUpload
)
$ErrorActionPreference = 'Stop'
$project = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
Set-Location -LiteralPath $project
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { throw 'GitHub CLI (gh) is required.' }
& gh auth status
if ($LASTEXITCODE -ne 0) { throw 'GitHub authentication failed.' }
if (-not $Mode) {
    Write-Host '1. Upload the ZIP to an existing release'
    Write-Host '2. Create a pre-release'
    Write-Host '3. Create a full release'
    $selection = Read-Host 'Choose 1, 2 or 3'
    $Mode = switch ($selection) { '1' { 'Package' } '2' { 'Prerelease' } '3' { 'Release' } default { throw 'Invalid choice.' } }
}
$match = Select-String -LiteralPath (Join-Path $project 'src\launcher.py') -Pattern "^VERSION = '([^']+)'"
if (-not $match) { throw 'Version not found.' }
$version = $match.Matches[0].Groups[1].Value
if (-not $Tag) { $Tag = Read-Host "GitHub release tag (for example v$version)" }
if ($Tag -notmatch '^v?[A-Za-z0-9][A-Za-z0-9._-]*$') { throw 'Invalid release tag.' }
$zip = Join-Path $project ".build\release\AIRSTINT-$version.zip"
$shaFile = "$zip.sha256"
if (-not (Test-Path -LiteralPath $zip) -or -not (Test-Path -LiteralPath $shaFile)) { throw 'Build the ZIP and checksum first using 1-Build-ZIP.bat.' }
$hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash
$recorded = (Get-Content -LiteralPath $shaFile -Raw).Trim().Split(' ')[0]
if ($hash -ne $recorded) { throw 'ZIP checksum does not match the checksum file.' }
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [IO.Compression.ZipFile]::OpenRead($zip)
try {
    $names = @($archive.Entries | ForEach-Object { $_.FullName.Replace('\','/') })
    foreach ($required in @('AIRSTINT.exe','actions.json','virtual-cockpit.vrmanifest','wheel-service/package-manifest.json')) {
        if ($required -notin $names) { throw "ZIP is missing $required" }
    }
} finally { $archive.Dispose() }
if ($Mode -ne 'Package' -and -not $NotesPath) {
    $hasNotes = Read-Host 'Do you have a Markdown release-notes file? (Y/N)'
    if ($hasNotes -match '^[Yy]') { $NotesPath = Read-Host 'Full path to the Markdown file' }
    elseif ($hasNotes -notmatch '^[Nn]') { throw 'Answer Y or N.' }
}
if ($NotesPath) {
    $NotesPath = (Resolve-Path -LiteralPath $NotesPath).Path
    if ([IO.Path]::GetExtension($NotesPath) -ne '.md') { throw 'Release notes must be a Markdown (.md) file.' }
    $notes = [IO.File]::ReadAllText($NotesPath)
    if ($notes -match 'SHA-256\s*\(' -and $notes -notmatch [regex]::Escape($hash)) { throw 'The Markdown checksum does not match the ZIP.' }
}
Write-Host "Repository: NMabel/AIRSTINT; action: $Mode; tag: $Tag"
Write-Host "ZIP: $zip; SHA-256: $hash"
if ($NotesPath) { Write-Host "Markdown: $NotesPath" }
if (-not $ConfirmUpload) {
    $answer = Read-Host 'Type UPLOAD to publish these files'
    if ($answer -cne 'UPLOAD') { throw 'Upload cancelled.' }
}
if ($Mode -eq 'Package') {
    & gh release upload $Tag $zip $shaFile --repo NMabel/AIRSTINT
} else {
    $argsList = @('release','create',$Tag,$zip,$shaFile,'--repo','NMabel/AIRSTINT','--title',"AIRSTINT $Tag")
    if ($Mode -eq 'Prerelease') { $argsList += '--prerelease' }
    if ($NotesPath) { $argsList += @('--notes-file',$NotesPath) } else { $argsList += @('--notes',"AIRSTINT $Tag. ZIP SHA-256: $hash") }
    & gh @argsList
}
if ($LASTEXITCODE -ne 0) { throw 'GitHub upload failed; inspect the release before retrying.' }
$result = & gh release view $Tag --repo NMabel/AIRSTINT --json url,isPrerelease,assets | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Could not verify the uploaded release.' }
if ($Mode -eq 'Prerelease' -and -not $result.isPrerelease) { throw 'GitHub release is not marked as a pre-release.' }
if ($Mode -eq 'Release' -and $result.isPrerelease) { throw 'GitHub release is marked as a pre-release.' }
foreach ($file in @($zip,$shaFile)) {
    $asset = @($result.assets | Where-Object { $_.name -eq [IO.Path]::GetFileName($file) })
    if ($asset.Count -ne 1 -or $asset[0].size -ne (Get-Item -LiteralPath $file).Length) { throw "Uploaded asset missing or wrong size: $file" }
    if ($asset[0].digest) {
        $localDigest = 'sha256:' + (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($asset[0].digest -ne $localDigest) { throw "Uploaded asset checksum mismatch: $file" }
    }
}
Write-Host "Verified release: $($result.url)"
