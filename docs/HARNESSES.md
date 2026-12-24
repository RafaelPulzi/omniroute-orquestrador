# Harnesses para usar com o OmniRoute

*Harness* é o programa que "segura" o modelo e o transforma em agente: lê e edita arquivos, roda comandos, chama ferramentas. O OmniRoute entra **por baixo**: o harness acha que fala com a OpenAI ou com a Anthropic, e o OmniRoute escolhe o modelo real (inclusive gratuitos, com failover).

Endereços do OmniRoute (padrão):

| Formato | Base URL | Quem usa |
|---|---|---|
| OpenAI Chat Completions | `http://localhost:20128/v1` | OpenCode, Cline, Kilo Code, Aider, Goose, Zed, VS Code, Cursor |
| OpenAI Responses | `http://localhost:20128/v1` | Codex CLI (exige este formato em provedores próprios) |
| Anthropic Messages | `http://localhost:20128` | Claude Code |

**Chave:** Dashboard do OmniRoute → Endpoints. **Modelo:** o nome de uma sessão (`code/principal`, `code/rapido`, `puzzle/agente`...) ou um `provedor/modelo`.

> **Atalho oficial:** o OmniRoute configura vários harnesses sozinho.
> `omniroute configure <ferramenta>` escreve a configuração da ferramenta, e `omniroute run <ferramenta> --model <sessão>` abre a ferramenta já apontada, sem gravar nada.
> Ferramentas suportadas nos comandos: claude, codex, opencode, qwen, aider, goose, gemini, cline, continue, kilo.

> **Qual sessão usar num harness?** Use sessões com estratégia *priority* (`code/principal`, `code/rapido`, `puzzle/agente`, `geral/generalista`). Sessões *fusion* e *pipeline* (`puzzle/conselho`, `puzzle/pipeline`, `conteudo/roteiro-video`...) são ótimas por API e pelo painel, mas **não fazem chamadas de ferramenta**, então agentes travam com elas.

Preços e situação conferidos em **dezembro de 2026**. Isso muda rápido: confira no site antes de assinar algo.

---

## 1. Gratuitos e de código aberto

O programa custa zero. Com o OmniRoute e provedores gratuitos, o uso também pode custar zero.

### OpenCode (terminal) — melhor escolha geral
- Agente de terminal de código aberto (MIT), o mais popular da categoria em 2026, com mais de 75 provedores.
- **Configurar:** `omniroute configure opencode`, ou o plugin `@omniroute/opencode-provider`, ou copie [`integracoes/harnesses/opencode.json`](../integracoes/harnesses/opencode.json) para `~/.config/opencode/opencode.json`.
- Versões novas do OpenCode também aceitam este formato:
  ```jsonc
  { "providers": { "omniroute": {
      "name": "OmniRoute", "env": ["OMNIROUTE_API_KEY"],
      "package": "@opencode/ai/providers/openai-compatible",
      "settings": { "baseURL": "http://localhost:20128/v1" },
      "models": { "code/principal": {} } } } }
  ```

### Cline (VS Code)
- Extensão gratuita (Apache-2.0), muito popular. Você só paga os tokens, e com o OmniRoute eles podem ser gratuitos. O ClinePass (hospedado, a partir de US$ 9,99/mês) é opcional.
- **Configurar:** ⚙ → API Provider **OpenAI Compatible** → Base URL `http://localhost:20128/v1` → API Key (a do OmniRoute) → Model ID `code/principal`.

### Kilo Code (VS Code, JetBrains, CLI)
- Gratuito e de código aberto, junta os modos do antigo Roo Code com o modelo "traga sua chave" do Cline. É o caminho de migração para quem usava o Roo Code.
- A cota gratuita hospedada acabou em 23/03/2026: "grátis" agora é a ferramenta, e o OmniRoute cobre os modelos. O Kilo Pass (a partir de US$ 19/mês) é opcional.
- **Configurar:** `omniroute configure kilo`, ou Settings → Provider **OpenAI Compatible** → Base URL `http://localhost:20128/v1` + chave + modelo.

### Codex CLI (terminal, OpenAI)
- Código aberto (Apache-2.0). Com conta OpenAI, vem incluído nos planos do ChatGPT (inclusive o Free). Com o OmniRoute, usa qualquer modelo.
- Provedores próprios precisam de `wire_api = "responses"`, que o OmniRoute oferece em `/v1`.
- **Configurar:** `omniroute configure codex`, ou adicione [`integracoes/harnesses/codex-config.toml`](../integracoes/harnesses/codex-config.toml) ao `~/.codex/config.toml` e rode `codex --profile omniroute`.

### Aider (terminal, focado em git)
- Apache-2.0. Edita o repositório e faz commits.
- **Configurar:** [`integracoes/harnesses/aider.conf.yml`](../integracoes/harnesses/aider.conf.yml), ou:
  ```bash
  export OPENAI_API_BASE=http://localhost:20128/v1
  export OPENAI_API_KEY=<chave do OmniRoute>
  aider --model openai/code/principal     # o prefixo openai/ é obrigatório
  ```

### Goose (terminal e desktop)
- De código aberto (originalmente da Block), com extensões via MCP.
- **Configurar:** [`integracoes/harnesses/goose.env`](../integracoes/harnesses/goose.env), ou `goose configure` → OpenAI. **Atenção:** `OPENAI_HOST=http://localhost:20128` vai sem `/v1`, senão o caminho dobra e dá 404.

### OpenHands (agente autônomo, web/CLI)
- MIT, roda tarefas inteiras sozinho. Aceita modelo e Base URL próprios: use `openai/code/principal` com Base URL `http://localhost:20128/v1`.

---

## 2. Gratuitos, mas não de código aberto

### Claude Code (terminal) — com a chave do OmniRoute
- Para usar o OmniRoute, defina `ANTHROPIC_BASE_URL` e `ANTHROPIC_AUTH_TOKEN`. Só a Base URL, sem a credencial do gateway, não substitui a sua assinatura.
- **Neste template:**
  - `integracoes/claude-code/claude-omni.sh` (ou `.cmd`) abre o Claude Code com as sessões nos lugares de Sonnet, Opus e Haiku, sem mexer no seu `claude` normal.
  - `integracoes/claude-code/settings.local.exemplo.json` faz o mesmo por projeto.
  - Equivalente oficial: `omniroute run claude --model code/principal`.
- Versões recentes avisam sobre IDs de modelo desconhecidos. Defina `CLAUDE_CODE_MAX_CONTEXT_TOKENS` (os lançadores já fazem isso).
- As rotinas deste template usam o Claude Code automaticamente quando ele está instalado (`usar_claude_code: "auto"`).

### VS Code (chat nativo) — sem conta do GitHub
- Desde o VS Code 1.122, "traga sua chave" funciona **sem login no GitHub**, com chat, ferramentas e servidores MCP. Sugestões inline e NES ainda pedem login no GitHub.
- **Configurar:** Command Palette → **Chat: Manage Language Models** → Add → **Custom Endpoint**. Exemplo em [`integracoes/harnesses/vscode-chatLanguageModels.json`](../integracoes/harnesses/vscode-chatLanguageModels.json). Alternativa: a extensão **OmniCopilot** (procure "OmniRoute" no Marketplace/Open VSX).

### Zed (editor) — plano Free
- O plano Personal é grátis para sempre e permite uso ilimitado com as suas chaves ou com agentes externos como o Claude Code. Aceita endpoints compatíveis com OpenAI.
- **Configurar:** trecho em [`integracoes/harnesses/zed-settings.json`](../integracoes/harnesses/zed-settings.json). A chave vai na variável `OMNIROUTE_API_KEY`.

### App Claude Desktop, Cursor e outros clientes MCP — conector
- Não troca o modelo do app. Dá ao app **ferramentas** para chamar as sessões do OmniRoute (e gerenciar o gateway).
- **Configurar:**
  - `omniroute --mcp`, ou o inicializador [`integracoes/mcp/omniroute-mcp.mjs`](../integracoes/mcp/omniroute-mcp.mjs) (contorna um problema com acentos no caminho).
  - Exemplo de configuração em [`integracoes/mcp/claude_desktop_config.exemplo.json`](../integracoes/mcp/claude_desktop_config.exemplo.json).
  - No Claude Code: `claude mcp add-server omniroute --type http --url http://localhost:20128/api/mcp/stream`.

---

## 3. Pagos

Bons quando você quer os modelos de ponta de uma empresa **e** o OmniRoute para o resto.

| Harness | Preço (dez/2026) | Como liga no OmniRoute | Observações |
|---|---|---|---|
| **Claude Code** com plano Pro/Max | ver página de preços da Anthropic | Assinatura para os modelos Claude; `claude-omni` para as sessões do OmniRoute | O mais maduro para agentes longos. |
| **Codex** com ChatGPT Plus/Pro | Plus US$ 20/mês; Pro a partir de US$ 100/mês | Perfil `omniroute` no `~/.codex/config.toml` | Sem assinatura separada: o Codex vem no plano do ChatGPT. |
| **Cursor** | Pro US$ 20 · Pro Plus US$ 60 · Ultra US$ 200 por mês | Settings → Models → OpenAI API Key + **Override OpenAI Base URL** | O override vale para todos os modelos da família OpenAI ao mesmo tempo. A Requesty informa limites de BYOK em alguns planos. O raciocínio em streaming não aparece via BYOK. |
| **Zed Pro** | US$ 10/mês (com US$ 5 em créditos) | Igual ao Free | Pague só se quiser os modelos hospedados pela Zed e o Edit Predictions ilimitado. |
| **GitHub Copilot** | planos pagos | O chat usa o Custom Endpoint acima | Pague só se quiser as sugestões inline do Copilot. |
| **ClinePass / Kilo Pass** | a partir de US$ 9,99 / US$ 19 por mês | Não precisa: use o OmniRoute direto | Créditos hospedados opcionais. |

**Windsurf (agora Devin Desktop):** Pro a US$ 20/mês desde março/2026. Não encontramos documentação oficial de BYOK com endpoint próprio, então ele não é recomendado para o OmniRoute.

---

## 4. Evite em 2026

- **Continue:** comprado pelo Cursor em junho/2026. O repositório ficou somente leitura e o produto foi descontinuado.
- **Roo Code:** repositório arquivado em 15/05/2026. Migre para o Kilo Code ou o Cline.

---

## Qual escolher?

- **Quero de graça, no terminal:** OpenCode (ou Codex CLI, se gosta do estilo da OpenAI).
- **Quero de graça, no VS Code:** Cline ou Kilo Code, ou o chat nativo do VS Code se não quer extensão.
- **Quero o agente mais forte e posso pagar:** Claude Code com plano Pro/Max, e `claude-omni` para mandar o trabalho pesado e repetitivo às cotas gratuitas.
- **Trabalho com git o dia todo:** Aider.
- **Quero que ele resolva issues sozinho:** OpenHands.

## Fontes

- OmniRoute: README do pacote (seção "Compatible CLIs & Coding Agents" e comandos `omniroute run` / `omniroute configure`).
- [OpenCode — Providers](https://opencode.ai/docs/providers) · [Cline — OpenAI Compatible](https://docs.cline.bot/provider-config/openai-compatible) · [Aider — OpenAI compatible APIs](https://aider.chat/docs/llms/openai-compat.html)
- [Codex — Advanced configuration](https://developers.openai.com/codex/config-advanced) · [Codex — Pricing](https://developers.openai.com/codex/pricing)
- [Claude Code — LLM gateway](https://code.claude.com/docs/en/llm-gateway)
- [VS Code 1.122 — BYOK sem login no GitHub](https://code.visualstudio.com/updates/v1_122) · [Zed — Pricing](https://zed.dev/pricing) · [Zed — API access](https://zed.dev/docs/ai/use-api-access)
- [Goose — Providers](https://block.github.io/goose/docs/getting-started/providers)
- Cursor BYOK: [fórum do Cursor](https://forum.cursor.com/t/how-to-use-a-custom-openai-compatible-api-in-cursor-setup-limits-and-tips/171497) e [Requesty](https://www.requesty.ai/blog/byok-custom-endpoint-cursor-cline-github-copilot)
- Continue: [The New Stack](https://thenewstack.io/cursor-acquires-continue-coding/) · Roo Code / Kilo Code: [análise da Dynalord](https://dynalord.com/blog/kilo-code-review)
