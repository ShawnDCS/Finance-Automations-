@echo off
REM Builds "Finance Report Automation\Finance Report Automation.exe" on Windows. NOT YET TESTED.
REM Run from this folder. Keep the built folder inside the project folder (next to config\).
setlocal
cd /d "%~dp0"
set "APP=Finance Report Automation"
if not exist ".venv\Scripts\python.exe" py -3 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install -q --upgrade pip
python -m pip install -q -r requirements.txt pyinstaller
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
pyinstaller --noconfirm --clean --log-level WARN --windowed --name "%APP%" ^
  --hidden-import src.specs.basic --hidden-import src.specs.pharma --hidden-import src.specs.group ^
  --collect-submodules src app.py
if exist "%APP%" rmdir /s /q "%APP%"
move "dist\%APP%" "%APP%" >nul
rmdir /s /q build dist
del "%APP%.spec"
echo Built: %CD%\%APP%\%APP%.exe
pause
