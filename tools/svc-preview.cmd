@echo off
rem Admin preview service (port 5174) - uses the project venv, no PATH dependency
cd /d "%~dp0.."
if not exist logs mkdir logs
"%~dp0..\agent\.venv\Scripts\python.exe" tools\serve-admin.py 5174 >> logs\preview.out.log 2>&1
