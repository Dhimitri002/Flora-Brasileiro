# Roadmap
**Curto prazo**
- Avatar: ponte de expressões (motor de emoção → VTube Studio / Live2D), overlay já incluso em `flora/avatar/overlay.py`.
- TTS local grátis (Piper / XTTS) além do edge-tts; troca de voz por emoção.
- Wake word offline (openWakeWord) no lugar do VAD+Whisper.
- Mais jogos no modo companhia (reconhecimento de eventos: kill, morte, vitória via visão).
**Médio prazo**
- ✅ Casca desktop em **Tauri (Rust)** (feita, ver DESKTOP.md): falta validar no Windows e empacotar junto do instalador.
- Voz própria offline com XTTS (como a Célia do Julian) e avatar Live2D.
- Sistema de plugins (pasta `plugins/` com ferramentas e motores).
- Memória vetorial (embeddings locais) e resumos por semana.
- Integração com OBS (cenas, legendas) e chat de Twitch/YouTube para streams.
- Avatar 3D (VRM) no navegador + VRChat via OSC (gestos e movimentos).
**Longo prazo**
- LLM local por padrão (Ollama) com modelos pequenos quando houver GPU.
- Ação autônoma em jogos simples (Minecraft via mineflayer) com limites de segurança.
- Treino/ajuste de voz própria.
