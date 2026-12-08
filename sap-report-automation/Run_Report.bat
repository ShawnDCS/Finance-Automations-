@echo off
REM Double-click launcher for Windows.
REM First run sets up a private Python environment (.venv) in this folder; later runs reuse it.
setlocal
cd /d "%~dp0"
echo ==============================================
echo   SAP -^> Excel report automation
echo ==============================================

set "PY="
where py >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if not defined PY (
  where python >nul 2>&1
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo Python 3 is not installed. Install it from https://www.python.org/downloads/
  echo ^(tick "Add python.exe to PATH" during install^) and try again.
  pause & exit /b 2
)

if not exist ".venv\Scripts\python.exe" (
  echo First run: setting up the Python environment ^(about a minute^)...
  %PY% -m venv .venv
  if errorlevel 1 ( echo Could not create .venv & pause & exit /b 2 )
)

REM (Re)install packages only when requirements.txt changed
fc /b requirements.txt ".venv\requirements-installed.txt" >nul 2>&1
if errorlevel 1 (
  echo Installing / updating packages...
  ".venv\Scripts\python.exe" -m pip install -q --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
  if errorlevel 1 ( echo Package install failed - check your internet / proxy connection. & pause & exit /b 2 )
  copy /y requirements.txt ".venv\requirements-installed.txt" >nul
)

echo.
set "PERIOD="
set /p "PERIOD=Report period YYYY-MM (leave blank for last month): "
echo.

if "%PERIOD%"=="" (
  ".venv\Scripts\python.exe" run_report.py --open
) else (
  ".venv\Scripts\python.exe" run_report.py --period "%PERIOD%" --open
)
set "CODE=%ERRORLEVEL%"

echo.
if "%CODE%"=="0" echo ^>^>^> DONE. Report saved in the 'output' folder.
if "%CODE%"=="1" echo ^>^>^> CHECKS FAILED. Report NOT delivered - see output\failed and the Checks sheet. See RUNBOOK.md.
if not "%CODE%"=="0" if not "%CODE%"=="1" echo ^>^>^> ERROR. Nothing was produced - see the message above and the latest file in 'logs'.
pause
exit /b %CODE%
