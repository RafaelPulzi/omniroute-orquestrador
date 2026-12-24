#!/usr/bin/env bash
# claude-omni: abre o Claude Code usando as sessões do OmniRoute como modelos (só nesta execução).
# O comando `claude` normal continua usando a sua conta Anthropic.
# Uso: ./integracoes/claude-code/claude-omni.sh [argumentos do claude]
set -euo pipefail
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
[ -f "$RAIZ/.env" ] && set -a && . "$RAIZ/.env" && set +a
: "${OMNIROUTE_API_KEY:?preencha OMNIROUTE_API_KEY no .env}"
export ANTHROPIC_BASE_URL="${OMNIROUTE_URL:-http://localhost:20128}"
export ANTHROPIC_AUTH_TOKEN="$OMNIROUTE_API_KEY"
export ANTHROPIC_API_KEY=""
export ANTHROPIC_MODEL="${ORQ_MODELO:-code/principal}"
export ANTHROPIC_DEFAULT_SONNET_MODEL="code/principal"
export ANTHROPIC_DEFAULT_SONNET_MODEL_NAME="OmniRoute: code/principal"
export ANTHROPIC_DEFAULT_OPUS_MODEL="puzzle/agente"
export ANTHROPIC_DEFAULT_OPUS_MODEL_NAME="OmniRoute: puzzle/agente"
export ANTHROPIC_DEFAULT_HAIKU_MODEL="code/rapido"
export ANTHROPIC_DEFAULT_HAIKU_MODEL_NAME="OmniRoute: code/rapido"
export ANTHROPIC_CUSTOM_MODEL_OPTION="geral/generalista"
export ANTHROPIC_CUSTOM_MODEL_OPTION_NAME="OmniRoute: geral/generalista"
# Versões recentes do Claude Code avisam sobre IDs de modelo desconhecidos; isto declara a janela de contexto.
export CLAUDE_CODE_MAX_CONTEXT_TOKENS="${CLAUDE_CODE_MAX_CONTEXT_TOKENS:-128000}"
exec claude "$@"
