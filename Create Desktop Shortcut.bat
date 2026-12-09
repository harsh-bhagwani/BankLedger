@echo off
rem Puts a "BankLedger" shortcut on your desktop and in the Start menu.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$here = (Get-Location).Path;" ^
  "$ws = New-Object -ComObject WScript.Shell;" ^
  "foreach ($dir in @([Environment]::GetFolderPath('Desktop'), (Join-Path ([Environment]::GetFolderPath('Programs')) ''))) {" ^
  "  $s = $ws.CreateShortcut((Join-Path $dir 'BankLedger.lnk'));" ^
  "  $s.TargetPath = Join-Path $env:WINDIR 'System32\wscript.exe';" ^
  "  $s.Arguments = '\"' + (Join-Path $here 'BankLedger.vbs') + '\"';" ^
  "  $s.WorkingDirectory = $here;" ^
  "  $s.IconLocation = (Join-Path $here 'assets\bankledger.ico');" ^
  "  $s.Description = 'BankLedger - bank statement analyser';" ^
  "  $s.Save() }"
if /i not "%1"=="quiet" (echo Shortcut created on your desktop and in the Start menu. & pause)
