@echo off
echo [1] Build and check the AIRSTINT release ZIP.
echo Runs the full tests, rebuilds the package, and verifies its checksum.
setlocal
set "PSModulePath=%SystemRoot%\system32\WindowsPowerShell\v1.0\Modules;%ProgramFiles%\WindowsPowerShell\Modules;%USERPROFILE%\Documents\WindowsPowerShell\Modules"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0checked-build.ps1" -Mode Zip
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (echo Package failed. Exit code %RESULT%.) else (echo ZIP build and checks passed.)
pause
exit /b %RESULT%
