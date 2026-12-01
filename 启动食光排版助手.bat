@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 goto no_python

echo Installing or checking required packages...
python -m pip install -r requirements.txt
if errorlevel 1 goto install_error

echo Starting Shi Guang Formatter...
python -m streamlit run "%~dp0app.py"
if errorlevel 1 goto run_error
goto end

:no_python
echo Python was not found. Install Python 3.10 or later and enable Add Python to PATH.
pause
goto end

:install_error
echo Package installation failed. Check your network and Python environment.
pause
goto end

:run_error
echo The application stopped with an error. Please copy the error message for support.
pause
goto end

:end
endlocal
