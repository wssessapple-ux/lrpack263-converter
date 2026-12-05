@echo off
chcp 65001 >nul
setlocal
set "INPUT=%~1"
set "TGT=%~2"
if "%TGT%"=="" set "TGT=neoforge263"

if "%INPUT%"=="" (
  echo Drop the .jar/.zip here, then press Enter.
  echo To pick a target, paste:  path\to\pack.zip fabric1211
  set /p "INPUT=Input: "
)

if "%INPUT%"=="" (
  echo No input.
  pause
  exit /b 1
)

echo Target: %TGT%

where python >nul 2>nul
if not errorlevel 1 (
  python "%~dp0convert.py" "%INPUT%" -t "%TGT%"
  goto done
)
where py >nul 2>nul
if not errorlevel 1 (
  py "%~dp0convert.py" "%INPUT%" -t "%TGT%"
  goto done
)

echo Python was not found. Install Python 3.8+ and enable "python.exe" in PATH.
pause
exit /b 1

:done
echo.
pause