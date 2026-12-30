# Discord
1. discord.com/developers/applications → sua aplicação → **Bot** → copie o token.
2. Em **Bot > Privileged Gateway Intents** ligue **Message Content** e **Server Members**.
3. Coloque token, client id e secret em Provedores (ou `.env`).
4. Integrações → Discord: informe **seu ID de usuário** em "IDs dos donos" (Modo desenvolvedor do Discord → botão direito em você → Copiar ID).
5. Use o **link de convite** mostrado na aba (permissões de texto e voz).
6. Ligue e clique *Salvar e (re)conectar*.

Comportamento: responde a menções, ao nome "Flora" e a DMs do dono. Em chamada: "Entrar na chamada"; ela ouve (VAD + Whisper), responde falando. Para ouvir: `discord-ext-voice-recv` (já em requirements/discord.txt). Estranhos conversam, mas não acionam ferramentas do PC.
Receber áudio no Discord é uma API não oficial: pode quebrar com atualizações.


## Bot de comandos (v1.3)
A Flora agora também é um bot completo. Prefixo `!` ou barra `/` (mude em Discord → Bot de comandos). `/ajuda` mostra tudo por categoria.

| Categoria | Exemplos |
|---|---|
| Economia e XP (Loritta/MEE6) | /daily /trabalhar /saldo /pagar /roubar /depositar /rank /top /perfil /casar /loja /comprar /rep |
| Jogos | /velha /ligue4 /forca /adivinha /quiz /quizia (IA cria a pergunta) /ppt /slots /blackjack /roleta /coinflip /dado |
| Gifs e diversão | /gif busca, /reagir abraço @fulano (e `!abracar`, `!beijar`, `!tapa`, `!dancar`…), /meme, /animal, /8ball, /ship |
| Colecionáveis (Mudae) | /w sorteia personagem (botão reivindicar), /harem, /im, /vender, /dar |
| Música (Lofi/Loritta) | /lofi, /tocar nome-ou-link, /fila, /pular, /volume, /repetir |
| Moderação (Carl-bot/Dyno) | /banir /expulsar /mutar /limpar /avisar /slowmode /trancar /automod /logs |
| Comunidade | /boasvindas /autocargo /painelcargos /enquete /sorteio /ticketpainel /starboard /lembrar /afk /tag /sugestao |
| IA e utilidades | /perguntar /resumir (últimas mensagens) /traduzir /imagine /pesquisar /clima /dolar /cep /anime /calc |

Notas honestas:
- A Discord limita a 100 comandos de barra; são 92. Todos funcionam também com `!`.
- Gifs: sem chave usa nekos.best (reações) e chaves públicas de demonstração do Tenor/Giphy (podem parar). Coloque uma chave grátis na tela do Discord para ficar estável.
- Música precisa de `yt-dlp`, `PyNaCl` e ffmpeg (o instalador cuida). Quando a Flora fala na call, a música pausa e recomeça.
- Colecionáveis usam a API Jikan (MyAnimeList); pode ficar lenta em horários de pico.
- Moderação: o cargo do bot precisa estar **acima** dos cargos que ele vai moderar.
- Banco de dados do bot: `data/bot.db` (nunca é tocado por atualizações).
