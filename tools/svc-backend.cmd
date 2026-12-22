@echo off
rem Java backend service (port 18080) - absolute paths, no PATH dependency
cd /d "%~dp0.."
if not exist logs mkdir logs
"C:\jdk-17.0.1\bin\java.exe" -jar backend\target\wcp-backend-0.1.0-SNAPSHOT.jar --server.port=18080 >> logs\backend.out.log 2>&1
