@echo off
setlocal
set "P=%LOCALAPPDATA%\Programs\Python\Python313\pythonw.exe"
if exist "%P%" (
    start "Koto" "%P%" -B -I "%~dp0Koto\KotoNative.pyw"
) else (
    start "Koto" pyw.exe -3.13 -B -I "%~dp0Koto\KotoNative.pyw"
)
