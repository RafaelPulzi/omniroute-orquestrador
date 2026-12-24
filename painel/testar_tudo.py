"""Teste completo: OmniRoute, sessões, formato de ferramentas, imagem, MCP, Claude Code, agendamentos e gerador.

Uso:  python painel/testar_tudo.py            (completo, ~5-15 min)
      python painel/testar_tudo.py --rapido   (sem as sessões pesadas)

Resultado em workspace/relatorios/testes/teste-AAAA-MM-DD_HHMMSS.json e ultimo.json (o painel lê dele).
Só usa a biblioteca padrão do Python.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import comum  # noqa: E402

BASE = comum.BASE
SAIDA = comum.REL / "testes"
NO_WINDOW = comum.NO_WINDOW
SESSOES = [c["name"] for c in json.loads((comum.RAIZ / "sessoes" / "combos.json").read_text(encoding="utf-8"))["combos"]]
CHAT = [s for s in SESSOES if s != "midia/imagem"]
PESADAS = {"puzzle/pipeline", "puzzle/conselho", "carreira/estudo-guiado", "carreira/post-tecnico",
           "conteudo/roteiro-video", "puzzle/agente"}
R: dict = {"inicio": datetime.now().isoformat(timespec="seconds"), "itens": []}


def item(grupo: str, nome: str, ok: bool | None, detalhe: str = "", seg: float | None = None, **extra):
    d = {"grupo": grupo, "nome": nome, "ok": ok, "detalhe": detalhe[:600]}
    if seg is not None:
        d["seg"] = round(seg, 1)
    d.update(extra)
    R["itens"].append(d)
    print(f"[{ {True: 'OK  ', False: 'FALHA', None: 'AVISO'}[ok] }] {grupo} | {nome} | {detalhe[:140]}", flush=True)


def t_config():
    item("configuração", "config.json", (comum.RAIZ / "config.json").exists(),
         "existe" if (comum.RAIZ / "config.json").exists() else "usando config.exemplo.json (copie para config.json para personalizar)")
    item("configuração", "OMNIROUTE_API_KEY no .env", bool(comum.chave_api()),
         "preenchida" if comum.chave_api() else "vazia: copie .env.example para .env e cole a chave do Dashboard → Endpoints")
    item("configuração", "workspace", True, str(comum.WS))


def t_servidor() -> bool:
    if comum.omniroute_no_ar():
        item("servidor", "OmniRoute no ar", True, f"respondendo em {BASE}")
        return True
    item("servidor", "OmniRoute no ar", None, "estava desligado: ligando agora")
    t0 = time.time()
    ok = comum.garantir_omniroute(240, log=lambda m: None)
    item("servidor", "Inicialização", ok, f"subiu em {time.time() - t0:.0f}s" if ok else "não subiu em 4 min (veja relatorios/estado/omniroute-inicio.log)",
         time.time() - t0)
    return ok


def t_gestao():
    tok = comum.cli_token()
    item("gestão", "token local da CLI", bool(tok) or None, "gerado" if tok else "não gerado (node/npm não acharam o pacote; defina OMNIROUTE_PKG)")
    st, txt = comum.gestao("GET", "/api/combos")
    if st != 200:
        item("gestão", "API de gestão", False, f"HTTP {st}: {txt[:200]}")
        return
    nomes = {c["name"] for c in json.loads(txt).get("combos", [])}
    item("gestão", "API de gestão", True, f"{len(nomes)} sessões cadastradas")
    faltam = [c for c in SESSOES if c not in nomes]
    item("gestão", f"{len(SESSOES)} sessões do template", not faltam,
         ("faltando: " + ", ".join(faltam) + " — rode python sessoes/importar.py") if faltam else "todas presentes")


def t_chat(rapido: bool):
    for sessao in CHAT:
        if rapido and sessao in PESADAS:
            continue
        pergunta = ("Quanto é 17*23? Responda só o número." if not sessao.startswith(("conteudo", "carreira"))
                    else "Responda em uma frase curta: o que é uma pequena gentileza?")
        t0 = time.time()
        ok, resp, modelo = comum.chat(sessao, pergunta, timeout=420)
        item("sessões (chat)", sessao, ok and bool(resp.strip()), resp.strip()[:160].replace("\n", " "), time.time() - t0, modelo=modelo)
        time.sleep(3)


def t_tools():
    """Formato Anthropic Messages com ferramentas (é o que o Claude Code usa)."""
    tools = [{"name": "Read", "description": "Read a file", "input_schema": {
        "type": "object", "properties": {"file_path": {"type": "string"}}, "required": ["file_path"]}}]
    for sessao in ["code/rapido", "code/principal", "puzzle/agente", "geral/generalista"]:
        t0 = time.time()
        st, txt = comum.http("POST", BASE + "/v1/messages",
                             {"model": sessao, "max_tokens": 300, "tools": tools, "messages": [
                                 {"role": "user", "content": "Use a ferramenta Read para ler /tmp/main.py. Só chame a ferramenta."}]},
                             {"x-api-key": comum.chave_api(), "Authorization": "Bearer " + comum.chave_api(),
                              "anthropic-version": "2023-06-01"}, timeout=300)
        if st == 200:
            j = json.loads(txt)
            usou = any(b.get("type") == "tool_use" for b in j.get("content", []))
            item("formato Claude Code (ferramentas)", sessao, usou, "chamou a ferramenta" if usou else "respondeu sem chamar",
                 time.time() - t0, modelo=j.get("model"))
        else:
            item("formato Claude Code (ferramentas)", sessao, False, f"HTTP {st}: {txt[:250]}", time.time() - t0)
        time.sleep(2)


def t_imagem():
    """A rota /v1/images/generations não aceita sessões: testa os modelos de imagem um a um."""
    for modelo in comum.CFG["modelos_imagem"]:
        t0 = time.time()
        st, txt = comum.http("POST", BASE + "/v1/images/generations",
                             {"model": modelo, "prompt": "a small potted plant on a sunny window sill, photo",
                              "n": 1, "size": "1024x1024", "response_format": "b64_json"},
                             {"Authorization": "Bearer " + comum.chave_api()}, timeout=240)
        ok = False
        if st == 200:
            try:
                d = json.loads(txt)["data"][0]
                ok = bool(d.get("b64_json") or d.get("url"))
            except Exception:  # noqa: BLE001
                pass
        item("mídia", modelo, ok, "imagem gerada" if ok else f"HTTP {st}: {txt[:200]}", time.time() - t0)


def t_mcp():
    script = comum.RAIZ / "integracoes" / "mcp" / "omniroute-mcp.mjs"
    if not shutil.which("node"):
        item("conector MCP", "node", None, "node não instalado")
        return
    env = {**os.environ, "OMNIROUTE_BASE_URL": BASE, "OMNIROUTE_API_KEY": comum.chave_api()}
    p = subprocess.Popen(["node", str(script)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, env=env, creationflags=NO_WINDOW)

    def enviar(msg):
        p.stdin.write((json.dumps(msg) + "\n").encode())
        p.stdin.flush()

    def esperar(id_, limite=120):
        t0 = time.time()
        while time.time() - t0 < limite:
            linha = p.stdout.readline()
            if not linha:
                return None
            try:
                m = json.loads(linha)
            except Exception:  # noqa: BLE001
                continue
            if m.get("id") == id_:
                return m
        return None

    try:
        t0 = time.time()
        enviar({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "teste", "version": "1"}}})
        m = esperar(1, 90)
        item("conector MCP", "servidor inicia", bool(m and "result" in m),
             "conectou" if m and "result" in m else "não respondeu ao initialize", time.time() - t0)
        if not m:
            return
        enviar({"jsonrpc": "2.0", "method": "notifications/initialized"})
        enviar({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        m = esperar(2, 60)
        n = len((m or {}).get("result", {}).get("tools", []))
        item("conector MCP", "ferramentas", n > 0, f"{n} ferramentas")
        t0 = time.time()
        enviar({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "omniroute_route_request",
            "arguments": {"model": "code/rapido", "messages": [{"role": "user", "content": "Responda só: OK"}]}}})
        m = esperar(3, 120)
        txt = json.dumps((m or {}).get("result", {}), ensure_ascii=False)
        item("conector MCP", "chamar a sessão code/rapido", "OK" in txt.upper() and '"isError": true' not in txt,
             txt[:200], time.time() - t0)
    finally:
        p.kill()


def t_claude_code():
    exe = shutil.which("claude")
    if not exe:
        item("Claude Code", "comando claude", None, "não instalado (opcional: as rotinas usam a API quando ele não existe)")
        return
    r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=60, creationflags=NO_WINDOW)
    item("Claude Code", "versão", True, (r.stdout or r.stderr).strip())
    env = {**os.environ, "ANTHROPIC_BASE_URL": BASE, "ANTHROPIC_AUTH_TOKEN": comum.chave_api(), "ANTHROPIC_API_KEY": "",
           "CLAUDE_CODE_MAX_CONTEXT_TOKENS": str(comum.CFG.get("claude_code_contexto_tokens", 128000))}
    for sessao in ["code/rapido", "geral/generalista"]:
        t0 = time.time()
        try:
            r = subprocess.run([exe, "-p", "--model", sessao, "--max-turns", "1", "Responda somente a palavra OK."],
                               cwd=str(comum.WS), capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=240, env=env, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            saida = (r.stdout or "").strip()
            ok = r.returncode == 0 and bool(saida)
            det = saida[:120] if ok else f"código {r.returncode}: {(r.stderr or saida)[-280:]}"
        except subprocess.TimeoutExpired:
            ok, det = False, "timeout 240s"
        item("Claude Code", f"claude -p com {sessao}", ok, det.replace("\n", " "), time.time() - t0)


def t_agendamentos():
    sys.path.insert(0, str(comum.RAIZ / "painel"))
    try:
        from painel import agendamentos  # noqa: PLC0415
        lista = agendamentos()
    except Exception as e:  # noqa: BLE001
        item("agendamentos", "leitura", None, str(e))
        return
    if not lista:
        item("agendamentos", "rotinas agendadas", None, "nenhuma: rode python scripts/agendar.py --instalar")
    for t in lista:
        item("agendamentos", t.get("nome", "?"), t.get("estado") != "Disabled",
             f"estado {t.get('estado')}, última {t.get('ultima')}, resultado {t.get('resultado')}, próxima {t.get('proxima')}")


def t_relatorios():
    rel = comum.REL
    dias = sorted(d.name for d in rel.iterdir() if d.is_dir() and d.name[:2] == "20") if rel.exists() else []
    com_resumo = [d for d in dias if (rel / d / "00-RESUMO-DO-DIA.md").exists()]
    item("relatórios", "último dia com resumo", bool(com_resumo) or None, com_resumo[-1] if com_resumo else "nenhum ainda")


def t_gerador():
    g = comum.GERADOR
    item("gerador de vídeo", "ffmpeg", bool(shutil.which("ffmpeg")) or None, shutil.which("ffmpeg") or "não instalado (opcional)")
    r = subprocess.run([sys.executable, "-c", "import requests, PIL, edge_tts; print('ok')"], capture_output=True,
                       text=True, timeout=60, creationflags=NO_WINDOW)
    item("gerador de vídeo", "dependências Python", "ok" in r.stdout or None,
         "ok" if "ok" in r.stdout else "faltam: pip install -r gerador-video/requirements.txt (opcional)")
    item("gerador de vídeo", "config.toml", (g / "config.toml").exists() or None,
         "existe" if (g / "config.toml").exists() else "copie gerador-video/config.exemplo.toml para config.toml (opcional)")


def main():
    rapido = "--rapido" in sys.argv
    SAIDA.mkdir(parents=True, exist_ok=True)
    t_config()
    ok = t_servidor()
    t_agendamentos()
    t_relatorios()
    t_gerador()
    if ok:
        t_gestao()
        if comum.chave_api():
            t_chat(rapido)
            t_tools()
            if not rapido:
                t_imagem()
            t_mcp()
            t_claude_code()
    R["fim"] = datetime.now().isoformat(timespec="seconds")
    R["resumo"] = {"ok": sum(1 for i in R["itens"] if i["ok"] is True),
                   "falhas": sum(1 for i in R["itens"] if i["ok"] is False),
                   "avisos": sum(1 for i in R["itens"] if i["ok"] is None)}
    nome = SAIDA / f"teste-{datetime.now():%Y-%m-%d_%H%M%S}.json"
    txt = json.dumps(R, ensure_ascii=False, indent=2)
    nome.write_text(txt, encoding="utf-8")
    (SAIDA / "ultimo.json").write_text(txt, encoding="utf-8")
    print(f"\nResumo: {R['resumo']}  ->  {nome}")


if __name__ == "__main__":
    main()
