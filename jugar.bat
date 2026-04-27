@echo off
title "Cats Revenge Player"
color 0F
echo ADVERTENCIA, ESTA ES UNA BUILD INESTABLE DEL PROYECTO
echo verificando python...
python --version
if %errorlevel% neq 0 (
    echo Python no esta instalado o no esta en el PATH. Por favor instala Python 3.10 o superior y asegurate de agregarlo al PATH.
    pause
    exit /b
)
echo instalando pip
python -m ensurepip
echo Ejecutando script de librerias
python setup.py
echo asegurando dependencias
pip install -r requirements.txt
echo lanzando el juego...
python game.py
echo cheque esta ventana si se presentaron errores
pause
cmd