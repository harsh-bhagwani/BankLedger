' Starts BankLedger silently (no console window) and opens it in your browser.
' If BankLedger is already running, it just opens the browser.
Set fso = CreateObject("Scripting.FileSystemObject")
here = fso.GetParentFolderName(WScript.ScriptFullName)
py = here & "\.venv\Scripts\pythonw.exe"
If Not fso.FileExists(py) Then
  MsgBox "BankLedger isn't installed yet." & vbCrLf & vbCrLf & "Double-click 'Install BankLedger.bat' first.", vbExclamation, "BankLedger"
  WScript.Quit 1
End If
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = here
sh.Run """" & py & """ -m bankledger", 0, False
