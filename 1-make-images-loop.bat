@echo off
title PhotoHouse - making images (loop)
cd /d "%~dp0"
echo.
echo ComfyUI Desktop must be open.
echo Every category takes its turn. Press Ctrl+C to stop.
echo.
python auto.py loop
echo.
pause
