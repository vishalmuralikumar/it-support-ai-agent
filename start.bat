@echo off
setlocal
cd /d "%~dp0"

docker compose up --build -d
if errorlevel 1 (
    echo.
    echo Could not start the Docker app. Check Docker Desktop and the .env file.
    pause
    exit /b 1
)

echo.
for /f "tokens=2 delims=:" %%P in ('docker compose port agent 8001') do set "AGENT_WEB_PORT=%%P"
if not defined AGENT_WEB_PORT exit /b 1
echo Waiting for the assistant...
for /l %%I in (1,1,60) do (
    curl.exe --silent --fail --max-time 2 --noproxy "*" "http://127.0.0.1:%AGENT_WEB_PORT%/ready" >nul && goto ready
    timeout /t 1 /nobreak >nul
)
echo Startup timed out. Run docker compose logs agent for details.
exit /b 1
:ready
start "" "http://127.0.0.1:%AGENT_WEB_PORT%/"
