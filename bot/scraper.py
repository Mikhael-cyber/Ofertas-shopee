"""Extração de ofertas Shopee a partir de posts do Telegram.

Funções puras e testáveis: recebem texto/HTML e devolvem dicts de ofertas.
Nenhuma função aqui faz rede nem lê credencial.
"""

import hashlib
import re
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode

from bs4 import BeautifulSoup

# Domínios aceitos como origem de oferta (apenas Shopee).
SHOPEE_HOSTS = {"shopee.com.br", "www.shopee.com.br", "s.shopee.com.br"}

# Parâmetros de rastreamento removidos na normalização do link.
TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "fbclid", "gclid", "igshid", "sp_atk", "xptdk", "_sm",
}

# Preço em R$: "R$ 1.625,00", "R$ 45", "R$ 45,90", "R$ 1.234,56".
# Atenção: a alternativa com separador de milhar precisa vir primeiro e
# exigir ao menos um grupo ".000"; senão "R$ 1625" casava só "162".
PRICE_RE = re.compile(r"R\$\s*(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{2}))?")

# Preço antigo ("de R$ X por R$ Y" ou "era R$ X")
OLD_PRICE_RE = re.compile(
    r"(?:de|era|antes)\s+R\$\s*(\d{1,3}(?:\.\d{3})*|\d+)(?:,(\d{2}))?",
    re.IGNORECASE,
)

# Cupom ("cupom: ABC123", "cupom ABC123")
COUPON_RE = re.compile(r"cupom[:\s]*([A-Z0-9]{3,20})", re.IGNORECASE)

# Palavras-chave por categoria (todas em minúsculas, sem acento normalizado
# na comparação — ver _norm()).
CATEGORIES = [
    ("Eletrônicos", [
        "fone", "monitor", "tv", "celular", "notebook", "carregador",
        "smartwatch", "caixa de som", "teclado", "mouse", "tablet",
        "smart tv", "soundbar", "webcam", "placa de video", "rtx",
        "geforce", "radeon", "gpu", "processador", "ssd", "memoria ram",
    ]),
    ("Games", [
        "ps5", "xbox", "nintendo", "jogo", "controle", "videogame",
        "headset gamer", "playstation", "switch",
    ]),
    ("Casa", [
        "panela", "sofá", "sofa", "cama", "mesa", "cadeira", "luminária",
        "luminaria", "air fryer", "geladeira", "fogão", "fogao", "liquidificador",
    ]),
    ("Beleza", [
        "perfume", "shampoo", "maquiagem", "creme", "skincare",
        "sérum", "serum", "hidratante",
    ]),
    ("Moda", [
        "camiseta", "tênis", "tenis", "calça", "calca", "vestido", "boné",
        "bone", "relógio", "relogio", "jaqueta", "moletom",
    ]),
    ("Brinquedos", [
        "lego", "boneca", "carrinho", "action figure", "pelúcia", "pelucia",
        "quebra-cabeça", "quebra-cabeca",
    ]),
    ("Esporte", [
        "bicicleta", "halter", "chuteira", "academia", "tênis de corrida",
        "colchonete", "corda",
    ]),
]


def _norm(text: str) -> str:
    """Minúsculas, sem acento, para comparação de palavras-chave."""
    import unicodedata
    text = text.lower()
    text = "".join(
        ch for ch in unicodedata.normalize("NFD", text)
        if unicodedata.category(ch) != "Mn"
    )
    return text


def _parse_price(match: re.Match) -> float:
    """Converte um match de PRICE_RE/OLD_PRICE_RE em float."""
    whole = match.group(1).replace(".", "")
    cents = match.group(2) or "00"
    return float(f"{whole}.{cents}")


def is_shopee_url(url: str) -> bool:
    """True se a URL pertence a shopee.com.br ou ao encurtador s.shopee.com.br."""
    try:
        host = urlparse(url).netloc.lower().split(":")[0]
    except Exception:
        return False
    return host in SHOPEE_HOSTS


def normalize_link(url: str) -> str:
    """Normaliza um link: minúsculas no host, remove parâmetros de
    rastreamento, preserva parâmetros de afiliado."""
    parsed = urlparse(url.strip())
    query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() not in TRACKING_PARAMS
    ]
    return urlunparse((
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        parsed.path,
        parsed.params,
        urlencode(query),
        "",
    ))


def deal_id(link: str) -> str:
    """Slug único e estável para a oferta: hash SHA-1 (12 hex) do link
    normalizado. Estável entre execuções do robô."""
    return hashlib.sha1(normalize_link(link).encode("utf-8")).hexdigest()[:12]


def categorize(title: str) -> str:
    """Categoria por palavras-chave no título; 'Outros' se nenhuma casar."""
    text = _norm(title or "")
    for category, keywords in CATEGORIES:
        for kw in keywords:
            if _norm(kw) in text:
                return category
    return "Outros"


def extract_price(text: str):
    """Retorna (price, old_price) em float ou None, a partir do texto."""
    prices = list(PRICE_RE.finditer(text or ""))
    if not prices:
        return None, None
    old = OLD_PRICE_RE.search(text)
    old_price = _parse_price(old) if old else None
    # O preço da oferta é o último valor R$ do texto (em geral o "por R$ X").
    price = _parse_price(prices[-1])
    if old_price is not None and old_price == price:
        old_price = None
    return price, old_price


def _pick_title(lines):
    """Escolhe o título do produto entre as linhas do post.

    Posts de ofertas começam com emoji e/ou nome do canal ("NERD OFERTAS",
    "Super Ofertas e Cupons"); o nome do produto é a linha de texto mais
    longa. Linhas só com emoji, URLs, preços e avisos são descartadas.
    """
    skip_words = ("cupom", "resgate", "link do produto", "anuncio",
                  "mais grupos", "views")
    candidates = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if "http" in line or "R$" in line:
            continue
        if any(w in line.lower() for w in skip_words):
            continue
        letters = sum(1 for ch in line if ch.isalpha())
        if letters < 10:
            continue
        candidates.append(line)
    if not candidates:
        return "Oferta Shopee"
    return max(candidates, key=len)


def _product_links(text: str, a_hrefs):
    """Links Shopee que são o produto (não a página de cupons).

    Se houver uma linha "Link do produto", valem os links dessa linha em
    diante. Senão, valem todos os links Shopee exceto os que estão em
    linhas de cupom ("Resgate todos os cupons desta página: ...").
    """
    lines = text.splitlines()
    marker = None
    for i, line in enumerate(lines):
        if "link do produto" in line.lower():
            marker = i
            break

    def urls_in(line):
        found = []
        for m in re.finditer(r"https?://[^\s)>\"]+", line):
            url = m.group(0).rstrip(".,;!")
            if is_shopee_url(url):
                found.append(url)
        return found

    if marker is not None:
        text_urls = []
        for line in lines[marker:]:
            text_urls.extend(urls_in(line))
    else:
        text_urls = []
        for line in lines:
            if "cupom" in line.lower():
                continue
            text_urls.extend(urls_in(line))

    dropped = set()
    for line in lines:
        if "cupom" in line.lower():
            dropped.update(urls_in(line))

    links = []
    for url in text_urls:
        if url not in links:
            links.append(url)
    for href in a_hrefs:
        href = href.strip()
        if not is_shopee_url(href):
            continue
        if href in dropped:
            continue
        if marker is not None and href not in text_urls:
            continue
        if href not in links:
            links.append(href)
    return links
    """Cupom no formato 'cupom: ABC123', ou None."""
    m = COUPON_RE.search(text or "")
    return m.group(1).upper() if m else None


def extract_coupon(text: str):
    """Cupom no formato 'cupom: ABC123', ou None."""
    m = COUPON_RE.search(text or "")
    return m.group(1).upper() if m else None


def extract_deals_from_text(text: str, channel: str, posted_at=None):
    """Extrai ofertas de um texto de post (via Telethon).

    Um post pode conter vários links; cada link Shopee vira uma oferta.
    Posts sem link Shopee são ignorados (retornam lista vazia).
    """
    deals = []
    if not text:
        return deals
    links = _product_links(text, [])
    if not links:
        return deals

    # Título: linha de texto mais longa (nome do produto); emojis e
    # cabeçalhos do canal são descartados por _pick_title().
    title = _pick_title(text.splitlines())

    price, old_price = extract_price(text)
    coupon = extract_coupon(text)

    for link in links:
        link = normalize_link(link)
        deals.append({
            "id": deal_id(link),
            "title": title,
            "price": price,
            "old_price": old_price,
            "link": link,
            "image": None,
            "category": categorize(title),
            "source_channel": channel,
            "posted_at": posted_at,
            "coupon": coupon,
        })
    return deals


def extract_deals_from_html(html: str, channel: str):
    """Extrai ofertas da página pública https://t.me/s/<canal>.

    Para cada post (.tgme_widget_message_wrap) coleta: texto, links
    (só Shopee), preço em R$, imagem se houver, data/hora se houver.
    Posts só com imagem e sem texto/link extraível são ignorados
    (o chamador pode contá-los via count_unprocessable_posts()).
    """
    soup = BeautifulSoup(html, "html.parser")
    deals = []
    seen_links = set()

    for post in soup.select(".tgme_widget_message_wrap"):
        text_el = post.select_one(".tgme_widget_message_text")
        text = text_el.get_text("\n", strip=True) if text_el else ""

        # Data/hora do post (atributo datetime do <time>).
        time_el = post.select_one("time")
        posted_at = None
        if time_el and time_el.has_attr("datetime"):
            posted_at = time_el["datetime"]

        # Imagem do post, se houver.
        img_el = post.select_one(".tgme_widget_message_photo_wrap img")
        image = img_el["src"] if img_el and img_el.has_attr("src") else None

        # Links do post: só o link do produto (não a página de cupons).
        # Vêm das tags <a> e de URLs soltas no texto.
        a_hrefs = [a["href"] for a in post.find_all("a", href=True)]
        links = _product_links(text, a_hrefs)

        if not links:
            continue  # sem link Shopee de produto: nada a extrair

        title = _pick_title(text.splitlines())

        price, old_price = extract_price(text)
        coupon = extract_coupon(text)

        for link in links:
            link = normalize_link(link)
            if link in seen_links:
                continue
            seen_links.add(link)
            deals.append({
                "id": deal_id(link),
                "title": title,
                "price": price,
                "old_price": old_price,
                "link": link,
                "image": image,
                "category": categorize(title),
                "source_channel": channel,
                "posted_at": posted_at,
                "coupon": coupon,
            })
    return deals


def count_unprocessable_posts(html: str) -> int:
    """Conta posts sem texto e sem link extraível (só imagem, por ex.):
    são ignorados pelo extrator e nunca viram oferta inventada."""
    soup = BeautifulSoup(html, "html.parser")
    count = 0
    for post in soup.select(".tgme_widget_message_wrap"):
        text_el = post.select_one(".tgme_widget_message_text")
        text = text_el.get_text(strip=True) if text_el else ""
        links = [
            a["href"] for a in post.find_all("a", href=True)
            if is_shopee_url(a["href"])
        ]
        if not text and not links:
            count += 1
    return count


def dedupe_deals(deals):
    """Deduplica por link normalizado (mantém a primeira ocorrência)."""
    seen = {}
    for deal in deals:
        key = normalize_link(deal["link"])
        if key not in seen:
            seen[key] = deal
    return list(seen.values())


def dedupe_by_product(deals):
    """Deduplica o mesmo produto republicado com links curtos diferentes
    (mesmo título + mesmo preço): mantém o post mais recente."""
    best = {}
    for deal in deals:
        key = (_norm(deal.get("title") or ""), deal.get("price"))
        current = best.get(key)
        if current is None or (deal.get("posted_at") or "") >= (
            current.get("posted_at") or ""
        ):
            best[key] = deal
    return list(best.values())
