@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt
if errorlevel 1 goto erreur
python -m PyInstaller --noconfirm --onefile --noconsole --uac-admin --name AutoKeyPresser --collect-data customtkinter --version-file version_info.txt auto_key_presser.py
if errorlevel 1 goto erreur
echo.
echo OK : dist\AutoKeyPresser.exe
exit /b 0
:erreur
echo.
echo ERREUR : la construction a echoue.
exit /b 1
