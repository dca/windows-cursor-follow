@echo off
cd /d "%~dp0"
where pyw >nul 2>nul && (start "" pyw cat_cursor.py %*) || (start "" pythonw cat_cursor.py %*)
