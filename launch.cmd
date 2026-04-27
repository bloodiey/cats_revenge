@echo off
title Lanzador de Cats Revenge
color 03
echo Bienvenido a Cats Revenge
echo Asegurate de haber instalado las dependencias antes de iniciar el juego
echo Para instalar las dependencias, ejecuta el archivo "instalar_dependencias.cmd"
echo lanzando el juego...
python --version
if %errorlevel% neq 0 (
    echo Python no esta instalado o no esta en el PATH. Por favor instala Python 3.10 o superior y asegurate de agregarlo al PATH.
    pause
    exit /b
)
python game.py
echo cheque esta ventana si se presentaron errores
pause
cmd