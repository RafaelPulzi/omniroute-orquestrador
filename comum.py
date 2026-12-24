"""Configuração compartilhada pelo painel, pelo agendador, pelos testes e pelos scripts.

Tudo o que é pessoal fica FORA do Git:
  - config.json  (copiado de config.exemplo.json)  -> pastas, perfil, temas, limites, horários
  - .env         (copiado de .env.example)         -> chave de API do OmniRoute e tokens opcionais

Só usa a biblioteca padrão do Python.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DETACHED = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
PYTHON = sys.executable
PYTHONW = (shutil.which("pythonw") or PYTHON) if WINDOWS else PYTHON


# ---------------------------------------------------------------- .env e config.json
def carregar_env(arquivo: Path = RAIZ / ".env") -> None:
    """Lê KEY=VALOR do .env para os.environ (sem sobrescrever o que já existe)."""
    if not arquivo.exists():
        return
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        k, v = linha.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _mesclar(base: dict, extra: dict) -> dict:
    out = dict(base)
    for k, v in extra.items():
        out[k] = _mesclar(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def carregar_config() -> dict:
    """config.exemplo.json com os valores do config.json por cima (chaves novas do exemplo não somem)."""
    exemplo = json.loads((RAIZ / "config.exemplo.json").read_text(encoding="utf-8"))
    pessoal = RAIZ / "config.json"
    if pessoal.exists():
        return _mesclar(exemplo, json.loads(pessoal.read_text(encoding="utf-8")))
    return exemplo


carregar_env()
CFG = carregar_config()
BASE = os.environ.get("OMNIROUTE_URL", CFG["omniroute"]["base_url"]).rstrip("/")
PORTA_PAINEL = int(os.environ.get("PAINEL_PORTA", CFG["painel"]["porta"]))


def _pasta(valor: str) -> Path:
    p = Path(os.path.expanduser(valor))
    return (p if p.is_absolute() else RAIZ / p).resolve()


WS = _pasta(os.environ.get("ORQ_WORKSPACE", CFG["pastas"]["workspace"]))
PASTAS = {
    "relatorios": WS / "relatorios",
    "pesquisa": WS / "pesquisa",
    "carreira": WS / "carreira",
    "desenvolvimento": WS / "desenvolvimento",
    "conteudo": WS / "conteudo",
    "lote": WS / "lote",
    "leetcode": _pasta(CFG["pastas"].get("leetcode") or str(WS / "leetcode")),
    "repos": _pasta(CFG["pastas"].get("repos") or str(WS / "repos")),
}
REL = PASTAS["relatorios"]
EST = REL / "estado"
GERADOR = RAIZ / "gerador-video"
AGENDADOR = RAIZ / "agendador"


def criar_pastas() -> None:
    for p in (*PASTAS.values(), EST, PASTAS["pesquisa"] / "entrada", PASTAS["pesquisa"] / "saida",
              PASTAS["carreira"] / "aulas", PASTAS["carreira"] / "respostas", PASTAS["desenvolvimento"] / "visual",
              PASTAS["conteudo"] / "fila", PASTAS["lote"] / "fila", PASTAS["lote"] / "saida"):
        p.mkdir(parents=True, exist_ok=True)


def chave_api() -> str:
    """Chave de API do OmniRoute (Dashboard → Endpoints). Vem do .env: OMNIROUTE_API_KEY."""
    return os.environ.get("OMNIROUTE_API_KEY", "")


# ---------------------------------------------------------------- HTTP
def http(metodo: str, url: str, corpo=None, headers=None, timeout=60):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    req = urllib.request.Request(url, data=dados, method=metodo,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        return 0, f"{e.__class__.__name__}: {e}"


def chat(modelo: str, texto: str, timeout: int = 600, imagens: list | None = None) -> tuple[bool, str, str]:
    """Chama /v1/chat/completions. `modelo` pode ser uma sessão (combo) ou provedor/modelo. -> (ok, texto, modelo usado)"""
    conteudo: object = texto
    if imagens:
        conteudo = [{"type": "text", "text": texto}] + [{"type": "image_url", "image_url": {"url": u}} for u in imagens]
    st, txt = http("POST", BASE + "/v1/chat/completions",
                   {"model": modelo, "stream": False, "messages": [{"role": "user", "content": conteudo}]},
                   {"Authorization": "Bearer " + chave_api()}, timeout=timeout)
    if st != 200:
        return False, f"HTTP {st}: {txt[:1500]}", ""
    j = json.loads(txt)
    return True, j["choices"][0]["message"].get("content") or "", j.get("model", "")


# ---------------------------------------------------------------- OmniRoute local
def omniroute_exe() -> str:
    exe = shutil.which("omniroute")
    if exe:
        return exe
    if WINDOWS:
        cand = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "npm" / "omniroute.cmd"
        if cand.exists():
            return str(cand)
    return "omniroute"


def omniroute_pkg() -> Path | None:
    """Pasta do pacote npm do OmniRoute (para gerar o token local da CLI)."""
    if os.environ.get("OMNIROUTE_PKG"):
        return Path(os.environ["OMNIROUTE_PKG"])
    if "pkg" in _cache:
        return _cache["pkg"]
    pkg = None
    try:
        r = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True, timeout=30,
                           shell=WINDOWS, creationflags=NO_WINDOW)
        cand = Path(r.stdout.strip()) / "omniroute"
        pkg = cand if cand.exists() else None
    except Exception:  # noqa: BLE001
        pass
    _cache["pkg"] = pkg
    return pkg


_cache: dict = {}


def cli_token(renovar: bool = False) -> str:
    """Token que a própria CLI do OmniRoute usa na API de gestão. Só vale em localhost, não precisa de senha."""
    if os.environ.get("OMNIROUTE_MANAGE_TOKEN"):
        return os.environ["OMNIROUTE_MANAGE_TOKEN"]
    if _cache.get("cli") and not renovar:
        return _cache["cli"]
    pkg = omniroute_pkg()
    tok = ""
    if pkg:
        mod = (pkg / "bin" / "cli" / "utils" / "cliToken.mjs").as_uri()
        try:
            r = subprocess.run(["node", "-e", f"import('{mod}').then(m=>m.getCliToken()).then(t=>process.stdout.write(t||''))"],
                               capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
            tok = r.stdout.strip()
        except Exception:  # noqa: BLE001
            tok = ""
    _cache["cli"] = tok
    return tok


def gestao(metodo: str, caminho: str, corpo=None):
    """API de gestão do OmniRoute (/api/...) com o token local da CLI."""
    st, txt = http(metodo, BASE + caminho, corpo, {"x-omniroute-cli-token": cli_token()})
    if st in (401, 403):
        st, txt = http(metodo, BASE + caminho, corpo, {"x-omniroute-cli-token": cli_token(True)})
    return st, txt


def omniroute_no_ar() -> bool:
    st, _ = http("GET", BASE + "/api/health", timeout=5)
    return st == 200


def iniciar_omniroute() -> None:
    """Liga o OmniRoute em segundo plano (serve --daemon). A saída vai para relatorios/estado/omniroute-inicio.log."""
    log = EST / "omniroute-inicio.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    exe = omniroute_exe()
    with open(log, "ab") as f:
        f.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} ligando: {exe} serve --daemon --no-open\n".encode())
        f.flush()
        cmd = ["cmd", "/c", exe, "serve", "--daemon", "--no-open"] if WINDOWS else [exe, "serve", "--daemon", "--no-open"]
        subprocess.Popen(cmd, cwd=str(Path.home()), stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                         creationflags=NO_WINDOW, start_new_session=not WINDOWS)


def garantir_omniroute(espera_max_s: int = 300, log=print) -> bool:
    """Se o OmniRoute estiver desligado e `ligar_automaticamente` estiver ativo, liga e espera subir."""
    if omniroute_no_ar():
        return True
    if not CFG["omniroute"].get("ligar_automaticamente", True):
        return False
    log("OmniRoute estava desligado: ligando automaticamente…")
    try:
        iniciar_omniroute()
    except Exception as e:  # noqa: BLE001
        log(f"não consegui ligar o OmniRoute: {e}")
        return False
    t0 = time.time()
    while time.time() - t0 < espera_max_s:
        time.sleep(5)
        if omniroute_no_ar():
            log(f"OmniRoute no ar depois de {time.time() - t0:.0f}s.")
            time.sleep(5)  # tempo para carregar provedores e sessões
            return True
    return False


def popen_oculto(args: list, **kw) -> subprocess.Popen:
    """Processo em segundo plano, sem janela (Windows) e sem prender o terminal."""
    kw.setdefault("stdin", subprocess.DEVNULL)
    kw.setdefault("stdout", subprocess.DEVNULL)
    kw.setdefault("stderr", subprocess.DEVNULL)
    if WINDOWS:
        kw.setdefault("creationflags", NO_WINDOW)
    else:
        kw.setdefault("start_new_session", True)
    return subprocess.Popen(args, **kw)
