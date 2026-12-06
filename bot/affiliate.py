"""Conversão de links para links de afiliado Shopee.

ID de afiliado configurado: 18349461383 (Matheus, informado em
06/12/2026; padrão em bot/config.py, sobrescrevível pela variável de
ambiente SHOPEE_AFFILIATE_ID).

Como é aplicado: quando o ID está definido, a função acrescenta o
parâmetro `affiliate_id=<ID>` à query string do link, sem quebrar
links curtos (s.shopee.com.br) nem remover parâmetros existentes.
Ex.: https://s.shopee.com.br/abc123
  -> https://s.shopee.com.br/abc123?affiliate_id=18349461383

Atenção: os links de afiliado oficiais da Shopee são gerados dentro
do painel do programa de afiliados (ou via API de afiliados, com as
credenciais da conta). A marcação por parâmetro acima é o que o robô
consegue fazer sozinho; para garantia total de rastreamento da
comissão, gere os links no painel do programa de afiliados da Shopee
e, se preferir, o robô pode ser ajustado para usá-los. Os links
curtos s.shopee.com.br que vêm dos canais-fonte já carregam o
rastreamento do canal de origem — a conversão deles para o seu
afiliado passa pelo painel/API da Shopee.
"""

import os
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode

# Nome do parâmetro de afiliado usado no link. Pode mudar conforme o
# programa; ajuste via env SHOPEE_AFFILIATE_PARAM se necessário.
AFFILIATE_PARAM = os.environ.get("SHOPEE_AFFILIATE_PARAM", "affiliate_id")


def to_affiliate_link(url: str, affiliate_id: str = None) -> str:
    """Devolve o link de afiliado para `url`.

    - Sem `affiliate_id` (nem env SHOPEE_AFFILIATE_ID): retorna a URL
      original, inalterada.
    - Com `affiliate_id`: acrescenta o parâmetro de afiliado à query
      string, sem quebrar links curtos (s.shopee.com.br) nem remover
      parâmetros existentes. Se o parâmetro já existir, é substituído.

    Args:
        url: link original da oferta (shopee.com.br ou s.shopee.com.br).
        affiliate_id: ID de afiliado; se None, lê SHOPEE_AFFILIATE_ID.
    """
    if not url:
        return url
    aff_id = affiliate_id if affiliate_id is not None else os.environ.get(
        "SHOPEE_AFFILIATE_ID", ""
    )
    if not aff_id:
        return url

    parsed = urlparse(url.strip())
    query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() != AFFILIATE_PARAM.lower()
    ]
    query.append((AFFILIATE_PARAM, aff_id))
    return urlunparse((
        parsed.scheme,
        parsed.netloc,
        parsed.path,
        parsed.params,
        urlencode(query),
        parsed.fragment,
    ))
