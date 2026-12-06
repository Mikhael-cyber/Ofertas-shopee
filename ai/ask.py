"""Assistente de ofertas com IA Gemini — micro-serviço só com stdlib.

Endpoints:
  GET  /                -> site/index.html (o catálogo com o widget de IA)
  GET  /deals.json      -> site/deals.json (o catálogo, lido do disco)
  GET  /app.js /styles.css /ai-widget.js -> arquivos estáticos do site
  GET  /api/health     -> {"status": "ok", "deals": N, "model": "..."}
  POST /api/ask        -> {"question": "..."} -> {"answer": "..."}

O assistente responde SEMPRE em pt-BR e SOMENTE com base nas ofertas
reais de site/deals.json. Se não houver oferta correspondente, ele diz
isso — nunca inventa produto, preço ou link.

A chave do Gemini NÃO fica aqui: em produção ela vem da variável
GEMINI_API_KEY no host (Railway/Render); no desenvolvimento local, o
cliente usa o helper do conector custom.gemini (credencial pelo cofre).

Uso local:
    python3 ai/ask.py            # http://127.0.0.1:8000
    PORT=8080 python3 ai/ask.py  # outra porta
"""

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gemini_client import generate, model_name  # noqa: E402

BASE_DIR = Path(__file__).resolve().parent.parent
SITE_DIR = BASE_DIR / "site"
DEALS_PATH = Path(os.environ.get("DEALS_PATH", str(SITE_DIR / "deals.json")))
MAX_DEALS_IN_PROMPT = 60

SYSTEM_PROMPT = """Você é o assistente do site "Ofertas Shopee", um catálogo de
ofertas da Shopee garimpadas no Telegram. Responda em português
brasileiro, de forma curta e direta (no máximo 6 linhas).

Regras obrigatórias:
- Use SOMENTE as ofertas da lista abaixo (nome, preço, categoria e link).
- Se nenhuma oferta corresponder à pergunta, diga claramente que não há
  oferta correspondente no catálogo no momento. Não invente produtos.
- Ao recomendar uma oferta, cite o nome, o preço exato e o link dela.
- Nunca invente preço, produto, especificação ou link.
- Não fale de lojas que não estejam na lista.
"""


def load_deals():
    try:
        data = json.loads(DEALS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    deals = data.get("deals", []) if isinstance(data, dict) else []
    return [d for d in deals if isinstance(d, dict)]


def format_price(value):
    try:
        return f"R$ {float(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return "preço não informado"


def build_catalog_text(deals):
    lines = []
    for deal in deals[:MAX_DEALS_IN_PROMPT]:
        title = str(deal.get("title") or "Oferta sem título").strip()
        price = format_price(deal.get("price"))
        category = str(deal.get("category") or "Outros").strip()
        link = str(deal.get("link") or "").strip()
        lines.append(f"- {title} | {price} | {category} | {link}")
    return "\n".join(lines)


def answer_question(question, deals):
    catalog = build_catalog_text(deals)
    if not catalog:
        return (
            "No momento o catálogo está vazio, então não tenho nenhuma oferta "
            "para recomendar. Volte mais tarde, que o robô atualiza as ofertas "
            "direto dos canais do Telegram."
        )
    prompt = (
        SYSTEM_PROMPT
        + "\nOFERTAS DO CATÁLOGO (única fonte de verdade):\n"
        + catalog
        + "\n\nPERGUNTA DO VISITANTE: "
        + question.strip()
        + "\n\nRESPOSTA:"
    )
    answer = generate(prompt)
    return answer.strip() or "Não consegui formular uma resposta agora. Tente de novo."


STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/ai-widget.js": ("ai-widget.js", "text/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/deals.json": ("deals.json", "application/json; charset=utf-8"),
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("[ask] %s - %s\n" % (self.address_string(), fmt % args))

    def _send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_static(self, filename, content_type):
        path = SITE_DIR / filename
        try:
            data = path.read_bytes()
        except OSError:
            self._send_json(404, {"error": "arquivo não encontrado"})
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/health":
            deals = load_deals()
            self._send_json(200, {
                "status": "ok",
                "deals": len(deals),
                "model": model_name(),
            })
            return
        if path in STATIC_FILES:
            filename, content_type = STATIC_FILES[path]
            self._send_static(filename, content_type)
            return
        self._send_json(404, {"error": "rota não encontrada"})

    def do_POST(self):
        path = urlparse(self.path).path
        if path != "/api/ask":
            self._send_json(404, {"error": "rota não encontrada"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > 4096:
            self._send_json(400, {"error": "pergunta vazia ou muito longa"})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except ValueError:
            self._send_json(400, {"error": "JSON inválido"})
            return
        question = str(payload.get("question") or "").strip()
        if not question:
            self._send_json(400, {"error": "informe uma pergunta"})
            return
        if len(question) > 500:
            self._send_json(400, {"error": "pergunta muito longa (máx. 500 caracteres)"})
            return
        try:
            answer = answer_question(question, load_deals())
        except Exception as exc:  # noqa: BLE001 - erro vira 502 honesto
            self._send_json(502, {
                "error": f"a IA não respondeu agora ({exc}). Tente de novo em instantes."
            })
            return
        self._send_json(200, {"answer": answer})


def main():
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "127.0.0.1")
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"[ask] Ofertas Shopee + Gemini em http://{host}:{port} "
          f"(modelo {model_name()}, {len(load_deals())} ofertas no catálogo)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[ask] encerrando.")


if __name__ == "__main__":
    main()
