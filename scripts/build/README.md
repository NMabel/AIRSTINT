# AIRSTINT build and public update tools

Double-click these files from this folder. Each keeps its window open and reports success or failure.

- **0-Build-EXE.bat** runs the full test suite, builds the current working tree, replaces the project-root `AIRSTINT.exe`, and checks it matches the build output.
- **1-Build-ZIP.bat** runs the full test suite, rebuilds the EXE and wheel service, replaces `.build\release\AIRSTINT-<version>.zip`, verifies its SHA-256 and checks required files and user-data exclusions. The matching `.sha256` file and the checksum line in the version's release notes are updated. This does not upload anything.
- **2-Publish-Public.bat** requires committed changes (the private generated diagnostics report is exempt) and uses the current committed HEAD. It runs the full tests, creates a filtered public snapshot, clones `NMabel/AIRSTINT` main, checks for private paths, verifies every snapshot file is staged (including the startup animation), and prints the public diff without pausing. Review the changes on screen or in `public-changes.diff` in the review folder, then answer `y` to push or `n` to cancel. It does not create a release, upload a zip or push the private repository. Review folders are under `.build\public-update-*`.
- **3-Upload-Release.bat** offers an arrow-key menu to upload assets to an existing GitHub release or create a pre-release or release. Select an existing release from the list, or enter a new tag and optional Markdown notes file. It checks the ZIP and checksum, displays the action and asks for confirmation, then uploads and verifies the assets. It does not update public source code or rebuild the ZIP.

For a complete release, use the numbered order. Step 0 is optional because step 1 also builds the EXE. After step 1, commit approved source and release-note changes before step 2: the public update requires a clean tree and publishes the committed snapshot.

Requirements: Windows, Git, GitHub CLI authenticated for `NMabel/AIRSTINT`, Python build environment in `.build\venv`, .NET SDK and the project's build dependencies. For the first build, run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build\build.ps1` to create the environment. A working headset is needed for the final VR check. These checks cannot prove the application is bug-free.

Before release, check version, changelog, README and release notes. Test the extracted ZIP on Windows and in a headset, verify its hash, then use 3-Upload-Release.bat or create the intended GitHub release separately. `release.ps1` replaces the ZIP for the current version. If GitHub already has assets with the same names, 3-Upload-Release.bat asks before replacing them. GitHub removes old assets before uploading replacements; a failed upload can leave them missing. Release notes are not updated automatically when replacing assets.

Underlying scripts: `build.ps1`, `release.ps1`, `prepare-public-repo.ps1`, `checked-build.ps1`, and `publish-public.ps1`. The release documentation in `docs\dev` includes historical version-specific instructions.
