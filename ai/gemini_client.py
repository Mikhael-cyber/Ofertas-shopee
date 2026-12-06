"""Cliente Gemini compartilhado por ai/ask.py e ai/describe.py.

Dois modos, sem nenhuma chave em arquivo, código, log ou variável
commitada no repositório:

- Produção (Railway/Render): define GEMINI_API_KEY no painel do host e
  o cliente chama a API REST do Gemini diretamente.
- Desenvolvimento local (nesta máquina): sem GEMINI_API_KEY, o cliente
  chama o helper do conector custom.gemini, que obtém a credencial pelo
  cofre. Caminho do helper: variável GEMINI_HELPER ou o padrão abaixo.

Modelo padrão: gemini-3.5-flash-lite (variável GEMINI_MODEL).
Nunca usar gemini-2.5-flash: ele não existe mais para novos usuários.
"""

import json
import os
import subprocess
import urllib.request

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_HELPER = os.path.expanduser(
    "~/workspace/custom-connectors/custom.gemini/bin/gemini.py"
)
API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def _generate_via_rest(prompt, model, api_key):
    url = f"{API_BASE}/{model}:generateContent?key={api_key}"
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
    request = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.build_opener().open(request, timeout=60) as response:
        payload = json.loads(response.read().decode("utf-8"))
    candidates = payload.get("candidates", [])
    if not candidates:
        raise RuntimeError(f"Gemini sem candidatos: {json.dumps(payload)[:300]}")
    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts).strip()


def _generate_via_helper(prompt, model):
    helper = os.environ.get("GEMINI_HELPER", DEFAULT_HELPER)
    result = subprocess.run(
        ["python3", helper, "--model", model],
        input=prompt.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=90,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"helper do Gemini falhou: {result.stderr.decode('utf-8', 'replace')[:300]}"
        )
    return result.stdout.decode("utf-8", "replace").strip()


def generate(prompt, model=None):
    """Gera texto com o Gemini. Retorna a string gerada."""
    model = model or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key:
        return _generate_via_rest(prompt, model, api_key)
    return _generate_via_helper(prompt, model)


def model_name():
    return os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
