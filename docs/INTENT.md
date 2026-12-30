# Motor de intenção (entre você e o cérebro)
Antes de o LLM responder, `flora/engines/intent.py` classifica a frase:
- **chat**: só conversa. O LLM nem vê as ferramentas, então não tem como "quebrar" tentando executar algo.
- **direct**: comando claro ("abre o discord", "volume 30", "que horas são"). Executa a ferramenta direto (regras em português, sem LLM) e o LLM só narra o resultado.
- **agent**: pedido de vários passos. Aí sim usa o protocolo de ferramentas.
Se as regras não pegam e a frase parece um pedido, um classificador LLM curto devolve JSON, que é validado contra o catálogo (ferramenta existe? argumentos certos?). Inválido vira `agent`/`chat`, nunca erro.
Estranhos no Discord sempre caem em chat. Desligue em Persona > Motores (`engines.intent`).
Adicionar um comando: uma linha `rule(...)` em `intent.py` + a ferramenta em `tools/skills.py`.
