@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0live2d-workflow"
set "PYTHONUTF8=1"
if exist ".zipzi-env\Scripts\python.exe" (
 set "P=.zipzi-env\Scripts\python.exe"
 goto run
)
where.exe py >nul 2>&1
if not errorlevel 1 (
 set "P=py"
 goto run
)
where.exe python >nul 2>&1
if errorlevel 1 (
 echo Python 3.10+ is optional. See the HTML guide or install Python to run scripts.
 goto end
)
set "P=python"
:run
"%P%" -B scripts\flow.py doctor
if errorlevel 1 goto end
"%P%" -B scripts\check_model.py "%~dp0示例成品\export\runtime"
:end
if /i not "%~1"=="--no-pause" pause
endlocal
