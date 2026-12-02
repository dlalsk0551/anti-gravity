@echo off
chcp 65001 >nul
cd /d "%~dp0"
python main.py
if errorlevel 1 (
  echo.
  echo Python 실행 중 오류가 발생했습니다. Python 3 설치 여부를 확인해 주세요.
  pause
)
