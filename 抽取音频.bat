@echo off
chcp 65001 >nul
title 批量抽取音频
cd /d "%~dp0"
python extract_audio.py
