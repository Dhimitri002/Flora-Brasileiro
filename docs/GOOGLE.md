# Google (Gmail e Agenda)
1. console.cloud.google.com → novo projeto → ative **Gmail API** e **Google Calendar API**.
2. Tela de consentimento OAuth: tipo Externo, adicione seu e-mail como usuário de teste.
3. Credenciais → **ID do cliente OAuth** → tipo *App para computador* → baixe o JSON.
4. Salve como `data/google_credentials.json`.
5. Integrações → **Conectar Google** (abre o navegador, você autoriza uma vez). O token fica em `data/google_token.json`.
Escopos: leitura de e-mail, enviar e-mail (pede autorização), agenda. Ferramentas de envio/criação ficam em "ask".
Alternativa: MCP `google-workspace` (veja MCP.md).
