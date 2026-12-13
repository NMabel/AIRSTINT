@echo off
echo [3] Upload the checked ZIP to a GitHub release.
echo Choose an existing release, a pre-release, or a full release.
setlocal
set "PSModulePath=%SystemRoot%\system32\WindowsPowerShell\v1.0\Modules;%ProgramFiles%\WindowsPowerShell\Modules;%USERPROFILE%\Documents\WindowsPowerShell\Modules"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0upload-release.ps1" %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (echo Upload stopped. Exit code %RESULT%.) else (echo Upload and verification completed.)
if "%~1"=="" pause
exit /b %RESULT%
