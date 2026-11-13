@echo off
REM ===================================================================
REM  Analizar todo.bat - el barrido completo, de doble clic.
REM
REM  Lee el export del WMS que este en data\input, cruza con el ERP y
REM  deja el Tablero.html, el Excel y la base analitica en data\output.
REM
REM  Este archivo no decide nada: main.py --elegir muestra que archivo
REM  va a usar, con su fecha, y espera confirmacion. Elegir el export
REM  equivocado no da error, da un informe completo con cifras de otro
REM  mes, y por eso se pregunta.
REM
REM  Sin acentos a proposito: cmd lee este archivo con la pagina de
REM  codigos vigente ANTES de ejecutar el chcp de abajo.
REM ===================================================================
chcp 65001 >nul
title Analisis completo de inventario
cd /d "%~dp0"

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

python main.py --elegir

echo.
echo ==================================================================
pause
