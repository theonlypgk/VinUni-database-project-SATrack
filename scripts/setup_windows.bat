@echo off
rem Sets up SATrack on Windows. Needs Python 3.10+ and a running MySQL 8 server.
rem Asks for the MySQL root password once and stores it in .env on this computer.
cd /d "%~dp0.."

if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv || goto failed
)
.venv\Scripts\python -m pip install -r requirements.txt || goto failed
.venv\Scripts\python scripts\init_env.py || goto failed

echo.
echo The next step rebuilds the satrack database and deletes any data in it.
set /p answer=Continue? (y/n) 
if /i not "%answer%"=="y" goto end
.venv\Scripts\python scripts\setup_db.py || goto failed
.venv\Scripts\python scripts\generate_data.py || goto failed

echo.
echo Starting the website at http://127.0.0.1:5000 (Ctrl+C stops it)
.venv\Scripts\python run.py
goto end

:failed
echo.
echo Setup stopped. Read the message above, fix it and run this file again.
echo If the root password was wrong, delete .env first.
:end
pause
