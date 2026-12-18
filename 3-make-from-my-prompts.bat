@echo off
title PhotoHouse - making images from my_prompts.txt
cd /d "%~dp0"
if not exist my_prompts.txt (
  echo # category kind ^| file-name ^| prompt> my_prompts.txt
  echo my_prompts.txt was created. Write your prompts in it first, then run this file again.
  start "" notepad "%~dp0my_prompts.txt"
  pause
  exit /b
)
echo.
echo ComfyUI Desktop must be open.
echo.
python auto.py file my_prompts.txt
echo.
pause
