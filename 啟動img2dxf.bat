@echo off
chcp 65001 > nul
cd /d "%~dp0"
python img2dxf_gui.py
if errorlevel 1 pause
