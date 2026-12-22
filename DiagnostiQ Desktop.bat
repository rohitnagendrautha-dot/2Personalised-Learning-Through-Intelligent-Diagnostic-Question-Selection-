@echo off
cd /d "%~dp0"
start "" /B "%~dp0backend\.venv\Scripts\pythonw.exe" "%~dp0backend\desktop_app.py"
