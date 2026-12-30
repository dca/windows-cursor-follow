@echo off
cd /d "%~dp0"
set "PY=py"
set "PYW=pyw"
where pyw >nul 2>nul || (set "PY=python" & set "PYW=pythonw")
%PY% -c "import PIL" >nul 2>nul && goto run
echo Installing Pillow (first run only)...
%PY% -m pip install -r requirements.txt && goto run
echo.
echo Setup failed. Please install Python from https://www.python.org/downloads/windows/
echo and check your internet connection, then run this file again.
pause
exit /b 1
:run
start "" %PYW% cat_cursor.py %*
