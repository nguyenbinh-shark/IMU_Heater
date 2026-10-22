@echo off
rem Package bench\monitor.py as dist\IMU_Heater_Monitor\IMU_Heater_Monitor.exe (needs PyInstaller).
rem The exe finds data\ by walking up from its own folder, so keep dist\ inside the repo
rem (or pick a log folder once with "Mo thu muc..."; it is remembered).
setlocal
cd /d "%~dp0"
python -m PyInstaller --noconfirm --clean --windowed --name IMU_Heater_Monitor ^
  --paths bench --distpath dist --workpath build\pyinstaller --specpath build\pyinstaller ^
  --exclude-module pandas --exclude-module scipy --exclude-module IPython --exclude-module pytest ^
  bench\monitor.py
if errorlevel 1 (
    echo Build failed.
    exit /b 1
)
echo.
echo Built dist\IMU_Heater_Monitor\IMU_Heater_Monitor.exe
