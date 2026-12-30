# Casa inteligente

**HomeKit:** o Windows não tem como controlar acessórios HomeKit diretamente. A solução é o **Home Assistant** (grátis, roda num Raspberry/PC/NAS): ele importa acessórios HomeKit pela integração “HomeKit Device”, além de Zigbee, Tuya, Alexa, Google Home, TVs, etc. A Flora controla tudo pela API dele.

1. No Home Assistant: Perfil → Segurança → *Tokens de acesso de longa duração* → criar.
2. Na Flora: **Casa inteligente** → endereço (ex. `http://192.168.0.10:8123`) + token → *Salvar e testar*.
3. Pronto: “liga a luz da sala”, “coloca a luz do quarto em 40%”, “deixa a luz azul”, “ativa a cena cinema”, “desliga a tv”.

Segurança: fechaduras, portões/garagem e alarmes usam a ferramenta `home_secure`, que **sempre pede confirmação** do dono. `ha_call` (serviços avançados) e `mqtt_publish` também pedem.

Sem Home Assistant: Philips Hue (parear com o botão da bridge), WLED, tomadas Shelly/Tasmota (`smart_plug`), webhooks (IFTTT/Alexa/n8n), MQTT e Wake-on-LAN.

## HomeKit: parear com o iPhone (v1.4)
Página **HomeKit (iPhone)**: ligue a ponte, no iPhone abra **Casa → + → Adicionar acessório**, escaneie o QR (ou digite o código). Aparecem 4 interruptores (Flora ouvindo, Modo jogo, Flora calada, Bom dia) que servem para toque, Siri e automações. iPhone e PC na mesma rede Wi-Fi; se o Windows perguntar sobre firewall, permita redes privadas.
Limite: isso deixa o iPhone controlar a Flora. Para a Flora controlar seus aparelhos HomeKit, use o Home Assistant.
