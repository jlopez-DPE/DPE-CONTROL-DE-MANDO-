@echo off
REM ===================================================================
REM  Investigar producto.bat - doble clic y pregunta que investigar.
REM
REM  Este archivo no pregunta nada: solo abre la consola, se para en la
REM  carpeta correcta y llama a Python. Las preguntas las hace
REM  investigar_producto.py, que si puede validar y volver a preguntar.
REM
REM  Sin acentos a proposito: cmd lee este archivo con la pagina de
REM  codigos vigente ANTES de ejecutar el chcp de abajo, y un acento
REM  leido en otra pagina puede partir una etiqueta o un IF.
REM ===================================================================
chcp 65001 >nul
title Investigacion de inventario
cd /d "%~dp0"

REM -- Que Python este y traiga lo que hace falta. Sin esto el error
REM -- saldria en medio de la corrida y pareceria un problema de datos.
python -c "import pandas, pyodbc" >nul 2>nul
if errorlevel 1 (
    echo.
    echo   No se pudo cargar Python o sus librerias.
    echo   Abre cmd en esta carpeta y prueba:
    echo.
    echo       python -c "import pandas, pyodbc"
    echo.
    pause
    exit /b 1
)

python investigar_producto.py

echo.
echo ==================================================================
pause
