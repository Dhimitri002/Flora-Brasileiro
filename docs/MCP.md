# MCP
Ligue servidores na aba Integrações. Cada ferramenta aparece como `mcp_<servidor>_<ferramenta>` e pede autorização por padrão.
Catálogo sugerido: fetch, filesystem, playwright, desktop-commander, google-workspace, memory.
Precisa de **Node.js** (npx) e/ou **uv** (uvx). Os nomes de pacote do catálogo (em `flora/tools/mcp_client.py`) devem ser conferidos — mudam com o tempo. Para servidor próprio, edite `mcp_servers` em `data/config.json`: `{"nome":{"command":"npx","args":["-y","pacote"],"env":{}}}`.
