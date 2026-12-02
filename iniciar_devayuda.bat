@echo off
cd /d "%~dp0"
echo Iniciando DevAyuda en Streamlit...
".venv\Scripts\streamlit.exe" run app.py
pause
