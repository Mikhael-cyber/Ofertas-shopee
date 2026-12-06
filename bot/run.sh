#!/usr/bin/env bash
# Executa o monitor de ofertas Shopee.
# Uso:
#   ./run.sh              # uma varredura
#   ./run.sh --loop 30    # varredura a cada 30 minutos
set -euo pipefail
cd "$(dirname "$0")"

if [ "${1:-}" = "--loop" ]; then
    MINUTES="${2:-30}"
    exec python3 monitor.py --loop "$MINUTES"
fi

exec python3 monitor.py --once
