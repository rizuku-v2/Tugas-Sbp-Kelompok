@echo off
REM ============================================================
REM  Sistem Pakar Kerusakan PC v8 - Shortcut Jalankan
REM  Klik 2x untuk langsung running (mode interaktif).
REM  Untuk mode cepat: Jalankan-Sistem-Pakar.bat "--diagnosa G05=5,G12=5 --simpan"
REM ============================================================
cd /d "%~dp0"
if not "%~1"=="" (
  python sistem_pakar_pc_v8.py %*
) else (
  python sistem_pakar_pc_v8.py
)
echo.
echo --- selesai (kode keluar %ERRORLEVEL%) ---
pause
