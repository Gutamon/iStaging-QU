@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

set "VENV_DIR=backend\.venv"
set "VENV_PY=%VENV_DIR%\Scripts\python.exe"
if exist "%VENV_PY%" goto :check_deps

if exist "backend\.venv-win\Scripts\python.exe" (
  set "VENV_DIR=backend\.venv-win"
  set "VENV_PY=backend\.venv-win\Scripts\python.exe"
  goto :check_deps
)

if exist "backend\.venv\bin" (
  set "VENV_DIR=backend\.venv-win"
  set "VENV_PY=backend\.venv-win\Scripts\python.exe"
)

set "BASE_PY="
py -3.12 -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>&1 && set "BASE_PY=py -3.12"
if defined BASE_PY goto :create_venv
py -3 -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>&1 && set "BASE_PY=py -3"
if defined BASE_PY goto :create_venv
python -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>&1 && set "BASE_PY=python"
if defined BASE_PY goto :create_venv

echo QU 需要 Python 3.12 以上。請安裝 Python 後再執行。
pause
exit /b 1

:create_venv
echo 正在建立 Windows Python 虛擬環境 (%VENV_DIR%)...
%BASE_PY% -m venv "%VENV_DIR%"
if errorlevel 1 (
  echo 建立虛擬環境失敗。
  pause
  exit /b 1
)

:check_deps
"%VENV_PY%" -c "import openpyxl, networkx" >nul 2>&1
if errorlevel 1 (
  echo 正在安裝相依套件...
  "%VENV_PY%" -m pip install -r backend\requirements.txt
  if errorlevel 1 (
    echo 安裝套件失敗。
    pause
    exit /b 1
  )
)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$conns = Get-NetTCPConnection -LocalPort 8766 -State Listen -ErrorAction SilentlyContinue; " ^
  "if ($conns) { " ^
  "  $pids = $conns | Select-Object -ExpandProperty OwningProcess -Unique; " ^
  "  foreach ($p in $pids) { " ^
  "    $proc = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $p) -ErrorAction SilentlyContinue; " ^
  "    if (-not $proc -or $proc.CommandLine -notlike '*qu_shop.py*') { exit 2 } " ^
  "    Stop-Process -Id $p -Force -ErrorAction SilentlyContinue; " ^
  "  }; " ^
  "  Start-Sleep -Seconds 1 " ^
  "}"
if errorlevel 2 (
  echo 8766 正由其他服務使用，請先確認該服務。
  pause
  exit /b 1
)

start "" /b powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command ^
  "for ($i = 0; $i -lt 40; $i++) { " ^
  "  try { " ^
  "    $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8766/health' -UseBasicParsing -TimeoutSec 1; " ^
  "    if ($r.StatusCode -eq 200) { Start-Process 'http://localhost:8766/tour'; exit 0 } " ^
  "  } catch {}; " ^
  "  Start-Sleep -Milliseconds 250 " ^
  "}"

echo 正在啟動 QU 虛擬賣場服務 (http://localhost:8766/tour)...
echo （按 Ctrl+C 或關閉此視窗即可停止服務）
"%VENV_PY%" backend\qu_shop.py
if errorlevel 1 (
  echo.
  echo QU 服務已停止或發生錯誤。
  pause
)
