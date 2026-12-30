# Checklist: oficializar a Flora como parte da Loborgy Studios

> Guia prático, **não é aconselhamento jurídico**. Confirme valores, prazos e procedimentos no site do INPI / Receita / Junta Comercial ou com um advogado de PI e um contador. Nada aqui significa que algo já foi registrado.

## Situação hoje
Flora é um software em desenvolvimento por **Haru**, e a Loborgy Studios está no começo. Até a empresa existir formalmente, o direito autoral pertence à **pessoa física**; depois, convém **ceder/licenciar** a Flora à empresa por contrato.

## 1. Empresa (Loborgy Studios)
- [ ] Escolher formato (MEI / ME / SLU — um contador ajuda; atividade de desenvolvimento de software costuma ter CNAE próprio)
- [ ] Abrir CNPJ (Redesim / gov.br / contador) e conta PJ
- [ ] Registrar o domínio (ex.: `.com.br` via Registro.br) e e-mail profissional
- [ ] Reservar o nome/@ nas redes (Discord, GitHub, YouTube, X, Instagram)

## 2. Direito autoral / registro de programa de computador
- [ ] No Brasil o software é protegido por direito autoral (Lei 9.609/98), **mesmo sem registro**; o registro no **INPI** (programa de computador) dá prova de autoria/data. Usa-se hash do código-fonte, sem precisar expor o código.
- [ ] Guardar histórico (git), datas e quem escreveu cada parte (IA entra como ferramenta; revise a questão de autoria de código gerado por IA com advogado)
- [ ] Contrato de cessão/licença Haru → Loborgy Studios assim que o CNPJ existir

## 3. Marca
- [ ] Pesquisa de anterioridade no INPI para **"Flora"** (nome muito comum: provável conflito em classes de software/serviços — avaliar nome composto, ex.: "Flora by Loborgy") e para **"Loborgy Studios"**
- [ ] Depositar a marca nas classes certas (software/SaaS, entretenimento) — o INPI cobra taxa e a análise leva tempo
- [ ] Logotipo próprio (evite imagens de terceiros) e guardar os arquivos-fonte

## 4. Licenças e terceiros
- [ ] Manter `THIRD_PARTY_LICENSES` atualizado (bibliotecas Python/JS/Rust usadas)
- [ ] Voz/avatar/imagens: usar só material próprio ou com licença que permita uso comercial
- [ ] Bot de Discord: respeitar Termos de Desenvolvedor do Discord; não automatizar contas de usuário

## 5. LGPD
- [ ] Publicar Termos e Política (rascunhos nesta pasta) no site e dentro do app
- [ ] Definir encarregado/contato, prazo de retenção de diagnósticos e como atender pedidos de titulares
- [ ] Registro simples das operações de tratamento (o que, por quê, onde, por quanto tempo)

## 6. Antes de dar a Flora para outras pessoas
- [ ] Limpar `data/` e `.env` do pacote (o instalador já não os inclui)
- [ ] Mostrar aceite dos Termos (o app já pede no primeiro uso)
- [ ] Combinar por escrito que é versão de teste e que o envio de logs é opcional
