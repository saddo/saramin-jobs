@echo off
rem saramin-jobs launcher
cd /d "%~dp0"
call C:\venvs\saramin-jobs\Scripts\activate.bat
python -m streamlit run app.py
pause