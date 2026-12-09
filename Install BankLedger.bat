@echo off
rem One-time setup: creates a private Python environment, installs BankLedger's
rem libraries (needs internet this once) and puts a BankLedger shortcut on your desktop.
cd /d "%~dp0"
echo.
echo  BankLedger setup
echo  ----------------
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% --version >nul 2>nul || (echo  Python 3.10 or newer is required: https://www.python.org/downloads/ & pause & exit /b 1)
if not exist ".venv\Scripts\python.exe" (
  echo  Creating environment...
  %PY% -m venv .venv || (echo  Could not create the environment. & pause & exit /b 1)
)
echo  Installing libraries...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || (echo  Installing failed. Check your internet connection and try again. & pause & exit /b 1)
call "%~dp0Create Desktop Shortcut.bat" quiet
echo.
echo  Done. Open BankLedger from the shortcut on your desktop.
echo.
pause
