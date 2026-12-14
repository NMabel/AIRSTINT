@echo off
echo [2] Prepare the approved source for the public GitHub repository.
echo Runs tests and shows the changes for review before pushing.
setlocal
set "PSModulePath=%SystemRoot%\system32\WindowsPowerShell\v1.0\Modules;%ProgramFiles%\WindowsPowerShell\Modules;%USERPROFILE%\Documents\WindowsPowerShell\Modules"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0publish-public.ps1"
set "RESULT=%ERRORLEVEL%"
if "%RESULT%"=="2" (echo Public update cancelled.) else if not "%RESULT%"=="0" (echo Public update stopped. Exit code %RESULT%.) else (echo Public update completed.)
pause
exit /b %RESULT%
