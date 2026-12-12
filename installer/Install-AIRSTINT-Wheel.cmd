@echo off
rem Installs the AIRSTINT Wheel Service (needed for the racing wheel output). Run once; Windows asks for permission.
rem Double-click this file. It needs the "wheel-service" folder beside it (the one in the AIRSTINT download).
setlocal
cd /d "%~dp0"
if not exist "wheel-service\Install-Service.ps1" (
  echo Cannot find wheel-service\Install-Service.ps1 next to this file.
  pause
  exit /b 1
)
for /f "tokens=2 delims=," %%S in ('whoami /user /fo csv /nh') do set "SID=%%~S"
if "%SID%"=="" (
  echo Could not read your Windows account.
  pause
  exit /b 1
)
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Asking Windows for permission to install the wheel service...
  powershell -NoProfile -Command "Start-Process -Verb RunAs -FilePath '%~f0' -ArgumentList '%SID%'"
  exit /b
)
if not "%~1"=="" set "SID=%~1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0wheel-service\Install-Service.ps1" -AllowedUserSid "%SID%"
echo.
pause
