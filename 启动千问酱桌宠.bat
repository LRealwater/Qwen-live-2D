@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY_EXE=F:\conda\python.exe"
if not exist "%PY_EXE%" set "PY_EXE=python"
"%PY_EXE%" "%~dp0desktop-pet\qwen_pet.py" %*
if errorlevel 1 pause
