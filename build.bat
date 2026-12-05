@echo off
REM Compila la app a un .exe con PyInstaller.
REM Resultado: dist\Ventana Sunat.exe
REM Uso: doble clic sobre este archivo, o ejecuta "build.bat" en la terminal.

python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "Ventana Sunat" ^
  --icon "assets\robot2.ico" ^
  --add-data "assets;assets" ^
  ventana_principal.py

echo.
echo Listo. El ejecutable quedo en dist\Ventana Sunat.exe
pause
