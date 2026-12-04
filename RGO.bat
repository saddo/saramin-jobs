@echo off
rem Sync with Z: drive, run the app, then save and release the lock
cd /d C:\dev\saramin-jobs
call C:\venvs\saramin-jobs\Scripts\activate.bat
python sync.py start
if errorlevel 1 goto end
python -m streamlit run app.py
python sync.py stop
:end
pause