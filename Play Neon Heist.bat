@echo off
title Neon Heist
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py"
%PY% -c "import pygame" >nul 2>nul || %PY% -m pip install pygame-ce
%PY% neon_heist.py
if errorlevel 1 (
  echo.
  echo The game could not start. Copy the message above to get help.
  pause
)
