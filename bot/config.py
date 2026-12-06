"""Configuração do robô monitor de ofertas Shopee.

Todas as credenciais vêm de variáveis de ambiente. Nada de segredo é
hardcodado aqui — sem elas, o robô roda apenas o fallback sem login
(t.me/s/<canal>) e gera os arquivos locais em outbox/.
"""

import os
from pathlib import Path

# Diretório base do projeto: ~/workspace/ofertas-shopee/
BASE_DIR = Path(__file__).resolve().parent.parent

# --- Telegram (API de usuário, via Telethon) ---
TELEGRAM_API_ID = os.environ.get("TELEGRAM_API_ID", "")
TELEGRAM_API_HASH = os.environ.get("TELEGRAM_API_HASH", "")

# --- Bot do Telegram (envio das ofertas ao canal de destino) ---
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
CHANNEL = os.environ.get("CHANNEL", "")  # ex.: @meucanal

# --- Afiliado Shopee ---
# ID de afiliado do Matheus (informado em 06/12/2026). Pode ser
# sobrescrito pela variável de ambiente SHOPEE_AFFILIATE_ID.
SHOPEE_AFFILIATE_ID = os.environ.get("SHOPEE_AFFILIATE_ID", "18349461383")

# --- Canais-fonte (públicos), separados por vírgula ---
SOURCE_CHANNELS = [
    c.strip().lstrip("@")
    for c in os.environ.get(
        "SOURCE_CHANNELS", "nerdofertas,Fraguas84Oficial,gpcrpromo"
    ).split(",")
    if c.strip()
]

# --- Caminhos de saída ---
DATA_PATH = Path(
    os.environ.get("DATA_PATH", str(BASE_DIR / "site" / "deals.json"))
)
OUTBOX_DIR = Path(
    os.environ.get("OUTBOX_DIR", str(BASE_DIR / "outbox"))
)

# Sessão do Telethon (arquivo local, criado só quando há credenciais)
SESSION_FILE = os.environ.get(
    "TELEGRAM_SESSION", str(BASE_DIR / "bot" / "monitor.session")
)

# Quantas mensagens recentes ler por canal (via Telethon)
MESSAGE_LIMIT = int(os.environ.get("MESSAGE_LIMIT", "50"))
