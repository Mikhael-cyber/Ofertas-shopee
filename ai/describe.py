"""Job em lote: gera descrições curtas com o Gemini para as ofertas.

Para cada oferta em site/deals.json que ainda não tem `ai_blurb`, pede
ao Gemini uma descrição de 1 frase em pt-BR, usando só o título e o
preço — sem inventar especificações. Salva o resultado em `ai_blurb`
no próprio deals.json, preservando todos os outros campos.

A chave do Gemini NÃO fica aqui: em produção ela vem de GEMINI_API_KEY;
localmente, o cliente usa o helper do conector custom.gemini.

Uso:
    python3 ai/describe.py           # descreve só as ofertas sem ai_blurb
    python3 ai/describe.py --force   # redescreve todas as ofertas
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gemini_client import generate  # noqa: E402

BASE_DIR = Path(__file__).resolve().parent.parent
DEALS_PATH = Path(os.environ.get("DEALS_PATH", str(BASE_DIR / "site" / "deals.json")))


def format_price(value):
    try:
        return f"R$ {float(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return "preço não informado"


def describe_deal(deal):
    title = str(deal.get("title") or "").strip()
    price = format_price(deal.get("price"))
    prompt = (
        "Escreva uma descrição curta de UMA frase, em português, para este "
        "produto em oferta na Shopee, para exibir num cartão de ofertas:\n"
        f"Produto: {title}\n"
        f"Preço: {price}\n"
        "Use apenas informações presentes no título; não invente "
        "especificações técnicas, marcas ou recursos que o título não "
        "menciona. Responda somente com a frase, sem aspas."
    )
    text = generate(prompt).strip().strip('"').strip()
    # Segurança: uma frase, no máximo 280 caracteres.
    if len(text) > 280:
        text = text[:277].rstrip() + "..."
    return text


def main():
    parser = argparse.ArgumentParser(description="Gera ai_blurb para as ofertas.")
    parser.add_argument("--force", action="store_true",
                        help="redescreve todas as ofertas, mesmo as que já têm ai_blurb")
    args = parser.parse_args()

    try:
        data = json.loads(DEALS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"[describe] não consegui ler {DEALS_PATH}: {exc}")
        return 1
    deals = data.get("deals", []) if isinstance(data, dict) else []
    pending = [d for d in deals if args.force or not d.get("ai_blurb")]
    print(f"[describe] {len(pending)} de {len(deals)} ofertas para descrever.")

    done, failed = 0, 0
    for i, deal in enumerate(pending):
        title = str(deal.get("title") or "?")[:60]
        try:
            deal["ai_blurb"] = describe_deal(deal)
            done += 1
            print(f"[describe] {done}/{len(pending)} OK: {title}")
        except Exception as exc:  # noqa: BLE001 - segue para a próxima
            failed += 1
            print(f"[describe] FALHOU: {title} ({exc})")
        if i < len(pending) - 1:
            time.sleep(1)

    data["updated_at"] = datetime.now(timezone.utc).isoformat()
    DEALS_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[describe] pronto: {done} descrições geradas, {failed} falhas. "
          f"Arquivo atualizado: {DEALS_PATH}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
