@echo off
cd /d "%~dp0"
if not exist my_prompts.txt (
  echo # category kind ^| file-name ^| prompt> my_prompts.txt
)
start "" notepad "%~dp0my_prompts.txt"
