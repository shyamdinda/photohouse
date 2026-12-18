@echo off
title PhotoHouse - making 20 images
cd /d "%~dp0"
echo.
echo ComfyUI Desktop must be open.
echo.
python auto.py 20
echo.
pause
