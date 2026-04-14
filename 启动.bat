@echo off
title 界碑·项目风险雷达 - 启动应用
cls

echo [INFO] 正在检查 Python 环境...
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] 未检测到 Python 环境！
    pause
    exit /b 1
)

echo [INFO] 启动应用...
python -m streamlit run 应用中心.py

pause