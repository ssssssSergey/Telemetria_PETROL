@echo off
rem Analizador de telemetria UPM MotoStudent Petrol.
rem Instala lo que falte (solo la primera vez) y abre el programa.
rem Puedes arrastrar archivos CSV o .xrk (RaceStudio3) encima de este icono para abrirlos directamente.
setlocal
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% --version >nul 2>nul || (echo No se encuentra Python. Instalalo desde https://www.python.org/downloads/ marcando "Add python.exe to PATH". & pause & exit /b 1)
%PY% "%~dp0lanzador.py" analisis %*
if errorlevel 1 pause
