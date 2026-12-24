# Problemas conhecidos e soluções

Coisas que encontramos usando este sistema com o OmniRoute 3.8.x.

### As rotinas falham todo dia com "OmniRoute não respondeu"
O OmniRoute estava desligado. Com `omniroute.ligar_automaticamente: true` (padrão), as rotinas ligam o OmniRoute (`omniroute serve --daemon`) e esperam até 5 minutos. A saída fica em `workspace/relatorios/estado/omniroute-inicio.log` e aparece na aba Início do painel. Para não depender disso, ligue o OmniRoute com o sistema (veja PERSONALIZAR.md, seção 7).

### Uma sessão inteira falha porque um modelo saiu do ar
Modelos gratuitos são aposentados sem aviso (ex.: em dez/2026 a NVIDIA tirou o `nemotron-3-ultra-550b`, que respondia 404/410). Sessões *priority* passam para o próximo modelo, mas *fusion* (com juiz fixo) e *pipeline* (passos fixos) quebram por inteiro. Solução: troque o modelo no painel e diversifique os provedores. O teste diário de saúde mostra quando isso acontece.

### Pipeline falha no último passo com 429/503
O OmniRoute repete (`maxRetries`) só os passos intermediários. Ponha no último passo um modelo de provedor estável.

### Fusion: "config.judgeModel invalid"
Não envie `judgeModel: null`. Para usar o primeiro membro que responder como juiz, **remova** a chave.

### Geração de imagem: a sessão `midia/imagem` não funciona em `/v1/images/generations`
A rota de imagens não aceita sessões, só `provedor/modelo`. Os scripts tentam os modelos de `modelos_imagem` (config.json) em ordem.

### Conector MCP: "Server disconnected" no app Claude
Em pastas de usuário com acento (ex.: `C:\Users\João`), o `omniroute --mcp` da 3.8.x sai sem ligar o servidor. Use `integracoes/mcp/omniroute-mcp.mjs`.

### Ferramenta MCP com parâmetro `combo` dá HTTP 400 ("x-combo unsupported")
Passe o nome da sessão em `model`, não em `combo`.

### Claude Code avisa "unrecognized_model" / janela de 1M tokens
Versões recentes não conhecem os nomes das sessões. Defina `CLAUDE_CODE_MAX_CONTEXT_TOKENS=128000` (os lançadores e as rotinas já fazem isso). Se o erro continuar, normalmente é a chamada ao modelo que falhou (cota ou provedor fora do ar): teste a sessão no painel.

### Agente (Claude Code, OpenCode...) trava ou não usa ferramentas
Sessões *fusion* e *pipeline* não fazem chamadas de ferramenta. Nos harnesses, use sessões *priority* (`code/principal`, `code/rapido`, `puzzle/agente`, `geral/generalista`).

### `importar.py` diz que a API de gestão recusou
O token local da CLI só vale na mesma máquina do OmniRoute e precisa achar o pacote npm. Defina `OMNIROUTE_PKG` (pasta do pacote) ou `OMNIROUTE_MANAGE_TOKEN` (token de gestão) no `.env`. Obs.: a rota `/api/combos/import` não existe na 3.8.x, por isso o script cria cada sessão com `POST /api/combos`.

### O painel mostra uma versão antiga depois de atualizar arquivos
Rode `scripts/reiniciar-painel.cmd` (ou `.sh`) e recarregue a página (Ctrl+F5).

### Muitos 429 depois do teste completo
O teste chama todas as sessões em sequência e consome a cota gratuita. Use `--rapido` no dia a dia e o teste completo só quando mudar algo.
