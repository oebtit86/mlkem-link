@echo off
cd /d "%~dp0"
python apps\pc_bridge\app.py
if errorlevel 1 pause
