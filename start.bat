@echo off
chcp 65001 >nul
echo ========================================
echo   汉字筛选服务启动器
echo ========================================
echo.
echo 正在启动服务器...
echo.
echo 访问地址: http://localhost:8000
echo API文档: http://localhost:8000/docs
echo.
echo 按 Ctrl+C 停止服务器
echo.

python server.py
