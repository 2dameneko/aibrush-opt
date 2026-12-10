@echo off
rem Кистью: поднять локальный сервер и открыть браузер (PLAN_APP.md §10.4).
rem Сервер — постоянный .venv проекта; рисует отдельный интерпретатор (app/config.py).
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
"%~dp0..\.venv\Scripts\python.exe" -X utf8 "%~dp0server.py" %*
