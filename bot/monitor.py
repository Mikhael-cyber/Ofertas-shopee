"""Robô monitor de ofertas Shopee — ponto de entrada.

Lê os canais-fonte do Telegram por duas vias:
  (a) Telethon (principal), quando TELEGRAM_API_ID e TELEGRAM_API_HASH
      estiverem definidos;
  (b) Fallback sem login: GET em https://t.me/s/<canal> + BeautifulSoup.

Ofertas novas vão para site/deals.json (mesclado com o existente) e
para outbox/ (um .txt por oferta nova, pronto para postar). Se BOT_TOKEN
e CHANNEL estiverem definidos, as ofertas novas também são enviadas ao
canal de destino via Bot API. Sem credenciais, nada quebra: o robô
apenas loga e segue com o que pode fazer.

Uso:
    python3 bot/monitor.py --once            # uma varredura
    python3 bot/monitor.py --loop 30         # varredura a cada 30 min
"""

import argparse
import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402
from affiliate import to_affiliate_link  # noqa: E402
from scraper import (  # noqa: E402
    count_unprocessable_posts,
    dedupe_by_product,
    dedupe_deals,
    extract_deals_from_html,
    extract_deals_from_text,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("monitor")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    )
}


# ---------------------------------------------------------------- helpers

def format_price(value):
    """R$ 1.625,00 a partir de float; '' se None."""
    if value is None:
        return ""
    return "R$ {:,.2f}".format(value).replace(",", "X").replace(".", ",").replace("X", ".")


def post_text(deal: dict) -> str:
    """Texto pronto para postar no canal de destino."""
    lines = [f"🔥 {deal['title']}"]
    if deal.get("price") is not None:
        if deal.get("old_price"):
            lines.append(
                f"De {format_price(deal['old_price'])} por "
                f"{format_price(deal['price'])}"
            )
        else:
            lines.append(f"Por apenas {format_price(deal['price'])}")
    if deal.get("coupon"):
        lines.append(f"🏷️ Cupom: {deal['coupon']}")
    lines.append(f"👉 {to_affiliate_link(deal['link'], config.SHOPEE_AFFILIATE_ID)}")
    lines.append("")
    lines.append("#Shopee #Ofertas #Promoção")
    return "\n".join(lines)


def load_existing_deals() -> dict:
    """Deals já salvos, indexados por id ({} se o arquivo não existir).

    Aceita os dois formatos: {"deals": [...]} (atual) e lista pura
    (formato antigo, mantido por compatibilidade).
    """
    if not config.DATA_PATH.exists():
        return {}
    try:
        data = json.loads(config.DATA_PATH.read_text(encoding="utf-8"))
        items = data.get("deals") if isinstance(data, dict) else data
        return {d["id"]: d for d in items if isinstance(d, dict) and "id" in d}
    except (json.JSONDecodeError, OSError, AttributeError) as exc:
        log.warning("Não foi possível ler %s (%s); começando do zero.",
                    config.DATA_PATH, exc)
        return {}


def save_deals(deals_by_id: dict) -> None:
    """Salva deals.json no formato {"updated_at": ..., "deals": [...]}
    (é o formato que o site estático lê: data.deals), ordenado por
    posted_at decrescente (sem data por último)."""
    deals = sorted(
        deals_by_id.values(),
        key=lambda d: (d.get("posted_at") or "", d.get("id") or ""),
        reverse=True,
    )
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "deals": deals,
    }
    config.DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    config.DATA_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log.info("Salvo %s com %d ofertas.", config.DATA_PATH, len(deals))


def write_outbox(deal: dict) -> Path:
    """Um .txt por oferta nova em outbox/, com o texto pronto para postar."""
    config.OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    path = config.OUTBOX_DIR / f"{deal['id']}.txt"
    path.write_text(post_text(deal), encoding="utf-8")
    return path


def send_to_channel(deal: dict) -> bool:
    """Envia a oferta ao canal via Bot API. False se não configurado/falhou."""
    if not config.BOT_TOKEN or not config.CHANNEL:
        return False
    url = f"https://api.telegram.org/bot{config.BOT_TOKEN}/sendMessage"
    try:
        resp = requests.post(
            url,
            json={"chat_id": config.CHANNEL, "text": post_text(deal)},
            timeout=30,
        )
        resp.raise_for_status()
        return True
    except requests.RequestException as exc:
        log.warning("Falha ao enviar oferta %s ao canal: %s", deal["id"], exc)
        return False


def process_deals(deals):
    """Dedup (por link e por produto), aplica o link de afiliado,
    merge com o existente, salva, gera outbox e envia as novas."""
    deals = dedupe_by_product(dedupe_deals(deals))
    for d in deals:
        d["link"] = to_affiliate_link(d["link"], config.SHOPEE_AFFILIATE_ID)
    existing = load_existing_deals()
    new_deals = [d for d in deals if d["id"] not in existing]
    for d in deals:
        existing[d["id"]] = d  # atualiza por id
    save_deals(existing)

    sent = 0
    for deal in new_deals:
        path = write_outbox(deal)
        log.info("Nova oferta: %s (%s) -> %s", deal["title"], deal["id"], path)
        if send_to_channel(deal):
            sent += 1
    if new_deals:
        log.info("%d oferta(s) nova(s); %d enviada(s) ao canal.", len(new_deals), sent)
    else:
        log.info("Nenhuma oferta nova nesta varredura.")
    return len(new_deals)


# ---------------------------------------------------------------- vias

def fetch_via_telethon():
    """Via (a): Telethon. Retorna lista de deals (pode ser vazia)."""
    if not config.TELEGRAM_API_ID or not config.TELEGRAM_API_HASH:
        log.info(
            "Via Telethon pulada: TELEGRAM_API_ID/TELEGRAM_API_HASH não definidos."
        )
        return []
    try:
        from telethon import TelegramClient
    except ImportError:
        log.warning("Telethon não instalado; via (a) indisponível.")
        return []

    deals = []
    try:
        client = TelegramClient(
            config.SESSION_FILE,
            int(config.TELEGRAM_API_ID),
            config.TELEGRAM_API_HASH,
        )
        with client:
            for channel in config.SOURCE_CHANNELS:
                try:
                    messages = client.get_messages(
                        channel, limit=config.MESSAGE_LIMIT
                    )
                except Exception as exc:
                    log.warning("Telethon: erro ao ler @%s: %s", channel, exc)
                    continue
                count = 0
                for msg in messages:
                    text = msg.message or ""
                    if not text:
                        continue
                    posted_at = (
                        msg.date.isoformat() if getattr(msg, "date", None) else None
                    )
                    found = extract_deals_from_text(text, channel, posted_at)
                    count += len(found)
                    deals.extend(found)
                log.info("Telethon: @%s -> %d oferta(s).", channel, count)
    except Exception as exc:
        log.warning("Via Telethon falhou (%s); seguindo com o fallback.", exc)
    return deals


def fetch_via_web():
    """Via (b): fallback sem login — GET em https://t.me/s/<canal>."""
    deals = []
    for channel in config.SOURCE_CHANNELS:
        url = f"https://t.me/s/{channel}"
        try:
            resp = requests.get(url, headers=HEADERS, timeout=30)
            resp.raise_for_status()
        except requests.RequestException as exc:
            log.warning("Fallback web: erro ao buscar %s: %s", url, exc)
            continue
        found = extract_deals_from_html(resp.text, channel)
        skipped = count_unprocessable_posts(resp.text)
        if skipped:
            log.info(
                "Fallback web: @%s -> %d post(s) sem texto/link ignorado(s).",
                channel, skipped,
            )
        log.info("Fallback web: @%s -> %d oferta(s).", channel, len(found))
        deals.extend(found)
    return deals


def run_once():
    """Uma varredura completa: Telethon (se possível) + fallback web."""
    log.info("Iniciando varredura — canais: %s", ", ".join(config.SOURCE_CHANNELS))
    deals = fetch_via_telethon()
    if not deals:
        log.info("Nenhuma oferta via Telethon; tentando fallback web (sem login).")
    deals.extend(fetch_via_web())
    if not deals:
        log.warning("Nenhuma oferta extraída de nenhuma via nesta varredura.")
        return 0
    return process_deals(deals)


def main():
    parser = argparse.ArgumentParser(description="Monitor de ofertas Shopee")
    parser.add_argument("--once", action="store_true",
                        help="executa uma varredura e sai")
    parser.add_argument("--loop", type=int, metavar="MINUTOS",
                        help="repete a varredura a cada N minutos")
    args = parser.parse_args()

    if args.loop:
        log.info("Modo loop: varredura a cada %d minuto(s).", args.loop)
        while True:
            run_once()
            time.sleep(args.loop * 60)
    else:
        run_once()


if __name__ == "__main__":
    main()
