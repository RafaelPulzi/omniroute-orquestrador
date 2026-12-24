#!/usr/bin/env bash
# Teste completo (use --rapido para pular as sessões pesadas)
cd "$(dirname "$0")/.." && exec python3 painel/testar_tudo.py "$@"
