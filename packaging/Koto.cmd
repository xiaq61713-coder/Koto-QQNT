@echo off
setlocal
cd /d "%~dp0"
if not exist "runtime\python.exe" goto failed
if not exist "ready-1.18" (
  "runtime\python.exe" -B -I -X utf8 "setup.py"
  if errorlevel 1 goto failed
)
start "Koto 1.18" "%~dp0runtime\pythonw.exe" -B -I -X utf8 "%~dp0outputs\Koto\KotoStream.pyw"
exit /b 0

:failed
echo Setup failed. Check your network and extract the entire ZIP to a writable folder. Then retry.
pause
exit /b 1
