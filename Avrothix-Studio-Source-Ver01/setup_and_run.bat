@echo off
chcp 65001 > nul
setlocal enabledelayedexpansion

:: Lấy đường dẫn thư mục chứa file .bat làm thư mục làm việc chính
set "ROOT_DIR=%~dp0"
cd /d "%ROOT_DIR%"

echo.
echo 🚀 Cài đặt môi trường và chạy Web UI trên Windows
echo    📂 Thư mục: %ROOT_DIR%
echo.

:: Kiểm tra xem máy đã cài Python chưa
where python >nul 2>nul
if %errorlevel% neq 0 (
    echo ❌ Không tìm thấy Python trên hệ thống!
    echo 💡 Vui lòng cài đặt Python (bản 3.10 trở lên) và tích chọn "Add Python to PATH" khi cài đặt.
    pause
    exit /b 1
)

:: Kiểm tra và tạo môi trường ảo .venv
if not exist ".venv" (
    echo 🐍 Đang tạo virtualenv .venv...
    python -m venv .venv
) else (
    echo ✅ Đã có thư mục virtualenv .venv
)

:: Kích hoạt môi trường ảo
echo 🔌 Kích hoạt virtualenv...
call .venv\Scripts\activate.bat

:: Cài đặt thư viện dependencies
echo 📦 Đang cài đặt các thư viện Python (requirements.txt)...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

:: Cài đặt Playwright Chromium để render video
echo 🎭 Đang cài đặt Playwright Chromium...
python -m playwright install chromium

echo.
echo 🌐 Đang khởi động Web UI...
python web_server.py %*

pause
