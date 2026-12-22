@echo off
rem Launch the three demo services detached from any console/session.
rem Started by Windows Task Scheduler task "WCP-Demo-Services" so that they
rem survive terminal/session exit.
set HERE=%~dp0
start "wcp-backend" /b "%HERE%svc-backend.cmd"
timeout /t 2 /nobreak >nul
start "wcp-agent" /b "%HERE%svc-agent.cmd"
start "wcp-preview" /b "%HERE%svc-preview.cmd"
exit /b 0
