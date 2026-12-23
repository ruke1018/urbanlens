@echo off
chcp 65001 > nul
cd /d "%~dp0"
echo [UrbanLens] Starting FastAPI + Spatial Data Product on http://127.0.0.1:8000 ...
start "" http://127.0.0.1:8000
"C:\Users\taege\anaconda3\python.exe" -u -m uvicorn api.main:app --host 127.0.0.1 --port 8000
pause
