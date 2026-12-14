param(
    [ValidateSet('Package','Prerelease','Release')][string]$Mode,
    [string]$Tag,
    [string]$NotesPath,
    [switch]$ConfirmUpload,
    [switch]$ReplaceExisting
)
$ErrorActionPreference = 'Stop'
function Select-MenuItem([string]$Title, [string[]]$Items) {
    if (-not $Items.Count) { throw 'No choices are available.' }
    Write-Host "`n$Title" -ForegroundColor Cyan
    if ([Console]::IsInputRedirected -or [Console]::IsOutputRedirected) {
        for ($i = 0; $i -lt $Items.Count; $i++) { Write-Host "  $($i + 1). $($Items[$i])" }
        do { $choice = Read-Host "Choose 1-$($Items.Count)"; $number = 0 } while (-not [int]::TryParse($choice, [ref]$number) -or $number -lt 1 -or $number -gt $Items.Count)
        return ($number - 1)
    }
    Write-Host '  Use the arrow keys and Enter. Press Esc to cancel.' -ForegroundColor DarkGray
    $selected = 0
    $visible = [Math]::Min(8, $Items.Count)
    # Reserve the rows first: if the console is at the bottom, this scrolls it
    # before we record the coordinates used for every subsequent redraw.
    for ($i = 0; $i -lt $visible; $i++) { [Console]::WriteLine() }
    $start = [Console]::CursorTop - $visible
    do {
        $first = [Math]::Min([Math]::Max(0, $selected - $visible + 1), $Items.Count - $visible)
        for ($i = $first; $i -lt ($first + $visible); $i++) {
            [Console]::SetCursorPosition(0, $start + $i - $first)
            $prefix = if ($i -eq $selected) { ' > ' } else { '   ' }
            $line = $prefix + $Items[$i]
            $width = [Math]::Max(1, [Console]::BufferWidth - 1)
            if ($line.Length -gt $width) { $line = $line.Substring(0, $width) }
            if ($i -eq $selected) { Write-Host $line.PadRight($width) -ForegroundColor Cyan -NoNewline } else { Write-Host $line.PadRight($width) -NoNewline }
        }
        $key = [Console]::ReadKey($true).Key
        if ($key -eq 'UpArrow') { $selected = ($selected - 1 + $Items.Count) % $Items.Count }
        if ($key -eq 'DownArrow') { $selected = ($selected + 1) % $Items.Count }
        if ($key -eq 'Escape') { throw 'Upload cancelled.' }
    } until ($key -eq 'Enter')
    [Console]::SetCursorPosition(0, $start + $visible)
    return $selected
}
$project = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
Set-Location -LiteralPath $project
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { throw 'GitHub CLI (gh) is required.' }
& gh auth status
if ($LASTEXITCODE -ne 0) { throw 'GitHub authentication failed.' }
if (-not $Mode) {
    $selection = Select-MenuItem 'What would you like to do?' @('Upload the ZIP to an existing release', 'Create a pre-release', 'Create a full release')
    $Mode = @('Package', 'Prerelease', 'Release')[$selection]
}
$match = Select-String -LiteralPath (Join-Path $project 'src\launcher.py') -Pattern "^VERSION = '([^']+)'"
if (-not $match) { throw 'Version not found.' }
$version = $match.Matches[0].Groups[1].Value
if (-not $Tag -and $Mode -eq 'Package') {
    $json = & gh release list --repo NMabel/AIRSTINT --limit 100 --json tagName,name,isPrerelease,isDraft
    if ($LASTEXITCODE -ne 0) { throw 'Could not load releases from GitHub.' }
    $releases = @($json | ConvertFrom-Json)
    if (-not $releases.Count) { throw 'No existing releases found. Choose to create a release instead.' }
    $labels = @($releases | ForEach-Object {
        $kind = if ($_.isDraft) { 'Draft' } elseif ($_.isPrerelease) { 'Pre-release' } else { 'Release' }
        "$($_.tagName)  |  $kind  |  $($_.name)"
    })
    $Tag = $releases[(Select-MenuItem 'Choose an existing GitHub release' $labels)].tagName
}
if (-not $Tag) { $Tag = Read-Host "New GitHub release tag (for example v$version)" }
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
$replace = $false
if ($Mode -eq 'Package') {
    $existingJson = & gh release view $Tag --repo NMabel/AIRSTINT --json assets
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect existing release assets.' }
    $existing = $existingJson | ConvertFrom-Json
    $namesToUpload = @([IO.Path]::GetFileName($zip), [IO.Path]::GetFileName($shaFile))
    $conflicts = @($existing.assets | Where-Object { $_.name -in $namesToUpload })
    if ($conflicts.Count) {
        Write-Host "`nThese assets already exist and must be replaced:" -ForegroundColor Yellow
        $conflicts | ForEach-Object { Write-Host "  $($_.name)" }
        Write-Host 'GitHub removes the old assets before uploading replacements. A failed upload may leave them missing.' -ForegroundColor Yellow
        if (-not $ReplaceExisting) {
            if ($ConfirmUpload) { throw 'Existing assets require explicit -ReplaceExisting authorization.' }
            $choice = Select-MenuItem 'Replace the existing assets?' @('No, cancel upload', 'Yes, replace the listed assets')
            if ($choice -ne 1) { throw 'Upload cancelled; existing assets were not changed.' }
        }
        $replace = $true
        Write-Host 'Check the release notes after uploading: their checksum text is not updated automatically.' -ForegroundColor Yellow
    }
}
if (-not $ConfirmUpload) {
    $answer = Read-Host 'Type UPLOAD to publish these files'
    if ($answer -cne 'UPLOAD') { throw 'Upload cancelled.' }
}
if ($Mode -eq 'Package') {
    $uploadArgs = @('release', 'upload', $Tag, $zip, $shaFile, '--repo', 'NMabel/AIRSTINT')
    if ($replace) { $uploadArgs += '--clobber' }
    & gh @uploadArgs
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
