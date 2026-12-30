# Testes remotos com Cloudflare (v1.4)
Objetivo: um amigo testa a Flora e você recebe diagnósticos da máquina dele.

**Você (recebe):** página *Testes remotos → Eu recebo* → (instalar cloudflared: `winget install Cloudflare.cloudflared`) → *Ligar coletor + túnel* → copie o convite `FLORA-…` e mande ao amigo.
**Amigo:** página *Testes remotos → Eu estou testando* → cola o convite → *Ver o que seria enviado* → marca o aceite → *Aceitar e ligar*. Pode desligar a qualquer hora.

Segurança: só a porta 8788 do coletor vai ao túnel (a Flora principal, 8787, nunca). O coletor só aceita `/ingest` com chave secreta, até 64 KB e 20 envios/min por máquina. Enviado: versão, SO, recursos ligados, avisos/erros com segredos, e-mails, IPs e usuário do Windows removidos. Nunca: conversa, voz, tela, chaves. O endereço trycloudflare muda a cada reinício do túnel. Não é acesso remoto ao PC do amigo.
