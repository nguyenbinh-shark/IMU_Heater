@echo off
setlocal
cd /d "%~dp0"
python -u bench\heat_cycles.py --cycles 20
set "HEAT_TEST_EXIT=%ERRORLEVEL%"
echo.
if "%HEAT_TEST_EXIT%"=="0" (
    echo Completed 20 cycles. Data and plots are in data\heat.
) else (
    echo Test stopped or could not start. Exit code: %HEAT_TEST_EXIT%
    echo Inspect the latest data\heat session, abort.json and final_off.json.
    echo A shutdown_error.txt means heater-off could not be verified.
)
pause
exit /b %HEAT_TEST_EXIT%
