' butterfly downloader launcher - hidden, admin, opens web console
'
' Args:
'   no-guard  Skip starting a new guard (used by guard self-heal restarts)
'
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("Shell.Application")
Set wshShell = CreateObject("WScript.Shell")
scriptPath = fso.GetParentFolderName(WScript.ScriptFullName)

' --- 2026-12-12: whole orchestrator runs elevated (one UAC).
' Without this, the terminate loop below cannot kill an already-elevated instance,
' so a second double-click starts a duplicate that fails to bind port 2025.
rc = wshShell.Run("cmd /c net session >nul 2>&1", 0, True)
If rc <> 0 Then
    argLine = ""
    For i = 0 To WScript.Arguments.Count - 1
        argLine = argLine & " " & Chr(34) & WScript.Arguments.Item(i) & Chr(34)
    Next
    shell.ShellExecute "wscript.exe", Chr(34) & WScript.ScriptFullName & Chr(34) & argLine, scriptPath, "runas", 0
    WScript.Quit
End If

' exe filename
EXE_NAME = ChrW(34676) & ChrW(34678) & ChrW(21495) & ChrW(19979) & ChrW(36733) & ChrW(21161) & ChrW(25163) & ".exe"

skipGuard = False
For i = 0 To WScript.Arguments.Count - 1
    If LCase(WScript.Arguments.Item(i)) = "no-guard" Then
        skipGuard = True
    End If
Next

Set wmi = GetObject("winmgmts:\\.\root\cimv2")
Set allProcs = wmi.ExecQuery("SELECT * FROM Win32_Process")
For Each p In allProcs
    If p.Name = EXE_NAME Then p.Terminate()
Next
WScript.Sleep 500

shell.ShellExecute scriptPath & "\" & EXE_NAME, "", scriptPath, "runas", 0
WScript.Sleep 3000

Set check = wmi.ExecQuery("SELECT * FROM Win32_Process")
procsAlive = False
For Each p In check
    If p.Name = EXE_NAME Then
        procsAlive = True
        Exit For
    End If
Next
If Not procsAlive Then
    If Not skipGuard Then
        MsgBox "butterfly downloader failed to start. Possible causes: UAC denied, or blocked by antivirus.", 48, "butterfly-downloader"
    End If
    WScript.Quit
End If

If Not skipGuard Then
    ' 辉哥 2026-09-09：不再自动打开浏览器控制台。微信视频页点「下载」即可，控制台仅供备用/看进度，需要时手动访问 http://127.0.0.1:2025/console
    guardRunning = False
    Set guardProcs = wmi.ExecQuery("SELECT * FROM Win32_Process WHERE Name='wscript.exe'")
    For Each gp In guardProcs
        If Not IsNull(gp.CommandLine) Then
            If InStr(LCase(gp.CommandLine), "guard.vbs") > 0 Then
                guardRunning = True
                Exit For
            End If
        End If
    Next
    If Not guardRunning Then
        wshShell.Run "wscript.exe """ & scriptPath & "\guard.vbs""", 0, False
    End If
End If
