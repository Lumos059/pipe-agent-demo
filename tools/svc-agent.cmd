@echo off
rem Python agent service (port 8000) - uses the project venv, no PATH dependency
cd /d "%~dp0..\agent"
if not exist ..\logs mkdir ..\logs
set WCP_SERVICE_KEY=wcp-internal-demo
"%~dp0..\agent\.venv\Scripts\python.exe" run.py >> ..\logs\agent.out.log 2>&1
