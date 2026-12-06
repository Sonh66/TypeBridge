@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File ".\build.ps1"
if errorlevel 1 goto done
powershell -NoProfile -ExecutionPolicy Bypass -File tests\run-routing.ps1
if errorlevel 1 goto done
python tests\run_dynamic.py
if errorlevel 1 goto done
python tests\run_nested_dynamic.py
:done
echo.
echo Test report: tests\artifacts\report.json
echo Nested test report: tests\artifacts\nested-report.json
pause
