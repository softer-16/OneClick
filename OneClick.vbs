Option Explicit
Dim files, shell, root, python, script, quote, command
Set files = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
root = files.GetParentFolderName(WScript.ScriptFullName)
python = files.BuildPath(root, ".venv\Scripts\pythonw.exe")
script = files.BuildPath(root, "main.py")
quote = Chr(34)
If Not files.FileExists(python) Or Not files.FileExists(script) Then
    MsgBox "OneClick is incomplete. See README.md for setup.", vbExclamation, "OneClick"
    WScript.Quit 1
End If
command = quote & python & quote & " " & quote & script & quote
If WScript.Arguments.Count > 0 Then
    If LCase(WScript.Arguments(0)) = "/startup" Then command = command & " --startup"
End If
shell.Run command, 0, False
