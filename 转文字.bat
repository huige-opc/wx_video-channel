@echo off
chcp 65001 >nul
title 蝴蝶号语音转文字
cd /d "%~dp0"
echo ===================================================
echo   蝴蝶号语音转文字（百度 API 免费额度）
echo ===================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 找不到 python，请先安装 Python 或加到 PATH
    pause
    exit /b 1
)

python transcribe.py
