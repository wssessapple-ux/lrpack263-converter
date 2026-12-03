@echo off
chcp 65001 >nul
setlocal
set "TARGET=%~1"
if "%TARGET%"=="" set /p "TARGET=Drop the .jar/.zip here or paste its path, then press Enter: "
if "%TARGET%"=="" (
  echo No input.
  pause
  exit /b 1
)

where python >nul 2>nul
if not errorlevel 1 (
  python "%~dp0convert.py" "%TARGET%"
  goto done
)
where py >nul 2>nul
if not errorlevel 1 (
  py "%~dp0convert.py" "%TARGET%"
  goto done
)

echo Python was not found. Install Python 3.8+ and enable "Add python.exe to PATH".
pause
exit /b 1

:done
echo.
pause