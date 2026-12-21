@echo off
title PhotoHouse - new article
cd /d "%~dp0"
if not exist articles mkdir articles
echo.
echo This makes a new article file and opens it in Notepad.
echo The file name is only for the web address: English letters and hyphens, no spaces.
echo Example: best-dark-wallpapers-for-phones
echo.
set /p NAME=Type the file name and press Enter: 
if "%NAME%"=="" (
  echo Nothing typed.
  pause
  exit /b
)
if exist "articles\%NAME%.txt" goto open
> "articles\%NAME%.txt" echo TITLE: Write the article title here
>> "articles\%NAME%.txt" echo SUMMARY: One or two sentences telling readers what this article is about.
>> "articles\%NAME%.txt" echo RELATED: nature
>> "articles\%NAME%.txt" echo.
>> "articles\%NAME%.txt" echo Write the first paragraph here. Leave an empty line between paragraphs.
>> "articles\%NAME%.txt" echo.
>> "articles\%NAME%.txt" echo ## A heading for the next part
>> "articles\%NAME%.txt" echo.
>> "articles\%NAME%.txt" echo Write the text of this part here.
>> "articles\%NAME%.txt" echo.
>> "articles\%NAME%.txt" echo - A list item
>> "articles\%NAME%.txt" echo - Another list item
:open
start "" notepad "%~dp0articles\%NAME%.txt"
