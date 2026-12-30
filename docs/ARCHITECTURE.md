# Arquitetura
```
UI web (SPA) ─ REST/WebSocket ─ server.py ─┐
Janela (pywebview) + bandeja (pystray) ────┤
                                           FloraApp (app.py, loop asyncio em thread)
Discord (texto/voz) ─┐                      ├─ Brain: persona + memória + emoção → LLM ⇄ ferramentas
Microfone local ─────┼─ eventos ────────────┤
Jogo (game.py) ──────┘                      ├─ Providers: LLM (cadeia+rodízio), STT, TTS, imagem, visão
                                            ├─ Engines: emotion, thoughts, memory(SQLite), persona, game
                                            └─ Tools: PC, web, Google, mídia, Discord, MCP (permissões)
```
- Chamada de ferramenta em texto (`<tool>{...}</tool>`), funciona com qualquer LLM.
- Permissão por ferramenta: allow/ask/deny; fila de confirmações na UI.
- Dados em `data/` (config.json, flora.db, persona.json, tokens). `.env` guarda chaves.
