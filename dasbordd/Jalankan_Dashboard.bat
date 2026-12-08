@echo off
setlocal
cd /d "%~dp0"
python -c "import flask, numpy, pandas, openpyxl, h5py" >nul 2>&1
if errorlevel 1 (
  echo Memasang paket Python yang diperlukan dari requirements.txt ...
  python -m pip install -r "%~dp0requirements.txt"
  if errorlevel 1 (
    echo Instalasi gagal. Periksa koneksi internet dan Python, lalu jalankan ulang.
    pause
    exit /b 1
  )
)
where cargo >nul 2>&1
if errorlevel 1 (
  echo Rust Cargo tidak ditemukan di PATH. Instal Rust, lalu jalankan ulang.
  pause
  exit /b 1
)
where gnuplot >nul 2>&1
if errorlevel 1 (
  echo Gnuplot tidak ditemukan di PATH. Instal gnuplot, lalu jalankan ulang.
  pause
  exit /b 1
)
cargo build --release --manifest-path "%~dp0rust_core\Cargo.toml"
if errorlevel 1 (
  echo Kompilasi mesin Rust gagal.
  pause
  exit /b 1
)
start "Signal Lab" python "%~dp0app.py"
timeout /t 3 /nobreak >nul
start "" http://127.0.0.1:5000
pause
