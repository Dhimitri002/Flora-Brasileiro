# Chaves de API gratuitas
Cole na interface (Provedores) ou no `.env`. Várias chaves por provedor, separadas por vírgula, viram rodízio (ajuda com limites).

| Provedor | Serve para | Onde pegar |
|---|---|---|
| Groq | LLM rápido + Whisper (STT) | console.groq.com/keys |
| Google Gemini | LLM + visão (ver tela/câmera) | aistudio.google.com/apikey |
| Cerebras | LLM rápido | cloud.cerebras.ai |
| OpenRouter | modelos `:free` | openrouter.ai/keys |
| Mistral | LLM | console.mistral.ai |
| Hugging Face | imagens (reserva) | huggingface.co/settings/tokens |
| Ollama | LLM local, sem chave | ollama.com (opcional) |

Imagens usam Pollinations (sem chave). Voz usa edge-tts (sem chave). Limites e nomes de modelos gratuitos mudam: use o botão **Testar** na aba Provedores e ajuste a cadeia em JSON.
