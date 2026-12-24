# Provedores para começar (sem cartão de crédito)

As sessões deste template usam por padrão quatro provedores com cota gratuita: **Gemini** (Google AI Studio), **Groq**, **NVIDIA NIM** e **Pollinations** (imagem). Conecte-os no Dashboard do OmniRoute → Providers.

| Provedor | Onde pegar a chave | Bom para | Cuidados |
|---|---|---|---|
| Google Gemini | Google AI Studio | geral, contexto longo, visão | cota por modelo; muitas chamadas seguidas dão 429 por alguns minutos ou até o dia seguinte |
| Groq | console da Groq | respostas muito rápidas (`openai/gpt-oss-120b`, Qwen) | limite por minuto e por modelo |
| NVIDIA NIM | build.nvidia.com | código (Poolside Laguna), modelos abertos grandes | cerca de 40 req/min no plano gratuito, segundo o OmniRoute; modelos saem do catálogo sem aviso |
| Pollinations | não precisa de chave | imagens (`pollinations/flux`) | qualidade e disponibilidade variam |
| OpenRouter | openrouter.ai | modelos `:free` | `openrouter/auto` pode exigir créditos (HTTP 402) |

O próprio OmniRoute mantém um catálogo de cotas gratuitas (Dashboard → Free tiers). Alguns provedores pedem cartão mesmo no plano gratuito (o README do OmniRoute cita o Cerebras, por exemplo).

## Se você conectou outros provedores

```bash
python sessoes/importar.py --filtrar --atualizar
```

Isso tira das sessões os provedores que você não conectou. Nos pipelines, o passo é mantido e só o modelo é trocado. Depois, abra o painel e coloque os seus modelos favoritos em cada sessão (a lista de modelos do campo vem do seu OmniRoute).

## Boas práticas com cotas gratuitas

- **Diversifique:** em cada sessão, coloque modelos de pelo menos dois provedores.
- **Limite por dia:** `config.json` → `limites_dia` corta as chamadas antes de estourar a cota, e uma sessão que recebe 429 é pulada pelo resto do dia (`parar_sessao_apos_429`).
- **Espaçamento:** as rotinas rodam com 30 minutos de intervalo e uma pausa entre chamadas (`pausa_entre_chamadas_s`). O teste completo faz muitas chamadas seguidas, então rode-o com moderação.
- **Monitore:** a rotina `lote` testa a saúde das sessões todo dia (as pesadas, no dia definido em `saude.dia_pesada`), e o painel mostra a grade na aba Saúde e testes.
