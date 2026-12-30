# Casca desktop em Rust (Tauri)
`desktop/` tem uma casca nativa: janela WebView2 + ícone na bandeja + gerencia o processo Python (`python -m flora --headless --no-tray`).
A interface é a mesma web local, então nada é duplicado. Fechar a janela só esconde; "Sair" na bandeja encerra tudo.
Uso: rode `desktop\build_desktop.bat` (precisa de Rust e Visual Studio Build Tools). Resultado: `flora-desktop.exe` (menor e mais leve que a janela Python).
O código compila (`cargo check`) no Linux; a execução no Windows ainda precisa ser validada por você.
Sem Rust? Tudo continua funcionando com a janela Python (pywebview).
