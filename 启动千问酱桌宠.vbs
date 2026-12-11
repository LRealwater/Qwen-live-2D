Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
pyw = "F:\conda\pythonw.exe"
If Not fso.FileExists(pyw) Then pyw = "pythonw.exe"
cmd = """" & pyw & """ """ & baseDir & "\desktop-pet\qwen_pet.py"""
shell.Run cmd, 0, False
