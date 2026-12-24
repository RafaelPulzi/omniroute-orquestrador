#!/usr/bin/env bash
# Reinicia o Painel OmniRoute em segundo plano
cd "$(dirname "$0")/.."
pkill -f "painel/painel.py" 2>/dev/null; sleep 1
nohup python3 painel/painel.py --sem-navegador >/dev/null 2>&1 &
echo "Painel reiniciado: http://localhost:20130"
