@echo off
title PhotoHouse - backup
cd /d "%~dp0"
echo.
echo This copies your original pictures and your text files to another folder.
echo Use a DIFFERENT drive or a pen drive, for example  D:\photohouse-backup
echo Only new or changed files are copied, so it is quick after the first time.
echo.
set /p DEST=Type the backup folder and press Enter: 
if "%DEST%"=="" (
  echo No folder typed. Nothing was copied.
  pause
  exit /b
)
if exist originals robocopy "%~dp0originals" "%DEST%\originals" /E /XO /R:1 /W:1 /NFL /NDL
robocopy "%~dp0." "%DEST%" categories.txt settings.txt my_prompts.txt featured.txt /R:1 /W:1 /NFL /NDL
echo.
echo Backup finished.
pause
