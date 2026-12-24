#!/usr/bin/env bash
# Abre o Painel OmniRoute (http://localhost:20130). Ctrl+C para parar.
cd "$(dirname "$0")/.." && exec python3 painel/painel.py "$@"
