"""Painel do OmniRoute — tudo num lugar só, em http://localhost:20130 (só na sua máquina).

Mostra os resultados das rotinas diárias, o estado do OmniRoute e dos agendamentos, e permite editar
as sessões (modelos, ordem, estratégia, prompts, instruções), os prompts e o config.json,
rodar rotinas e testes, e praticar LeetCode.

Iniciar:  python painel/painel.py   (ou scripts/painel.cmd / scripts/painel.sh)
Só usa a biblioteca padrão do Python.
"""
from __future__ import annotations

import csv
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
sys.path.insert(0, str(AQUI))
import comum  # noqa: E402
from leetcode import LeetCode  # noqa: E402

PORTA = comum.PORTA_PAINEL
BASE = comum.BASE
RAIZ = comum.RAIZ
WS = comum.WS
P = comum.PASTAS
REL, EST = comum.REL, comum.EST
AGENDADOR = comum.AGENDADOR
CONFIG = RAIZ / "config.json"
OBJETIVOS = RAIZ / "objetivos-semana.md"
BACKUPS = AQUI / "backups"
HIST = AQUI / "historico-alteracoes.jsonl"
DECISOES = EST / "conteudo-decisoes.json"
STARTUP = (Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
           / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup") if comum.WINDOWS else None
MARCA_CRON = "# omniroute-orquestrador:"

# Pastas (dentro do workspace) que o painel pode LER, e caminhos que pode GRAVAR.
LEITURA = ["relatorios", "conteudo", "carreira", "desenvolvimento", "pesquisa", "lote"]
ESCRITA = [AGENDADOR / "prompts", CONFIG, OBJETIVOS, P["carreira"] / "respostas", P["pesquisa"] / "entrada",
           P["lote"] / "fila"]
JOBS = ["pesquisa", "carreira", "dev", "conteudo", "lote", "personalizados", "consolidar", "tudo"]

_cache: dict = {}
_lock = threading.Lock()


def agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def dentro(base: Path, alvo: Path) -> bool:
    try:
        alvo.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


def caminho_leitura(rel: str) -> Path | None:
    p = (WS / rel).resolve()
    return p if any(dentro(WS / r, p) for r in LEITURA) and p.exists() else None


def caminho_escrita(rel: str) -> Path:
    if rel == "config.json":
        return CONFIG
    if rel == "objetivos-semana.md":
        return OBJETIVOS
    if rel.startswith("agendador/"):
        return AGENDADOR / rel[len("agendador/"):]
    return WS / rel


def pode_gravar(p: Path) -> bool:
    return any(p.resolve() == e.resolve() or dentro(e, p) for e in ESCRITA)


def backup_arquivo(p: Path) -> None:
    if p.exists():
        destino = BACKUPS / "arquivos" / f"{datetime.now():%Y%m%d-%H%M%S}_{p.name}"
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, destino)


def registrar_alteracao(tipo: str, alvo: str, detalhe: dict) -> None:
    HIST.parent.mkdir(parents=True, exist_ok=True)
    with HIST.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"quando": agora(), "tipo": tipo, "alvo": alvo, **detalhe}, ensure_ascii=False) + "\n")


def ler_json(p: Path, padrao):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return padrao


def _cauda(p: Path, n: int = 1500) -> str:
    try:
        return p.read_bytes()[-n:].decode("utf-8", "replace")
    except OSError:
        return ""


# ---------------------------------------------------------------- agendamentos
def _ultimo_job(job: str) -> tuple[str, str]:
    """(quando, status) da última execução registrada de uma rotina."""
    nome = {"dev": "desenvolvimento"}.get(job, job)
    arqs = sorted(EST.glob(f"job-*-{nome}.json"))
    if not arqs:
        return "", ""
    v = set(ler_json(arqs[-1], {}).values())
    return arqs[-1].name[4:14], ("ok" if v == {"ok"} else "parcial" if v else "vazio")


def agendamentos() -> list[dict]:
    """Windows: tarefas 'OmniRoute-*' do Agendador. Linux/macOS: linhas do crontab marcadas pelo scripts/agendar.py."""
    c = _cache.get("tarefas")
    if c and time.time() - c[0] < 60:
        return c[1]
    lista: list[dict] = []
    if comum.WINDOWS:
        ps = ("Get-ScheduledTask -TaskName 'OmniRoute-*' -ErrorAction SilentlyContinue | ForEach-Object { "
              "$i = $_ | Get-ScheduledTaskInfo; [pscustomobject]@{nome=$_.TaskName; estado=$_.State.ToString(); "
              "ultima=$i.LastRunTime.ToString('s'); resultado=$i.LastTaskResult; proxima=$i.NextRunTime.ToString('s')} } "
              "| ConvertTo-Json")
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                               timeout=40, creationflags=comum.NO_WINDOW, encoding="utf-8", errors="replace")
            lista = json.loads(r.stdout or "[]")
            lista = [lista] if isinstance(lista, dict) else lista
        except Exception:  # noqa: BLE001
            lista = []
    elif shutil.which("crontab"):
        try:
            r = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=10)
            for linha in r.stdout.splitlines():
                if MARCA_CRON in linha:
                    job = linha.split(MARCA_CRON, 1)[1].strip()
                    mi, ho = linha.split()[:2]
                    quando, status = _ultimo_job(job)
                    lista.append({"nome": f"OmniRoute-{job}", "estado": "cron", "ultima": quando,
                                  "resultado": {"ok": 0, "parcial": 1, "vazio": 1}.get(status, 267011),
                                  "proxima": f"todo dia {int(ho):02d}:{int(mi):02d}"})
        except Exception:  # noqa: BLE001
            lista = []
    _cache["tarefas"] = (time.time(), lista)
    return lista


def dias_relatorio() -> list[dict]:
    if not REL.exists():
        return []
    dias = []
    for d in sorted(REL.iterdir(), reverse=True):
        if d.is_dir() and re.match(r"\d{4}-\d{2}-\d{2}$", d.name):
            arquivos = sorted(f.name for f in d.iterdir() if f.is_file())
            log = (d / "log.txt").read_text(encoding="utf-8", errors="replace") if (d / "log.txt").exists() else ""
            falhou = "não respondeu" in log or "falhou" in log or "erro inesperado" in log
            dias.append({"dia": d.name, "arquivos": arquivos, "tem_resumo": "00-RESUMO-DO-DIA.md" in arquivos,
                         "status": "ok" if "00-RESUMO-DO-DIA.md" in arquivos and not falhou
                         else ("parcial" if len(arquivos) > 1 else "falhou")})
    return dias


def estado() -> dict:
    no_ar = comum.omniroute_no_ar()
    log_hoje = REL / datetime.now().strftime("%Y-%m-%d") / "log.txt"
    teste = ler_json(REL / "testes" / "ultimo.json", None)
    dias = dias_relatorio()
    alertas = []
    if not comum.chave_api():
        alertas.append("Falta a chave do OmniRoute: copie .env.example para .env e preencha OMNIROUTE_API_KEY.")
    if not no_ar:
        alertas.append("O OmniRoute está desligado: as rotinas de hoje vão falhar. Clique em “Ligar OmniRoute”.")
    seguidos = 0
    for d in dias:
        if d["status"] != "falhou":
            break
        seguidos += 1
    if seguidos >= 2:
        alertas.append(f"Os últimos {seguidos} dias não geraram relatório. Veja o log do dia em Relatórios.")
    tarefas = agendamentos()
    if not tarefas:
        alertas.append("Nenhum agendamento instalado. Rode: python scripts/agendar.py --instalar")
    return {
        "agora": agora(), "omniroute": no_ar, "base": BASE, "log_inicio": _cauda(EST / "omniroute-inicio.log"),
        "tarefas": tarefas, "windows": comum.WINDOWS,
        "log_hoje": log_hoje.read_text(encoding="utf-8", errors="replace")[-4000:] if log_hoje.exists() else "",
        "dias": dias[:60], "teste": teste and {"inicio": teste.get("inicio"), "resumo": teste.get("resumo")},
        "teste_rodando": bool(_cache.get("teste_proc") and _cache["teste_proc"].poll() is None),
        "jobs_rodando": [j for j, p in _cache.get("jobs", {}).items() if p.poll() is None],
        "inicio_automatico": (STARTUP / "OmniRoute-e-Painel.cmd").exists() if STARTUP else None,
        "alertas": alertas,
    }


def saude() -> dict:
    linhas = []
    f = EST / "historico-saude.csv"
    if f.exists():
        with f.open(encoding="utf-8") as fh:
            linhas = list(csv.DictReader(fh))
    uso = {u.stem[4:]: ler_json(u, {}) for u in sorted(EST.glob("uso-*.json"))[-30:]}
    return {"saude": linhas, "uso": uso, "teste": ler_json(REL / "testes" / "ultimo.json", None)}


def conteudo() -> list[dict]:
    fila = P["conteudo"] / "fila"
    dec = ler_json(DECISOES, {})
    itens = []
    if fila.exists():
        for d in sorted(fila.iterdir(), reverse=True):
            if d.is_dir() and re.match(r"\d{4}-\d{2}-\d{2}$", d.name):
                arquivos = {a.name: a.read_text(encoding="utf-8", errors="replace")
                            for a in sorted(d.iterdir()) if a.is_file() and a.suffix in (".md", ".json", ".txt")}
                itens.append({"dia": d.name, "pasta": str(d), "arquivos": arquivos, "decisao": dec.get(d.name, {})})
    return itens


def carreira() -> dict:
    aulas, resp = P["carreira"] / "aulas", P["carreira"] / "respostas"
    lista = []
    if aulas.exists():
        for a in sorted(aulas.glob("*.md"), reverse=True):
            r = resp / a.name
            lista.append({"dia": a.stem, "aula": a.read_text(encoding="utf-8", errors="replace"),
                          "resposta": r.read_text(encoding="utf-8", errors="replace") if r.exists() else ""})
    return {"aulas": lista}


def prompts_agendador() -> dict:
    pasta = AGENDADOR / "prompts"
    itens = {p.name: p.read_text(encoding="utf-8", errors="replace") for p in sorted(pasta.glob("*.md"))} if pasta.exists() else {}
    cfg = CONFIG if CONFIG.exists() else RAIZ / "config.exemplo.json"
    obj = OBJETIVOS if OBJETIVOS.exists() else RAIZ / "objetivos-semana.exemplo.md"
    return {"prompts": itens, "config": cfg.read_text(encoding="utf-8"),
            "objetivos": obj.read_text(encoding="utf-8") if obj.exists() else ""}


def listar_backups() -> list[dict]:
    if not BACKUPS.exists():
        return []
    return [{"nome": b.name, "quando": datetime.fromtimestamp(b.stat().st_mtime).isoformat(timespec="seconds"),
             "tamanho": b.stat().st_size} for b in sorted(BACKUPS.glob("combos-*.json"), reverse=True)][:50]


def backup_combos() -> Path | None:
    st, txt = comum.gestao("GET", "/api/combos")
    if st != 200:
        return None
    BACKUPS.mkdir(parents=True, exist_ok=True)
    destino = BACKUPS / f"combos-{datetime.now():%Y%m%d-%H%M%S}.json"
    destino.write_text(txt, encoding="utf-8")
    return destino


# ---------------------------------------------------------------- ações
def rodar_job(job: str) -> dict:
    if job not in JOBS:
        return {"erro": "rotina desconhecida"}
    jobs = _cache.setdefault("jobs", {})
    if jobs.get(job) and jobs[job].poll() is None:
        return {"erro": "essa rotina já está rodando"}
    jobs[job] = comum.popen_oculto([comum.PYTHONW, str(AGENDADOR / "omni_diario.py"), job, "--force"], cwd=str(RAIZ))
    return {"ok": True, "pid": jobs[job].pid}


def rodar_teste(rapido: bool) -> dict:
    p = _cache.get("teste_proc")
    if p and p.poll() is None:
        return {"erro": "já existe um teste rodando"}
    _cache["teste_proc"] = comum.popen_oculto([comum.PYTHONW, str(AQUI / "testar_tudo.py")] + (["--rapido"] if rapido else []),
                                              cwd=str(RAIZ))
    return {"ok": True}


def testar_combo(combo: str, prompt: str) -> dict:
    t0 = time.time()
    st, txt = comum.http("POST", BASE + "/v1/chat/completions",
                         {"model": combo, "stream": False, "messages": [{"role": "user", "content": prompt}]},
                         {"Authorization": "Bearer " + comum.chave_api()}, timeout=600)
    seg = round(time.time() - t0, 1)
    if st != 200:
        return {"ok": False, "seg": seg, "erro": f"HTTP {st}: {txt[:1500]}"}
    j = json.loads(txt)
    return {"ok": True, "seg": seg, "modelo": j.get("model"),
            "resposta": j["choices"][0]["message"].get("content") or "", "uso": j.get("usage")}


def _chat_lc(combo: str, prompt: str):
    if not comum.omniroute_no_ar():
        return False, "o OmniRoute está desligado (ligue na aba Início)", ""
    r = testar_combo(combo, prompt)
    return r["ok"], r.get("resposta") or r.get("erro", ""), r.get("modelo", "")


LEET = LeetCode(P["leetcode"], OBJETIVOS, _chat_lc, comum.CFG["perfil"])


def inicio_automatico(ligar: bool) -> dict:
    """Windows: atalho na pasta Inicializar que liga o OmniRoute e o painel ao entrar no Windows."""
    if not STARTUP:
        return {"erro": "No Linux/macOS use o autostart do sistema (veja docs/PERSONALIZAR.md)."}
    alvo = STARTUP / "OmniRoute-e-Painel.cmd"
    if ligar:
        STARTUP.mkdir(parents=True, exist_ok=True)
        alvo.write_text(
            "@echo off\r\nchcp 65001 >nul\r\nrem Criado pelo Painel OmniRoute.\r\n"
            f'call "{comum.omniroute_exe()}" serve --daemon --no-open >> "{EST / "omniroute-inicio.log"}" 2>&1\r\n'
            f'start "" "{comum.PYTHONW}" "{AQUI / "painel.py"}" --sem-navegador\r\n', encoding="utf-8")
    elif alvo.exists():
        alvo.unlink()
    return {"ok": True, "ligado": alvo.exists()}


# ---------------------------------------------------------------- servidor
class Handler(BaseHTTPRequestHandler):
    server_version = "PainelOmniRoute/1.0"

    def log_message(self, *a):  # silencioso
        pass

    def _json(self, obj, status=200):
        dados = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(dados)

    def _corpo(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def _origem_ok(self) -> bool:
        # Bloqueia páginas de outros sites tentando chamar o painel (CSRF).
        return self.headers.get("Origin") in (None, f"http://localhost:{PORTA}", f"http://127.0.0.1:{PORTA}")

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                return self._arquivo(AQUI / "index.html")
            if u.path.startswith("/static/"):
                return self._arquivo(AQUI / Path(unquote(u.path[8:])).name)
            lc = LEET.rota("GET", u.path, q, {})
            if lc:
                return self._json(*lc)
            if u.path == "/api/estado":
                return self._json(estado())
            if u.path == "/api/combos":
                st, txt = comum.gestao("GET", "/api/combos")
                return self._json(json.loads(txt) if st == 200 else {"erro": txt[:500]}, st or 502)
            if u.path == "/api/modelos":
                st, txt = comum.http("GET", BASE + "/v1/models", headers={"Authorization": "Bearer " + comum.chave_api()})
                ids = sorted({m["id"] for m in json.loads(txt).get("data", [])}) if st == 200 else []
                return self._json({"modelos": ids})
            if u.path == "/api/relatorios":
                return self._json({"dias": dias_relatorio()})
            if u.path == "/api/arquivo":
                p = caminho_leitura(q.get("caminho", ""))
                if not p or not p.is_file():
                    return self._json({"erro": "arquivo não encontrado ou fora das pastas permitidas"}, 404)
                return self._json({"caminho": q["caminho"], "texto": p.read_text(encoding="utf-8", errors="replace")})
            if u.path == "/api/saude":
                return self._json(saude())
            if u.path == "/api/conteudo":
                return self._json({"dias": conteudo()})
            if u.path == "/api/carreira":
                return self._json(carreira())
            if u.path == "/api/prompts":
                return self._json(prompts_agendador())
            if u.path == "/api/backups":
                hist = HIST.read_text(encoding="utf-8").splitlines()[-100:] if HIST.exists() else []
                return self._json({"backups": listar_backups(), "historico": [json.loads(l) for l in hist][::-1]})
            if u.path == "/api/teste":
                return self._json({"teste": ler_json(REL / "testes" / "ultimo.json", None),
                                   "rodando": bool(_cache.get("teste_proc") and _cache["teste_proc"].poll() is None)})
            return self._json({"erro": "rota desconhecida"}, 404)
        except Exception as e:  # noqa: BLE001
            return self._json({"erro": f"{e.__class__.__name__}: {e}"}, 500)

    def do_POST(self):  # noqa: N802
        if not self._origem_ok():
            return self._json({"erro": "origem não permitida"}, 403)
        u = urlparse(self.path)
        try:
            b = self._corpo()
            lc = LEET.rota("POST", u.path, {}, b)
            if lc:
                return self._json(*lc)
            if u.path == "/api/painel/reiniciar":
                comum.popen_oculto([comum.PYTHONW, str(AQUI / "painel.py"), "--sem-navegador", "--esperar-porta"],
                                   cwd=str(RAIZ))
                self._json({"ok": True})
                threading.Timer(0.5, lambda: os._exit(0)).start()
                return
            if u.path == "/api/omniroute/iniciar":
                if comum.omniroute_no_ar():
                    return self._json({"ok": True, "ja_estava": True})
                comum.iniciar_omniroute()
                return self._json({"ok": True})
            if u.path == "/api/rodar":
                return self._json(rodar_job(b.get("job", "")))
            if u.path == "/api/teste":
                return self._json(rodar_teste(bool(b.get("rapido"))))
            if u.path == "/api/testar-combo":
                return self._json(testar_combo(b["combo"], b.get("prompt") or "Responda só: OK"))
            if u.path == "/api/inicio-automatico":
                return self._json(inicio_automatico(bool(b.get("ligar"))))
            if u.path == "/api/conteudo/decisao":
                dec = ler_json(DECISOES, {})
                dec[b["dia"]] = {"decisao": b.get("decisao", ""), "nota": b.get("nota", ""), "quando": agora()}
                DECISOES.parent.mkdir(parents=True, exist_ok=True)
                DECISOES.write_text(json.dumps(dec, ensure_ascii=False, indent=2), encoding="utf-8")
                return self._json({"ok": True})
            if u.path == "/api/combos/restaurar":
                return self._restaurar(b)
            return self._json({"erro": "rota desconhecida"}, 404)
        except Exception as e:  # noqa: BLE001
            return self._json({"erro": f"{e.__class__.__name__}: {e}"}, 500)

    def do_PUT(self):  # noqa: N802
        if not self._origem_ok():
            return self._json({"erro": "origem não permitida"}, 403)
        u = urlparse(self.path)
        try:
            b = self._corpo()
            m = re.match(r"^/api/combos/([\w-]+)$", u.path)
            if m:
                with _lock:
                    bk = backup_combos()
                    if not bk:
                        return self._json({"erro": "não consegui fazer o backup antes de salvar; nada foi alterado"}, 502)
                    st, txt = comum.gestao("PUT", f"/api/combos/{m.group(1)}",
                                           {k: v for k, v in b.items() if not k.startswith("_")})
                    if st == 200:
                        registrar_alteracao("sessão", b.get("_nome") or m.group(1),
                                            {"backup": bk.name, "campos": sorted(k for k in b if not k.startswith("_"))})
                    return self._json(json.loads(txt) if txt.startswith("{") else {"erro": txt[:800]}, st or 502)
            if u.path == "/api/arquivo":
                p = caminho_escrita(b.get("caminho", ""))
                if not pode_gravar(p):
                    return self._json({"erro": "essa pasta não pode ser alterada pelo painel"}, 403)
                if p.suffix == ".json":
                    json.loads(b["texto"])  # recusa JSON inválido antes de gravar
                with _lock:
                    backup_arquivo(p)
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text(b["texto"], encoding="utf-8")
                    registrar_alteracao("arquivo", str(p.relative_to(RAIZ) if dentro(RAIZ, p) else p.name),
                                        {"tamanho": len(b["texto"])})
                return self._json({"ok": True})
            return self._json({"erro": "rota desconhecida"}, 404)
        except json.JSONDecodeError as e:
            return self._json({"erro": f"JSON inválido: {e}"}, 400)
        except Exception as e:  # noqa: BLE001
            return self._json({"erro": f"{e.__class__.__name__}: {e}"}, 500)

    def _restaurar(self, b):
        arq = BACKUPS / Path(b["backup"]).name
        antigos = {c["id"]: c for c in ler_json(arq, {}).get("combos", [])}
        alvo = antigos.get(b["id"])
        if not alvo:
            return self._json({"erro": "essa sessão não está no backup"}, 404)
        campos = {k: alvo[k] for k in ("description", "displayName", "models", "strategy", "config", "system_message")
                  if k in alvo}
        with _lock:
            bk = backup_combos()
            st, txt = comum.gestao("PUT", f"/api/combos/{b['id']}", campos)
            if st == 200:
                registrar_alteracao("restauração", alvo["name"], {"de": arq.name, "backup": bk.name if bk else ""})
        return self._json(json.loads(txt) if txt.startswith("{") else {"erro": txt[:800]}, st or 502)

    def _arquivo(self, p: Path):
        if not p.exists():
            return self._json({"erro": "não encontrado"}, 404)
        dados = p.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", (mimetypes.guess_type(p.name)[0] or "text/plain") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(dados)


def main() -> None:
    comum.criar_pastas()
    srv = None
    tentativas = 40 if "--esperar-porta" in sys.argv else 1  # reinício: espera a instância antiga liberar a porta
    for _ in range(tentativas):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", PORTA), Handler)
            break
        except OSError:
            time.sleep(0.5)
    if srv is None:  # já está rodando: só abre o navegador
        if "--sem-navegador" not in sys.argv:
            webbrowser.open(f"http://localhost:{PORTA}")
        return
    print(f"Painel em http://localhost:{PORTA}  (Ctrl+C para parar)", flush=True)
    if "--sem-navegador" not in sys.argv:
        threading.Timer(1.0, lambda: webbrowser.open(f"http://localhost:{PORTA}")).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
