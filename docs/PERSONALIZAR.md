# Personalizar

Tudo abaixo também pode ser feito pelo painel (`python painel/painel.py`): abas **Sessões** e **Prompts do agendador**.

## 1. Perfil (vale para todos os prompts)

`config.json`:

```json
"perfil": {
  "objetivo": "passar no processo seletivo de estágio em dados",
  "area": "Análise de Dados",
  "nivel": "estágio",
  "idioma": "português do Brasil"
}
```

Nos prompts viram `{{OBJETIVO}}`, `{{AREA}}`, `{{NIVEL}}` e `{{IDIOMA}}`. Troque o idioma para `English` e as respostas vêm em inglês.

## 2. Rotinas e horários

```json
"jobs": {
  "conteudo": { "ativo": false, "horario": "08:43" },
  "carreira": { "ativo": true,  "horario": "07:43" }
}
```

Depois rode `python scripts/agendar.py --instalar` (Windows: Agendador de Tarefas; Linux/macOS: crontab). `--mostrar` lista o que será agendado e `--remover` apaga tudo.

Rodar uma rotina na hora: `python agendador/omni_diario.py carreira --force`, ou o botão "Rodar agora" no painel.

Rotinas disponíveis:

| Rotina | Entrada | Saída |
|---|---|---|
| `pesquisa` | arquivos novos em `workspace/pesquisa/entrada/` | `pesquisa/saida/<data>-leitura.md` |
| `carreira` | tema do dia (`carreira.temas_por_dia`), sua resposta de ontem em `carreira/respostas/<data>.md`, `objetivos-semana.md` | aula + exercício + plano do dia + rascunho de post do seu último PR (precisa do `gh` logado) |
| `dev` | tema do dia, `dev.repos_revisao`, imagens em `desenvolvimento/visual/` | puzzle verificado, puzzle difícil (dias do conselho), revisão de repositório, crítica de UI |
| `conteudo` | `conteudo.temas`, `conteudo.estilo` | `conteudo/fila/<data>/` com ideias, posts, decisão e roteiro JSON (vídeo nos `dias_video`) |
| `lote` | `workspace/lote/fila/*.txt` (cada arquivo é um prompt) | `lote/saida/` + teste de saúde das sessões |
| `personalizados` | `jobs_personalizados` | `relatorios/<data>/<nome>.md` |
| `consolidar` | relatórios do dia | `00-RESUMO-DO-DIA.md`, `HOJE.md`, `INDEX.md` e revisão semanal no domingo |

## 3. Rotina nova sem código

1. Crie `agendador/prompts/meu-prompt.md`. Você pode usar qualquer `{{VARIAVEL}}`.
2. Adicione em `config.json`:

```json
"jobs_personalizados": [
  {
    "nome": "noticias-ia",
    "ativo": true,
    "sessao": "research/contexto-longo",
    "prompt": "meu-prompt",
    "dias": ["seg", "qui"],
    "variaveis": { "TEMA": "agentes de IA", "FORMATO": "5 tópicos" }
  }
]
```

A rotina `personalizados` roda todas as ativas do dia, e o resumo diário passa a incluí-las.

## 4. Sessões (modelos, estratégia, prompts de cada passo)

**Pelo painel:** aba Sessões → clique na sessão. Lá dá para:
- trocar provedor e modelo, reordenar (↑ ↓), adicionar e remover;
- mudar a estratégia;
- editar o prompt de cada passo (pipeline), o juiz (fusion) e a instrução de sistema;
- testar na hora.

Cada gravação faz backup. Para desfazer, use a aba Histórico.

**Pelo arquivo:** edite `sessoes/combos.json` e rode:

```bash
python sessoes/importar.py --atualizar          # sobrescreve (faz backup em sessoes/backups/)
python sessoes/importar.py --filtrar            # tira os provedores que você não conectou
python sessoes/exportar.py                      # traz de volta para o arquivo o que você mudou no painel
```

Estratégias mais úteis:

| Estratégia | Como funciona | Use para |
|---|---|---|
| `priority` | tenta o 1º modelo; se falhar ou esgotar a cota, passa ao próximo | quase tudo, e é a única que funciona em agentes (Claude Code, OpenCode...) |
| `least-used` | espalha as chamadas entre modelos | lotes grandes em cotas gratuitas |
| `context-optimized` | prefere janelas de contexto grandes | documentos longos |
| `fusion` | vários modelos respondem em paralelo e um juiz escreve a resposta final | qualidade máxima (lento) |
| `pipeline` | passos em sequência, cada um com seu prompt; cada passo só vê a saída do anterior | analisar → resolver → verificar |

Dicas que aprendemos na prática:
- Em **fusion**, deixe o juiz vazio: o OmniRoute usa o primeiro membro que responder, o que é mais robusto que um juiz fixo.
- Em **pipeline**, use `config.maxRetries` e `retryDelayMs` (valem nos passos intermediários) e ponha no **último passo** um modelo estável, porque o passo final não tem nova tentativa.
- Misture **provedores diferentes** em cada sessão. Modelos gratuitos são aposentados sem aviso.

## 5. Estilo de conteúdo

`config.json` → `conteudo.estilo` e `conteudo.temas`. O estilo também está nos `system_message` e prompts das sessões `conteudo/*`: ajuste lá para mudar o tom (técnico, humor, educativo...).

## 6. Claude Code nas rotinas

`"usar_claude_code": "auto"` usa o `claude -p` quando ele está instalado: a etapa vira um agente somente leitura, que abre os arquivos da pasta. `"nunca"` usa só a API, com o conteúdo dos arquivos de texto anexado ao prompt. `"sempre"` falha se não houver Claude Code.

## 7. Iniciar com o sistema

- **Windows:** botão no painel (aba Início). Ele cria um atalho na pasta Inicializar que liga o OmniRoute e o painel.
- **macOS:** [OmniRouteTray](https://github.com/zoispag/omniroute-tray) mantém o OmniRoute ligado. Para o painel, use um LaunchAgent com `python3 painel/painel.py --sem-navegador`.
- **Linux:** um serviço de usuário do systemd:

```ini
# ~/.config/systemd/user/omniroute-painel.service
[Unit]
Description=Painel OmniRoute
[Service]
WorkingDirectory=%h/orquestrador
ExecStartPre=-/usr/bin/env omniroute serve --daemon --no-open
ExecStart=/usr/bin/env python3 painel/painel.py --sem-navegador
Restart=on-failure
[Install]
WantedBy=default.target
```

Depois: `systemctl --user enable --now omniroute-painel`.

## 8. Gerador de vídeo (opcional)

```bash
pip install -r gerador-video/requirements.txt     # + ffmpeg no PATH
cp gerador-video/config.exemplo.toml gerador-video/config.toml
python gerador-video/gerar_video.py video --offline                       # teste sem IA
python gerador-video/gerar_video.py video --roteiro workspace/conteudo/fila/<data>/4-roteiro.json
```

Use só clipes, fotos e músicas seus ou com licença de uso. O comando `referencias` usa a API oficial do Threads (`THREADS_TOKEN` no `.env`) e serve como inspiração com crédito, nunca para repostar conteúdo de terceiros.

## 9. LeetCode

Aba LeetCode no painel. Para enviar soluções, conecte a sua sessão (cookies `LEETCODE_SESSION` e `csrftoken`, que ficam só no seu PC). Para publicar no GitHub, crie um repositório vazio e cole o endereço. A pasta padrão é `workspace/leetcode`; mude em `pastas.leetcode` se quiser o repositório em outro lugar.
