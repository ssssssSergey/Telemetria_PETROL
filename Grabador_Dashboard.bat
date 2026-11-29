@echo off
rem Dashboard en vivo (MQTT) y grabador CSV UPM MotoStudent Petrol.
rem Instala lo que falte (solo la primera vez) y abre el programa.
setlocal
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% --version >nul 2>nul || (echo No se encuentra Python. Instalalo desde https://www.python.org/downloads/ marcando "Add python.exe to PATH". & pause & exit /b 1)
%PY% "%~dp0lanzador.py" dashboard %*
if errorlevel 1 pause
