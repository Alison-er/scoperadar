@echo off
title 界碑·项目风险雷达
cls

echo [INFO] 正在检查 Python 环境...
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] 未检测到 Python 环境！
    pause
    exit /b 1
)

echo [INFO] 正在安装依赖...
:: 使用 python -m pip 确保安装到当前 Python 环境
python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple -q
if errorlevel 1 (
    echo [ERROR] 依赖安装失败，请检查 requirements.txt 路径或网络。
    pause
    exit /b 1
)

echo [INFO] 启动应用...
:: 使用 python -m streamlit 确保启动当前环境的 streamlit
python -m streamlit run 应用中心.py

pause