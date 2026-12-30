# Flora 1.6.7
- **Voz**: novos motores (StreamElements/Polly grátis e sem chave, Gemini TTS, ElevenLabs, OpenAI, Google Cloud TTS) e **escolha do motor** na aba Voz (automático ou um específico, com opção de trocar se falhar e botão Testar por motor).
- **Segurança dos arquivos**: `data/` e `.env` só acessíveis ao seu usuário (icacls/chmod), verificação de integridade do código a cada abertura (aviso se algum arquivo foi alterado), cabeçalhos HTTP de proteção e `no-store` na API. Painel na página Segurança.
- **Rede Flora sempre ligada**: o túnel do anfitrião liga sozinho ao abrir a Flora (com vigia). O anfitrião baixa `default_invite.txt` e o coloca na pasta do Flora.zip; a Flora do amigo conecta sozinha na primeira abertura.
- Correções: gerador de imagens, QR, túnel e HomeKit da 1.6.0 consolidados; instalador copia o convite.

# Flora 1.6.0
- **Corpo VTuber** (VTube Studio/Steam): lipsync pela voz, expressões (feliz, raiva, amor…), animações prontas e as suas próprias, posição em qualquer canto da tela. Novas abas **Modelo VTuber** e **Palco (lives)**.
- **Palco para lives**: cenário (quarto rosa, floresta pixel, montanhas, espaço, café, aqua), comentários da Twitch/YouTube na tela, a Flora responde (só conversa, sem ferramentas), e você aparece como **lobo, alma, estrela ou neko**. Usa como fonte de navegador no OBS.
- **Voz**: ela se interrompe quando você fala (barge-in) e escuta melhor (filtro, calibração de ruído). Escuta em cadeia: Gemini, Mistral, Cloudflare, Hugging Face, Deepgram, Groq, local (o Groq deixou de ser o único).
- **Companheira de qualquer jogo**: detecta o jogo pela janela ativa, vê a tela em resolução maior (monitor certo, zoom no minimapa/vida/chat), diário de aventuras por jogo, "me ajuda".
- **HomeKit**: 16 acessórios (modo cinema, boa noite, travar PC, música, mutar, VTuber, live, volume como lâmpada…), à sua escolha.
- **Persona**: salve, troque, exporte e importe suas personalidades.
- **Persistência**: gravação atômica com backup (.bak), sem sobrescrever config corrompida, janela guarda o login; memória não some mais ao fechar.
- **Instalador novo** (modo atualizar, componentes, log copiável, tentar de novo, desinstalador) e **ícone do app** (gato preto) no app, bandeja, atalhos e barra de tarefas.
- **Imagens**: AI Horde com escolha automática de modelo online e modo sem filtro, Stable Diffusion no seu PC, Cloudflare FLUX, estilo (geral/realista/anime), botão Testar por motor.
- **QR codes** corrigidos (escalam sozinhos, margem certa). **Túnel** com vigia que reabre sozinho, HTTP/2 e plano B (localhost.run), download do cloudflared.
- **Aparência**: 32 temas, 5 layouts (lateral, compacto, flutuante, topo, dock), fontes, cantos e fundos animados.

# Flora 1.5.1
- Corrigido: login dava erro 'No time zone found' no Windows sem o pacote tzdata. Agora há fuso de reserva (UTC-3) e o tzdata entra nas dependências.

# Flora 1.5.0
- Login: senha pedida só **uma vez por dia** (a sessão vale até a virada, 04:00 por padrão). Tela de entrada nova (vidro, montanhas, gato de pontos), limite de tentativas, página Segurança, `Flora_esqueci_senha.bat`.
- Atualização automática e segura: o desenvolvedor publica pacotes **assinados (Ed25519)** pelo canal de telemetria; a Flora do amigo confere assinatura + sha256, faz backup e atualiza; versão obrigatória trava o uso até atualizar (sem travar se o canal estiver fora). Zip manual desativado para quem está no canal. Página Desenvolvedor (liberada pelo e-mail do dev).
- Central de ajuda (`/ajuda`, local ou pelo link Cloudflare): FAQ, chaves, comandos de voz, personalização, atualizações, suporte WhatsApp/Discord.
- Console no app: `varredura` (problemas + relatório sem segredos), logs, status, MCP, rede, chaves.
- Imagens: escolha do gerador (Auto, Perchance, Pollinations, AI Horde, Together, Cloudflare, Hugging Face) e opção NSFW onde o serviço permite.
- Corrigido: "Internal Server Error" quando nenhuma IA responde (agora mensagem amigável + erro JSON), base64 tolerante, clima via pesquisa DuckDuckGo.
- Voz no Windows: edge-tts>=7.2, decodificador miniaudio, voz SAPI do Windows como reserva; HomeKit com botão "Liberar no firewall".

