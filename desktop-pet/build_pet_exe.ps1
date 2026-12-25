# Build standalone Windows portable desktop pet package (Qwen-live-2D-DesktopPet-Win64.zip)
# Usage:
#   powershell -ExecutionPolicy Bypass -File desktop-pet/build_pet_exe.ps1
# Optional:
#   -PythonExe "F:\conda\python.exe" -OutDir "D:\Qwen-live-2D-Release"

param(
    [string]$PythonExe = "",
    [string]$OutDir = "",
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

$outRoot = if ($OutDir) { $OutDir } else { Join-Path $repoRoot "release" }
$workDir = Join-Path $outRoot "build_tmp"
$stageRoot = Join-Path $outRoot "stage"
$pkgName = "Qwen-live-2D-DesktopPet-Win64"
$pkgDir = Join-Path $outRoot $pkgName
$zipPath = Join-Path $outRoot "$pkgName.zip"

New-Item -ItemType Directory -Force -Path $outRoot | Out-Null
if (Test-Path $workDir) { Remove-Item -Recurse -Force $workDir }
if (Test-Path $stageRoot) { Remove-Item -Recurse -Force $stageRoot }
if (Test-Path $pkgDir) { Remove-Item -Recurse -Force $pkgDir }
if (Test-Path $zipPath) { Remove-Item -Force $zipPath }

Write-Host "[2/4] Packaging QwenPet.exe via PyInstaller (PyQt6 Chromium 140+, --onedir --windowed)..." -ForegroundColor Cyan
$excludes = @(
    "numpy", "scipy", "PIL", "matplotlib", "pandas", "torch", "torchvision",
    "tensorflow", "cv2", "sklearn", "sympy", "IPython", "jupyter", "notebook",
    "tkinter", "pytest", "setuptools", "pkg_resources", "lxml", "h5py", "numba",
    "llvmlite", "pyarrow", "bokeh", "dask", "sqlalchemy", "cryptography",
    "boto3", "botocore", "grpc", "protobuf", "PySide2", "PySide6", "PyQt5",
    "PyQt6.Qt3DCore", "PyQt6.Qt3DExtras", "PyQt6.Qt3DInput", "PyQt6.Qt3DLogic",
    "PyQt6.Qt3DRender", "PyQt6.QtBluetooth", "PyQt6.QtCharts", "PyQt6.QtDBus",
    "PyQt6.QtDesigner", "PyQt6.QtHelp", "PyQt6.QtMultimedia",
    "PyQt6.QtMultimediaWidgets", "PyQt6.QtNfc", "PyQt6.QtPdf", "PyQt6.QtPdfWidgets",
    "PyQt6.QtRemoteObjects", "PyQt6.QtSensors", "PyQt6.QtSerialPort", "PyQt6.QtSql",
    "PyQt6.QtSvg", "PyQt6.QtSvgWidgets", "PyQt6.QtTest", "PyQt6.QtWebSockets",
    "PyQt6.QtXml"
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
    "--paths", $scriptDir,
    "--add-data", "$(Join-Path $repoRoot 'dist');dist"
)
if (Test-Path $icoPath) {
    $pyiArgs += @("--icon", $icoPath)
}
foreach ($mod in $excludes) {
    $pyiArgs += @("--exclude-module", $mod)
}
$pyiArgs += (Join-Path $scriptDir "qwen_pet.py")

# Inject a temporary sitecustomize.py so PyInstaller's isolated child subprocesses also
# preload Windows System32 ICU before importing PyQt6 (prevents Conda icuuc.dll collision).
New-Item -ItemType Directory -Force -Path $workDir | Out-Null
$siteHook = Join-Path $workDir "sitecustomize.py"
Set-Content -Path $siteHook -Encoding UTF8 -Value @"
import ctypes, os, sys
if sys.platform == "win32":
    os.environ["PATH"] = r"C:\Windows\System32;" + os.environ.get("PATH", "")
    for _d in ("icuuc.dll", "icuin.dll", "MSVCP140.dll", "MSVCP140_1.dll"):
        _p = os.path.join(r"C:\Windows\System32", _d)
        if os.path.exists(_p):
            try:
                ctypes.WinDLL(_p)
            except OSError:
                pass
"@
$prevPythonPath = $env:PYTHONPATH
$env:PYTHONPATH = if ($prevPythonPath) { "$workDir;$prevPythonPath" } else { $workDir }
$env:PATH = "C:\Windows\System32;" + $env:PATH
try {
    & $PythonExe @pyiArgs
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE"
    }
} finally {
    $env:PYTHONPATH = $prevPythonPath
}

Write-Host "[3/4] Assembling & trimming portable folder ($pkgName)..." -ForegroundColor Cyan
Move-Item -Path (Join-Path $stageRoot "QwenPet") -Destination $pkgDir
Copy-Item -Path (Join-Path $scriptDir "README_PORTABLE.txt") -Destination (Join-Path $pkgDir "使用说明.txt")
Copy-Item -Path (Join-Path $repoRoot "LICENSE") -Destination (Join-Path $pkgDir "LICENSE")
$noticePath = Join-Path $repoRoot "public\characters\ziyun\NOTICE.md"
if (Test-Path $noticePath) {
    Copy-Item -Path $noticePath -Destination (Join-Path $pkgDir "NOTICE.md")
}

# Remove Windows OS CRT shims & stale Conda ICU/VC++ DLLs (so Qt6 uses Windows System32 ICU & bundled Qt6 VC++ runtime)
$internalDir = Join-Path $pkgDir "_internal"
$qt6BinDir = Join-Path $internalDir "PyQt6\Qt6\bin"
if (Test-Path $qt6BinDir) {
    foreach ($vcDll in @("MSVCP140.dll", "MSVCP140_1.dll", "MSVCP140_2.dll", "VCRUNTIME140.dll", "VCRUNTIME140_1.dll")) {
        $qtVc = Join-Path $qt6BinDir $vcDll
        if (Test-Path $qtVc) {
            Copy-Item -Path $qtVc -Destination (Join-Path $internalDir $vcDll) -Force
        }
    }
}
$trimPatterns = @(
    "ucrtbase.dll", "api-ms-win-*.dll", "icuuc.dll", "icuin.dll", "icudt*.dll",
    "Qt5*", "Qt63D*", "Qt6Bluetooth*", "Qt6Charts*", "Qt6DataVisualization*",
    "Qt6Multimedia*", "Qt6Nfc*", "Qt6Pdf*", "Qt6RemoteObjects*", "Qt6Sensors*",
    "Qt6SerialPort*", "Qt6Sql*", "Qt6Svg*", "Qt6Test*", "Qt6WebSockets*", "Qt6Xml*"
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
    Remove-Item -Recurse -Force $pkgDir
    Write-Host "Release zip ready: $zipPath ($zipMB MB; intermediate folder cleaned)" -ForegroundColor Green
}
