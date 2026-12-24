# OmniRoute Orquestrador

Template para transformar o [OmniRoute](https://github.com/diegosouzapw/OmniRoute) (gateway de IA local, com centenas de provedores e cotas gratuitas atrás de um endpoint só) num **sistema de rotinas diárias com IA**, com um **painel local** para ver tudo e editar modelos, prompts e instruções sem abrir código.

> 🇬🇧 *English summary at the bottom.*

O que vem pronto:

| Parte | O que faz |
|---|---|
| **16 sessões (combos)** | Conjuntos de modelos com failover, *fusion* (vários modelos + juiz) e *pipeline* (passos em cadeia): código, puzzles, pesquisa, conteúdo, carreira, lote, imagem. Arquivo: `sessoes/combos.json`. |
| **Rotinas diárias** | Pesquisa (lê seus PDFs/notas), carreira (aula + exercício corrigido no dia seguinte), dev (puzzle verificado, revisão de repositório, crítica de telas), conteúdo (ideias → posts → revisão "postar ou não" → roteiro de vídeo), lote (fila de prompts + saúde das sessões), rotinas personalizadas sem código e um resumo do dia. |
| **Painel local** | `http://localhost:20130`: estado do OmniRoute, agendamentos, relatórios, decisão de posts, aulas, **editor das sessões** (modelos, ordem, estratégia, prompt de cada passo, juiz, instrução de sistema, testar na hora, backup e restauração), editor dos prompts e do `config.json`, saúde e testes, e uma aba de **LeetCode** (enunciado, editor, rodar local, enviar ao LeetCode, publicar no GitHub, dicas da IA). |
| **Integrações** | Claude Code (lançador e configuração), conector MCP para o app Claude/Cursor, e configurações prontas para OpenCode, Codex CLI, Aider, Goose, Zed e VS Code. Veja **[docs/HARNESSES.md](docs/HARNESSES.md)**. |
| **Gerador de vídeo** | Roteiro → imagens → narração → MP4 vertical com legenda (opcional, precisa de ffmpeg). |

Tudo em Python só com a biblioteca padrão (o gerador de vídeo é a única parte com dependências). Funciona em Windows, Linux e macOS.

---

## Começo rápido (10 minutos)

**Pré-requisitos:** Python 3.11+, Node.js 22+ e o OmniRoute.

```bash
# 1. OmniRoute
npm install -g omniroute
omniroute                       # abre o Dashboard em http://localhost:20128
#    Dashboard → Providers: conecte provedores (veja docs/PROVEDORES.md para opções sem cartão)
#    Dashboard → Endpoints: copie a sua chave

# 2. Este template
git clone https://github.com/<voce>/<seu-repo>.git orquestrador   # ou "Use this template" no GitHub
cd orquestrador
python scripts/instalar.py      # cria config.json/.env, pede a chave, cria pastas, importa as 16 sessões e testa

# 3. Usar
python painel/painel.py         # painel em http://localhost:20130
python scripts/agendar.py --instalar   # agenda as rotinas (Agendador do Windows ou cron)
python agendador/omni_diario.py tudo   # ou rode tudo agora, uma vez
```

No Windows também dá para usar `scripts\painel.cmd`, `scripts\testar.cmd` e `scripts\reiniciar-painel.cmd` (duplo clique).

---

## Como está organizado

```
config.exemplo.json   → copie para config.json: perfil, rotinas e horários, limites, temas, rotinas personalizadas
.env.example          → copie para .env: OMNIROUTE_API_KEY (nunca vai para o Git)
comum.py              → configuração compartilhada (lida por tudo)
sessoes/              → combos.json + importar.py / exportar.py
agendador/            → omni_diario.py (rotinas) + prompts/*.md (um arquivo por etapa)
painel/               → painel.py (servidor local), index.html (interface), leetcode.py, testar_tudo.py
gerador-video/        → gerar_video.py + config.exemplo.toml
integracoes/          → claude-code/, mcp/, harnesses/ (OpenCode, Codex, Aider, Goose, Zed, VS Code)
scripts/              → instalar.py, agendar.py e atalhos .cmd/.sh
docs/                 → HARNESSES, PERSONALIZAR, PROVEDORES, PROBLEMAS
workspace/            → tudo o que é gerado (relatórios, aulas, posts, LeetCode...). Fica fora do Git.
```

Fluxo de uma rotina:

```
Agendador/cron ─▶ omni_diario.py <rotina>
                      │ lê config.json + prompts/*.md (troca {{OBJETIVO}}, {{TEMA}}, ...)
                      ├─▶ OmniRoute /v1/chat/completions  (sessão: code/principal, puzzle/pipeline, ...)
                      └─▶ Claude Code `claude -p` (opcional: quando a etapa precisa ler arquivos)
                      ▼
               workspace/relatorios/AAAA-MM-DD/<rotina>.md ─▶ consolidar ─▶ 00-RESUMO-DO-DIA.md ─▶ painel
```

---

## Personalizar (sem programar)

- **Seu objetivo, idioma e área:** `config.json` → `perfil`. Entra em todos os prompts.
- **Quais rotinas rodam e quando:** `config.json` → `jobs` (`ativo`, `horario`) e depois `python scripts/agendar.py --instalar`.
- **O que cada etapa pede à IA:** `agendador/prompts/*.md` (também editável no painel).
- **Quais modelos cada sessão usa, em que ordem e com qual estratégia:** pelo painel (aba Sessões) ou em `sessoes/combos.json` + `python sessoes/importar.py --atualizar`.
- **Uma rotina nova:** adicione um item em `jobs_personalizados` e um prompt em `agendador/prompts/`. Pronto, sem código.

Tudo isso, com exemplos, em **[docs/PERSONALIZAR.md](docs/PERSONALIZAR.md)**.

---

## Segurança e privacidade

- O painel escuta só em `127.0.0.1` e recusa chamadas de outros sites (checagem de `Origin`).
- Chaves ficam no `.env`; dados pessoais no `config.json`, `objetivos-semana.md` e `workspace/`. Os três estão no `.gitignore`.
- O painel faz backup das sessões antes de cada gravação e guarda cópias dos arquivos editados (`painel/backups/`).
- A API de gestão do OmniRoute é acessada com o token local da própria CLI (só vale na mesma máquina, sem senha).
- Na aba LeetCode, os cookies da sua sessão ficam só no seu computador e o enunciado do LeetCode nunca é publicado.
- Nada é postado em rede social automaticamente: o conteúdo gerado vira sugestão para você revisar.

---

## Harness: com o que usar o OmniRoute

Resumo do **[docs/HARNESSES.md](docs/HARNESSES.md)** (conferido em dez/2026):

| | Gratuitos (o app é grátis; com OmniRoute os modelos também podem ser) | Pagos |
|---|---|---|
| **Terminal** | OpenCode, Codex CLI, Aider, Goose, Claude Code (com chave do OmniRoute) | Claude Code com plano Pro/Max, Codex com plano do ChatGPT |
| **Editor** | Cline, Kilo Code, VS Code (Custom Endpoint), Zed (plano Free) | Cursor, Zed Pro, Copilot (sugestões inline) |
| **Agente autônomo** | OpenHands | — |
| **Evite** | Continue (descontinuado), Roo Code (arquivado) | |

---

## Problemas conhecidos

Os mais comuns (todos com solução em **[docs/PROBLEMAS.md](docs/PROBLEMAS.md)**): OmniRoute desligado faz as rotinas falharem; a rota de imagens não aceita sessões; o último passo de um *pipeline* não tem nova tentativa; cotas gratuitas dão 429 quando muitas chamadas são feitas seguidas; modelos gratuitos são aposentados sem aviso (mantenha fallbacks de provedores diferentes).

---

## English summary

A template that turns [OmniRoute](https://github.com/diegosouzapw/OmniRoute) (a local AI gateway that routes to hundreds of providers, many with free tiers) into a daily AI routine system: 16 ready-made combos (failover, fusion, pipeline), scheduled jobs (research reading, study lesson with next-day correction, verified coding puzzle, repo review, content ideas → posts → review → video script, batch queue, custom no-code jobs, daily summary), and a local dashboard (`http://localhost:20130`) to read every output and edit combos, prompts and config without touching code, plus a LeetCode tab. Python standard library only; Windows, Linux and macOS. Prompts and UI are in Brazilian Portuguese; set `perfil.idioma` in `config.json` to get answers in another language. Quick start: install OmniRoute (`npm i -g omniroute`), connect providers, then `python scripts/instalar.py` and `python painel/painel.py`. Harness guide: [docs/HARNESSES.md](docs/HARNESSES.md).

## Licença

MIT. O OmniRoute é um projeto independente (MIT) de [diegosouzapw/OmniRoute](https://github.com/diegosouzapw/OmniRoute); este template não é afiliado a ele. Bibliotecas incluídas: veja [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
