@echo off
cd /d "%~dp0"
python apps\thai_bridge\app.py
if errorlevel 1 pause
