@echo off
echo [0] Build and check the AIRSTINT executable.
echo Runs the full tests and replaces the project-root EXE.
setlocal
set "PSModulePath=%SystemRoot%\system32\WindowsPowerShell\v1.0\Modules;%ProgramFiles%\WindowsPowerShell\Modules;%USERPROFILE%\Documents\WindowsPowerShell\Modules"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0checked-build.ps1" -Mode Exe
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (echo Build failed. Exit code %RESULT%.) else (echo EXE build and checks passed.)
pause
exit /b %RESULT%
