@echo off
setlocal

python -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --onedir ^
  --windowed ^
  --name Sadovix ^
  --add-data "assets;assets" ^
  windows_app.py

endlocal
