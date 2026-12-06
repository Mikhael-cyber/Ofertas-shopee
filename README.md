# Ofertas Shopee — Robô Monitor + Site

Robô que monitora canais públicos do Telegram com ofertas da Shopee,
extrai as ofertas (título, preço, link, imagem, categoria, cupom),
gera um `deals.json` para um site estático e prepara os posts para
republicar no seu próprio canal do Telegram.

## Visão geral

1. O robô lê os canais-fonte (padrão: `@nerdofertas`, `@Fraguas84Oficial`,
   `@gpcrpromo`).
2. Extrai só links da Shopee (`shopee.com.br` / `s.shopee.com.br`) —
   links de outras lojas são ignorados.
3. Categoriza cada oferta por palavras-chave (Eletrônicos, Games, Casa,
   Beleza, Moda, Brinquedos, Esporte, Outros).
4. Salva/mescla tudo em `site/deals.json` (o site estático lê esse arquivo).
5. Para cada oferta nova, gera um `.txt` em `outbox/` com o texto pronto
   para postar (título, preço, link de afiliado, hashtags).
6. Se `BOT_TOKEN` e `CHANNEL` estiverem configurados, envia as ofertas
   novas ao canal de destino via Bot API do Telegram.

O robô funciona em duas vias:

- **(a) Telethon (principal):** com `TELEGRAM_API_ID` e
  `TELEGRAM_API_HASH`, conecta como cliente e lê as últimas mensagens
  dos canais-fonte.
- **(b) Fallback sem login:** sem credenciais, faz GET em
  `https://t.me/s/<canal>` e extrai os posts da página pública.
  Posts só com imagem e sem texto/link são ignorados (nunca inventa
  produto ou preço).

## Estrutura de pastas

```
ofertas-shopee/
├── README.md
├── .env.example         # modelo das variáveis (copie para .env)
├── bot/
│   ├── monitor.py       # ponto de entrada (--once / --loop N)
│   ├── scraper.py       # extração e categorização (funções puras)
│   ├── affiliate.py     # conversão para link de afiliado
│   ├── config.py        # variáveis de ambiente
│   ├── requirements.txt
│   └── run.sh           # executa uma vez ou em loop
├── site/
│   ├── index.html       # catálogo estático
│   ├── styles.css
│   ├── app.js
│   └── deals.json       # gerado pelo robô (lido pelo site estático)
├── data/
│   └── scraped_deals.json  # levantamento inicial (06/12/2026)
└── outbox/
    └── <id>.txt         # um arquivo por oferta nova, pronto para postar
```

## Link de afiliado Shopee

ID de afiliado configurado: **18349461383** (Matheus, informado em
06/12/2026). O robô aplica esse ID a todos os links de ofertas, no
site e nos posts:

- O link salvo em `site/deals.json` e o link dos textos em `outbox/`
  recebem o parâmetro `affiliate_id=18349461383`.
  Ex.: `https://s.shopee.com.br/abc123`
  → `https://s.shopee.com.br/abc123?affiliate_id=18349461383`
- Para trocar o ID, defina a variável `SHOPEE_AFFILIATE_ID`
  (ela tem prioridade sobre o padrão em `bot/config.py`).

Atenção: os links de afiliado oficiais da Shopee são gerados dentro
do painel do programa de afiliados (ou via API de afiliados). A
marcação por parâmetro é o que o robô consegue fazer sozinho; para
garantia total de rastreamento da comissão, gere os links no painel
do programa de afiliados da Shopee. Os links curtos
`s.shopee.com.br` que vêm dos canais-fonte já carregam o rastreamento
do canal de origem — a conversão deles para o seu afiliado passa pelo
painel/API da Shopee.

## Como rodar localmente

```bash
cd ofertas-shopee
python3 -m venv .venv
source .venv/bin/activate
pip install -r bot/requirements.txt
python3 bot/monitor.py --once
```

Ou, com o script:

```bash
./bot/run.sh            # uma varredura
./bot/run.sh --loop 30  # varredura a cada 30 minutos
```

Sem nenhuma credencial configurada, o robô roda o fallback sem login
e gera `site/deals.json` + arquivos em `outbox/`.

## Variáveis de ambiente

| Variável | Obrigatória | Descrição |
|---|---|---|
| `TELEGRAM_API_ID` | Não | ID da API do Telegram (via Telethon). |
| `TELEGRAM_API_HASH` | Não | Hash da API do Telegram (via Telethon). |
| `BOT_TOKEN` | Não | Token do bot do Telegram (criado no @BotFather). |
| `CHANNEL` | Não | Canal de destino, ex.: `@meucanal`. |
| `SHOPEE_AFFILIATE_ID` | Não | ID de afiliado Shopee. Padrão: `18349461383` (Matheus). |
| `SOURCE_CHANNELS` | Não | Canais-fonte, separados por vírgula. Padrão: `nerdofertas,Fraguas84Oficial,gpcrpromo`. |
| `DATA_PATH` | Não | Caminho do `deals.json`. Padrão: `site/deals.json`. |
| `OUTBOX_DIR` | Não | Pasta dos posts prontos. Padrão: `outbox/`. |

Exemplo:

```bash
export TELEGRAM_API_ID=123456
export TELEGRAM_API_HASH=abcdef...
export BOT_TOKEN=123456:ABC...
export CHANNEL=@meucanal
export SHOPEE_AFFILIATE_ID=seu_id
python3 bot/monitor.py --once
```

**Nunca** coloque tokens ou segredos no código ou no repositório —
só em variáveis de ambiente (ou em um arquivo `.env` fora do git).

## Como publicar o site no GitHub Pages

Conta GitHub: **Mikhael-cyber**. A criação do repositório
`ofertas-shopee` pela integração falhou em 06/12/2026 (erro 403 — o
app não tem permissão para criar repositórios), então o repositório
precisa ser criado manualmente pelo usuário no GitHub. Depois de
criar o repositório vazio `ofertas-shopee`:

```bash
cd ofertas-shopee
git remote add origin https://github.com/Mikhael-cyber/ofertas-shopee.git
git branch -M main
git push -u origin main
```

1. Em **Settings → Pages**, escolha a branch (`main`) e a pasta
   (`/site` ou a raiz, conforme a estrutura).
2. O site fica disponível em
   `https://mikhael-cyber.github.io/ofertas-shopee/`.
3. Cada vez que o robô gerar um `deals.json` novo, suba o arquivo
   atualizado (ou automatize com uma GitHub Action).

## Como hospedar o robô 24h

O robô precisa rodar continuamente (ou em intervalos) para manter o
`deals.json` atualizado. Opções:

### Railway

1. Crie um projeto no [Railway](https://railway.app) a partir do
   repositório.
2. Configure as variáveis de ambiente no painel do Railway.
3. Comando de start: `python3 bot/monitor.py --loop 30`
   (varredura a cada 30 minutos).

### Render

1. Crie um **Background Worker** no [Render](https://render.com)
   a partir do repositório.
2. Configure as variáveis de ambiente no painel do Render.
3. Comando de start: `python3 bot/monitor.py --loop 30`.

Em ambos os casos, o `deals.json` precisa chegar ao site: a forma
mais simples é o robô dar `git push` do arquivo atualizado (com um
token de deploy) ou enviar o JSON para onde o site o lê.

## O que falta configurar

- [x] **Afiliado Shopee** — ID `18349461383` configurado em
  `bot/config.py` (padrão) e documentado acima.
- [ ] **Bot do Telegram** — criar o bot no @BotFather para obter o
  `BOT_TOKEN` e definir o `CHANNEL` de destino (ex.: `@meucanal`).
  Sem eles, o robô só gera os arquivos em `outbox/` e não envia
  nada sozinho.
- [ ] **API do Telegram** (opcional) — obter `TELEGRAM_API_ID` e
  `TELEGRAM_API_HASH` em https://my.telegram.org para ativar a via
  Telethon. Sem elas, o robô usa o fallback sem login (`t.me/s/`),
  que já funciona.
- [ ] **Repositório GitHub** — o usuário (Mikhael-cyber) cria o
  repositório `ofertas-shopee` manualmente no GitHub; depois é só
  seguir os comandos de push da seção GitHub Pages acima.
