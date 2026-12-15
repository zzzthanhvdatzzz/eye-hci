@echo off
setlocal
echo === Eye HCI - Iris Studio - Cai dat nhanh (Windows) ===

where py >nul 2>nul
if %errorlevel%==0 (
  set PYCMD=py -3
) else (
  set PYCMD=python
)

if not exist .venv (
  %PYCMD% -m venv .venv
)

call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

echo.
echo Cai dat hoan tat! Dang khoi chay Eye HCI - Iris Studio...
python step6_hci.py
pause
