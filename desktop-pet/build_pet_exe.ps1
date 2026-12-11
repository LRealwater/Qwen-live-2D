# Build standalone Windows portable desktop pet package (Qwen-live-2D-DesktopPet-Win64.zip)
# Usage:
#   powershell -ExecutionPolicy Bypass -File desktop-pet/build_pet_exe.ps1
# Optional:
#   -PythonExe "F:\conda\python.exe"

param(
    [string]$PythonExe = "",
    [switch]$SkipZip
)

$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$repoRoot = Split-Path -Parent $scriptDir

if (-not $PythonExe) {
    if (Test-Path "F:\conda\python.exe") {
        $PythonExe = "F:\conda\python.exe"
    } else {
        $PythonExe = (Get-Command python -ErrorAction Stop).Source
    }
}

$distIndex = Join-Path $repoRoot "dist\index.html"
if (-not (Test-Path $distIndex)) {
    throw "dist/index.html not found. Please run 'npm run build' in repo root first."
}

Write-Host "[1/4] Generating circular multi-res icon (desktop-pet/qwen_pet.ico)..." -ForegroundColor Cyan
$icoPath = Join-Path $scriptDir "qwen_pet.ico"
$avatarPath = Join-Path $repoRoot "public\characters\ziyun\avatar.png"
if (Test-Path $avatarPath) {
    & $PythonExe -c @"
from pathlib import Path
from PIL import Image, ImageDraw
src = Image.open(r'$avatarPath').convert('RGBA')
s = min(src.size)
x0 = (src.width - s) // 2
y0 = (src.height - s) // 2
sq = src.crop((x0, y0, x0 + s, y0 + s)).resize((256, 256), Image.LANCZOS)
mask = Image.new('L', (256, 256), 0)
ImageDraw.Draw(mask).ellipse((4, 4, 252, 252), fill=255)
out = Image.new('RGBA', (256, 256), (0, 0, 0, 0))
out.paste(sq, (0, 0), mask)
out.save(r'$icoPath', format='ICO', sizes=[(256,256),(128,128),(64,64),(48,48),(32,32),(16,16)])
print('Icon saved:', r'$icoPath')
"@
}

$workDir = Join-Path $scriptDir "build_tmp"
$outRoot = Join-Path $repoRoot "release"
$stageRoot = Join-Path $outRoot "stage"
$pkgName = "Qwen-live-2D-DesktopPet-Win64"
$pkgDir = Join-Path $outRoot $pkgName
$zipPath = Join-Path $outRoot "$pkgName.zip"

New-Item -ItemType Directory -Force -Path $outRoot | Out-Null
if (Test-Path $workDir) { Remove-Item -Recurse -Force $workDir }
if (Test-Path $stageRoot) { Remove-Item -Recurse -Force $stageRoot }
if (Test-Path $pkgDir) { Remove-Item -Recurse -Force $pkgDir }
if (Test-Path $zipPath) { Remove-Item -Force $zipPath }

Write-Host "[2/4] Packaging QwenPet.exe via PyInstaller (--onedir --windowed)..." -ForegroundColor Cyan
$excludes = @(
    "numpy", "scipy", "PIL", "matplotlib", "pandas", "torch", "torchvision",
    "tensorflow", "cv2", "sklearn", "sympy", "IPython", "jupyter", "notebook",
    "tkinter", "pytest", "setuptools", "pkg_resources", "lxml", "h5py", "numba",
    "llvmlite", "pyarrow", "bokeh", "dask", "sqlalchemy", "cryptography",
    "boto3", "botocore", "grpc", "protobuf", "PySide2", "PySide6", "PyQt6",
    "PyQt5.Qt3DCore", "PyQt5.Qt3DExtras", "PyQt5.Qt3DInput", "PyQt5.Qt3DLogic",
    "PyQt5.Qt3DRender", "PyQt5.QtBluetooth", "PyQt5.QtChart", "PyQt5.QtDBus",
    "PyQt5.QtDesigner", "PyQt5.QtHelp", "PyQt5.QtLocation", "PyQt5.QtMultimedia",
    "PyQt5.QtMultimediaWidgets", "PyQt5.QtNfc", "PyQt5.QtRemoteObjects",
    "PyQt5.QtSensors", "PyQt5.QtSerialPort", "PyQt5.QtSql", "PyQt5.QtSvg",
    "PyQt5.QtTest", "PyQt5.QtWebSockets", "PyQt5.QtXml", "PyQt5.QtXmlPatterns"
)

$pyiArgs = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onedir",
    "--windowed",
    "--name", "QwenPet",
    "--distpath", $stageRoot,
    "--workpath", $workDir,
    "--specpath", $workDir,
    "--add-data", "$(Join-Path $repoRoot 'dist');dist"
)
if (Test-Path $icoPath) {
    $pyiArgs += @("--icon", $icoPath)
}
foreach ($mod in $excludes) {
    $pyiArgs += @("--exclude-module", $mod)
}
$pyiArgs += (Join-Path $scriptDir "qwen_pet.py")

& $PythonExe @pyiArgs
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE"
}

Write-Host "[3/4] Assembling & trimming portable folder ($pkgName)..." -ForegroundColor Cyan
Move-Item -Path (Join-Path $stageRoot "QwenPet") -Destination $pkgDir
Copy-Item -Path (Join-Path $scriptDir "README_PORTABLE.txt") -Destination (Join-Path $pkgDir "使用说明.txt")
Copy-Item -Path (Join-Path $repoRoot "LICENSE") -Destination (Join-Path $pkgDir "LICENSE")
$noticePath = Join-Path $repoRoot "public\characters\ziyun\NOTICE.md"
if (Test-Path $noticePath) {
    Copy-Item -Path $noticePath -Destination (Join-Path $pkgDir "NOTICE.md")
}

# Remove Windows OS CRT shims (prevents Windows 10/11 CRT mismatch) & unused Qt5 optional modules
$internalDir = Join-Path $pkgDir "_internal"
$trimPatterns = @(
    "ucrtbase.dll", "api-ms-win-*.dll",
    "Qt53D*", "Qt5Bluetooth*", "Qt5Bodymovin*", "Qt5Charts*", "Qt5DataVisualization*",
    "Qt5Gamepad*", "Qt5Location*", "Qt5Multimedia*", "Qt5Pdf*", "Qt5Purchasing*",
    "Qt5Quick3D*", "Qt5Scxml*", "Qt5Sensors*", "Qt5SerialPort*", "Qt5Sql*",
    "Qt5Test*", "Qt5VirtualKeyboard*", "Qt5WebView*", "Qt5XmlPatterns*"
)
foreach ($pat in $trimPatterns) {
    Get-ChildItem -Path (Join-Path $internalDir $pat) -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
}

# Remove temporary build directories
if (Test-Path $workDir) { Remove-Item -Recurse -Force $workDir }
if (Test-Path $stageRoot) { Remove-Item -Recurse -Force $stageRoot }

$folderMB = [math]::Round(((Get-ChildItem -Recurse $pkgDir -File | Measure-Object Length -Sum).Sum / 1MB), 2)
Write-Host "Portable folder ready: $pkgDir ($folderMB MB uncompressed)" -ForegroundColor Green

if (-not $SkipZip) {
    Write-Host "[4/4] Creating release zip ($zipPath)..." -ForegroundColor Cyan
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::CreateFromDirectory($pkgDir, $zipPath, [System.IO.Compression.CompressionLevel]::Optimal, $true)
    $zipMB = [math]::Round(((Get-Item $zipPath).Length / 1MB), 2)
    Write-Host "Release zip ready: $zipPath ($zipMB MB)" -ForegroundColor Green
}
