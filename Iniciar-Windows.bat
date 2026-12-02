@echo off
chcp 65001 >nul
title cachai
cd /d "%~dp0"

rem 1) Instalar uv (administra Python y las librerias) si no esta
where uv >nul 2>nul
if errorlevel 1 (
    if exist "%USERPROFILE%\.local\bin\uv.exe" (
        set "PATH=%USERPROFILE%\.local\bin;%PATH%"
    ) else (
        echo Instalando uv por primera vez ^(solo una vez^)...
        powershell -ExecutionPolicy ByPass -NoProfile -Command "irm https://astral.sh/uv/install.ps1 | iex"
        set "PATH=%USERPROFILE%\.local\bin;%PATH%"
    )
)

rem 2) Iniciar (la primera vez descarga Python y librerias: unos minutos)
echo Preparando cachai... la primera vez puede tardar unos minutos.
uv run iniciar.py
if errorlevel 1 (
    echo.
    echo Algo fallo. Toma una foto de esta ventana y muestrasela a quien dicta el taller.
    pause
)
