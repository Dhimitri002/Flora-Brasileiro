# Atualizações da Flora

Você **não precisa mais reinstalar**. Cada atualização vem como um arquivo `flora-update-X.zip`.

## Como aplicar
1. Abra a Flora → aba **Atualizações**.
2. Arraste o `.zip` para a caixa (ou clique para escolher).
3. Confira a prévia (o que muda, versão, dependências) e clique **Aplicar**.
4. A Flora faz backup, troca os arquivos, instala dependências novas e reinicia sozinha.

Se algo der errado, a própria Flora restaura o backup. Também dá para voltar a qualquer
backup na mesma aba (**Backups → Restaurar**). São mantidos os 5 últimos.

## O que NUNCA é tocado
`data/` (memórias, fotos, histórico), `.env` (suas chaves), `venv/` e sua configuração.

## Primeira atualização (a versão instalada ainda não tem a aba)
Extraia o zip da atualização **por cima da pasta de instalação**
(`C:\Users\Haru\AppData\Local\Flora`) e abra a Flora. Dependências novas são instaladas
na primeira abertura (arquivo `update_pending.json`). Depois disso, use sempre a aba.

## Gerar um pack (quem desenvolve)
```
python scripts/make_update.py --version 1.2.1 --name "Flora 1.2.1" --note "o que mudou" \
    --pip pacote --remove flora/arquivo_velho.py --only flora
```
Formato: `manifest.json` {name, version, min_version, notes, pip, remove, restart, sha256},
pastas `flora/ requirements/ docs/ desktop/ installer/ scripts/ tools/` e, opcional, `migrate.py`.
Caminhos fora dessas pastas, com `..` ou que apontem para `data/`, `.env`, `venv/` são ignorados.
