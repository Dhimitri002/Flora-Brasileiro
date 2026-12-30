@echo off
REM Compila a casca Rust/Tauri (Flora.exe). Precisa de: Rust (rustup.rs), Visual Studio Build Tools (C++) e WebView2 (ja vem no Windows 10/11).
cd /d "%~dp0src-tauri"
cargo install tauri-cli --version "^2" --locked
cargo tauri build
echo.
echo Pronto: src-tauri\target\release\flora-desktop.exe  (e o instalador em target\release\bundle\nsis)
echo Coloque o .exe dentro da pasta da Flora (ou deixe aqui dentro: ele acha a instalacao sozinho).
pause
