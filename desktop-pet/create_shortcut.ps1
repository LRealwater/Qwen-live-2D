$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$VbsPath = Join-Path $RepoRoot "启动千问酱桌宠.vbs"
$AvatarPng = Join-Path $RepoRoot "public\characters\ziyun\avatar.png"
$IcoPath = Join-Path $PSScriptRoot "qwen_pet.ico"

# Generate crisp .ico from Qwen-chan's avatar.png if Python PIL is available
$PyExe = if (Test-Path "F:\conda\python.exe") { "F:\conda\python.exe" } else { "python" }
if (Test-Path $AvatarPng) {
  & $PyExe -c "
from PIL import Image
im = Image.open(r'$AvatarPng').convert('RGBA')
im.save(r'$IcoPath', format='ICO', sizes=[(256,256),(128,128),(64,64),(48,48),(32,32),(16,16)])
" 2>$null
}

$DesktopDir = [Environment]::GetFolderPath("Desktop")
$LnkPath = Join-Path $DesktopDir "千问酱桌宠.lnk"
$Wsh = New-Object -ComObject WScript.Shell
$Shortcut = $Wsh.CreateShortcut($LnkPath)
$Shortcut.TargetPath = "wscript.exe"
$Shortcut.Arguments = "`"$VbsPath`""
$Shortcut.WorkingDirectory = $RepoRoot
$Shortcut.Description = "千问酱 Live2D 透明桌面宠物"
if (Test-Path $IcoPath) {
  $Shortcut.IconLocation = "$IcoPath,0"
}
$Shortcut.Save()
Write-Host "已创建桌面快捷方式: $LnkPath"
