@echo off
setlocal
echo === Building Sadovix.exe for Windows ===
python -m pip install --upgrade pip
python -m pip install -r requirements-windows.txt
pyinstaller --noconfirm --onefile --windowed --name Sadovix windows_app.py
echo.
echo DONE! Your executable is at: dist\Sadovix.exe
pause
