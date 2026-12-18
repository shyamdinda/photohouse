@echo off
title PhotoHouse - review and publish
cd /d "%~dp0"
echo.
echo The review page opens in your browser (localhost:8765).
echo Keep this window open while you work. Press Ctrl+C to stop.
echo.
python review.py
echo.
pause
