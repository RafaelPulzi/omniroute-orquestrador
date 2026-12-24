#!/usr/bin/env python3
"""Rotinas diárias que usam as sessões (combos) do OmniRoute.

Uso:
    python agendador/omni_diario.py pesquisa|carreira|dev|conteudo|lote|personalizados|consolidar|tudo [--force]

- Cada rotina grava um relatório em workspace/relatorios/AAAA-MM-DD/<rotina>.md
- `consolidar` junta tudo em 00-RESUMO-DO-DIA.md (e HOJE.md)
- Nada é publicado em lugar nenhum: só gera arquivos.
- Com o Claude Code instalado (`claude`), algumas etapas rodam como agente (lendo arquivos);
  sem ele, tudo roda pela API do OmniRoute (config: "usar_claude_code").
- `--force` refaz o que já foi feito hoje. `tudo` roda só as rotinas ativas no config.json.
"""
from __future__ import annotations

import argparse
import base64
import csv
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import comum  # noqa: E402

CFG = comum.CFG
BASE = comum.BASE
P = comum.PASTAS
REL, EST = comum.REL, comum.EST
PROMPTS = Path(__file__).resolve().parent / "prompts"
AGORA = dt.datetime.now()
HOJE = AGORA.date().isoformat()
DIA_SEM = ["seg", "ter", "qua", "qui", "sex", "sab", "dom"][AGORA.weekday()]
DIA = REL / HOJE
RE_LIMITE = re.compile(r"\b429\b|rate.?limit|quota|resource.?exhausted|too many requests", re.I)

comum.criar_pastas()
DIA.mkdir(parents=True, exist_ok=True)


class Esgotado(Exception):
    """Sessão sem cota (limite diário local ou 429 do provedor)."""


# ------------------------------------------------------------------ utilidades
def log(msg: str) -> None:
    linha = f"[{dt.datetime.now():%H:%M:%S}] {msg}"
    print(linha, flush=True)
    with (DIA / "log.txt").open("a", encoding="utf-8") as f:
        f.write(linha + "\n")


@contextmanager
def trava(espera_max_s: int = 4 * 3600):
    """Uma rotina por vez: evita rajada de chamadas quando várias tarefas atrasadas disparam juntas."""
    arq = EST / ".lock"
    inicio = time.time()
    while True:
        try:
            fd = os.open(arq, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            break
        except FileExistsError:
            if time.time() - arq.stat().st_mtime > 3 * 3600:  # trava esquecida
                arq.unlink(missing_ok=True)
                continue
            if time.time() - inicio > espera_max_s:
                raise TimeoutError("outra rotina está travando a fila")
            time.sleep(30)
    try:
        yield
    finally:
        arq.unlink(missing_ok=True)


def ler(caminho: Path, limite: int = 8000) -> str:
    try:
        t = caminho.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return t if len(t) <= limite else t[:limite] + "\n[...cortado...]"


def prompt(nome: str, **v: str) -> str:
    """Lê agendador/prompts/<nome>.md e troca {{VARIAVEIS}}. Perfil, data e estilo entram sempre."""
    t = (PROMPTS / f"{nome}.md").read_text(encoding="utf-8")
    perfil = CFG["perfil"]
    base = {"OBJETIVO": perfil["objetivo"], "AREA": perfil["area"], "NIVEL": perfil["nivel"],
            "IDIOMA": perfil["idioma"], "DATA": HOJE, "DIA": DIA_SEM, "ESTILO": CFG["conteudo"]["estilo"]}
    for k, val in {**base, **v}.items():
        t = t.replace("{{" + k + "}}", str(val))
    return t


# ------------------------------------------------------------------ uso e limites
def _uso_path() -> Path:
    return EST / f"uso-{HOJE}.json"


def uso() -> dict:
    p = _uso_path()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def registrar(sessao: str, ok: bool, seg: float, erro: str = "", esgotado: bool = False) -> None:
    u = uso()
    c = u.setdefault(sessao, {"chamadas": 0, "ok": 0, "falhas": 0, "segundos": 0.0, "esgotado": False, "erro": ""})
    c["chamadas"] += 1
    c["ok" if ok else "falhas"] += 1
    c["segundos"] = round(c["segundos"] + seg, 1)
    if erro:
        c["erro"] = erro[:200]
    if esgotado:
        c["esgotado"] = True
    _uso_path().write_text(json.dumps(u, ensure_ascii=False, indent=1), encoding="utf-8")


def checar_cota(sessao: str) -> None:
    c = uso().get(sessao, {})
    if c.get("esgotado") and CFG["parar_sessao_apos_429"]:
        raise Esgotado(f"{sessao}: recebeu 429 hoje, pulada")
    lim = CFG["limites_dia"].get(sessao, 3)
    if c.get("chamadas", 0) >= lim:
        raise Esgotado(f"{sessao}: limite diário local ({lim}) atingido")


def timeout_de(sessao: str) -> int:
    return CFG["timeouts_s"].get(sessao, CFG["timeouts_s"]["padrao"])


# ------------------------------------------------------------------ chamadas
def api_chat(sessao: str, texto: str, imagens: list[Path] | None = None, contar_limite: bool = True) -> str:
    """Chama a sessão pela API do OmniRoute (funciona para qualquer estratégia, inclusive fusion e pipeline)."""
    if contar_limite:
        checar_cota(sessao)
    urls = None
    if imagens:
        urls = [f"data:{'image/png' if i.suffix.lower() == '.png' else 'image/jpeg'};base64,"
                f"{base64.b64encode(i.read_bytes()).decode()}" for i in imagens]
    t0 = time.time()
    ok, saida, _ = comum.chat(sessao, texto, timeout=timeout_de(sessao), imagens=urls)
    if not ok:
        lim = saida.startswith("HTTP 429") or bool(RE_LIMITE.search(saida[:300]))
        registrar(sessao, False, time.time() - t0, saida[:200], esgotado=lim)
        raise Esgotado(f"{sessao}: {saida[:200]}") if lim else RuntimeError(saida[:400])
    registrar(sessao, True, time.time() - t0)
    time.sleep(CFG["pausa_entre_chamadas_s"])
    return saida


def tem_claude() -> bool:
    modo = CFG.get("usar_claude_code", "auto")
    if modo == "nunca":
        return False
    achou = bool(shutil.which("claude"))
    if modo == "sempre" and not achou:
        raise RuntimeError("usar_claude_code = sempre, mas o comando `claude` não está no PATH")
    return achou


def claude_pasta(pasta: Path, sessao: str, texto: str, tools: str = "Read,Glob,Grep",
                 max_turns: int = 6, add_dirs: list[Path] | None = None) -> str:
    """Roda `claude -p` dentro da pasta, apontado para o OmniRoute com a sessão escolhida. Só leitura por padrão."""
    checar_cota(sessao)
    cmd = [shutil.which("claude"), "-p", "--model", sessao, "--max-turns", str(max_turns), "--allowedTools", tools]
    for d in add_dirs or []:
        cmd += ["--add-dir", str(d)]
    env = {**os.environ, "ANTHROPIC_BASE_URL": BASE, "ANTHROPIC_AUTH_TOKEN": comum.chave_api(),
           "ANTHROPIC_API_KEY": "", "ANTHROPIC_MODEL": sessao,
           "CLAUDE_CODE_MAX_CONTEXT_TOKENS": str(CFG.get("claude_code_contexto_tokens", 128000))}
    t0 = time.time()
    try:
        r = subprocess.run(cmd, input=texto, cwd=pasta, capture_output=True, text=True, env=env,
                           encoding="utf-8", errors="replace", timeout=timeout_de(sessao), creationflags=comum.NO_WINDOW)
    except subprocess.TimeoutExpired:
        registrar(sessao, False, time.time() - t0, "timeout")
        raise
    saida = (r.stdout or "").strip()
    if r.returncode != 0 or not saida:
        erro = (r.stderr or saida or "sem saída")[-300:]
        lim = bool(RE_LIMITE.search(erro))
        registrar(sessao, False, time.time() - t0, erro, esgotado=lim)
        raise Esgotado(f"{sessao}: {erro}") if lim else RuntimeError(f"{sessao}: {erro}")
    registrar(sessao, True, time.time() - t0)
    time.sleep(CFG["pausa_entre_chamadas_s"])
    return saida


def agente_ou_api(pasta: Path, sessao: str, texto: str, **kw) -> str:
    """Claude Code se disponível (pode ler arquivos da pasta); senão, a mesma sessão pela API."""
    return claude_pasta(pasta, sessao, texto, **kw) if tem_claude() else api_chat(sessao, texto)


def anexar_arquivos(arquivos: list[Path], limite_total: int = 60000) -> str:
    """Sem Claude Code, o conteúdo dos arquivos de texto vai junto no prompt."""
    partes, total = [], 0
    for f in arquivos:
        if f.suffix.lower() not in {".md", ".txt", ".csv", ".json", ".py", ".sql", ".html", ".yml", ".yaml", ".toml", ".log"}:
            partes.append(f"=== {f.name} ===\n(formato {f.suffix} não pode ser lido sem o Claude Code; pulado)")
            continue
        t = ler(f, 20000)
        total += len(t)
        if total > limite_total:
            partes.append(f"=== {f.name} ===\n(pulado: limite de tamanho do prompt)")
            continue
        partes.append(f"=== {f.name} ===\n{t}")
    return "\n\n".join(partes)


def resumo_repo(repo: Path, max_arquivos: int = 8) -> str:
    """Retrato do repositório para revisão sem Claude Code: árvore + README + alguns arquivos de código."""
    ignorar = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".next"}
    arvore, codigo = [], []
    for p in sorted(repo.rglob("*")):
        if any(parte in ignorar for parte in p.relative_to(repo).parts):
            continue
        if p.is_file():
            arvore.append(str(p.relative_to(repo)))
            if p.suffix in {".py", ".js", ".ts", ".go", ".rs", ".java", ".sql"} and p.stat().st_size < 15000:
                codigo.append(p)
    readme = next((repo / n for n in ("README.md", "readme.md", "README.rst") if (repo / n).exists()), None)
    partes = ["ÁRVORE:\n" + "\n".join(arvore[:300])]
    if readme:
        partes.append("README:\n" + ler(readme, 6000))
    partes.append(anexar_arquivos(codigo[:max_arquivos], 40000))
    return "\n\n".join(partes)


# ------------------------------------------------------------------ estrutura de rotina/etapa
class Job:
    def __init__(self, nome: str, force: bool):
        self.nome, self.force = nome, force
        self.arq_est = EST / f"job-{HOJE}-{nome}.json"
        self.estado = json.loads(self.arq_est.read_text(encoding="utf-8")) if self.arq_est.exists() else {}
        self.md = DIA / f"{nome}.md"
        if force or not self.md.exists():
            self.md.write_text(f"# {nome.upper()} — {HOJE} ({DIA_SEM})\n", encoding="utf-8")

    def etapa(self, rotulo: str, sessao: str, fn) -> str | None:
        if not self.force and self.estado.get(rotulo) == "ok":
            return None
        log(f"{self.nome}/{rotulo} -> {sessao}")
        try:
            saida = fn()
            self.estado[rotulo] = "ok"
            corpo = f"\n\n## {rotulo}  \n`sessão: {sessao}`\n\n{saida}\n"
        except Esgotado as e:
            self.estado[rotulo] = "esgotado"
            corpo = f"\n\n## {rotulo}  \n`sessão: {sessao}` — ⏸ pulado: {e}\n"
        except Exception as e:  # noqa: BLE001
            self.estado[rotulo] = "falhou"
            corpo = f"\n\n## {rotulo}  \n`sessão: {sessao}` — ⚠ falhou: {e.__class__.__name__}: {str(e)[:400]}\n"
            log(corpo.strip())
        with self.md.open("a", encoding="utf-8") as f:
            f.write(corpo)
        self.salvar()
        return corpo

    def nota(self, rotulo: str, texto: str, marcar_ok: str | None = None) -> None:
        with self.md.open("a", encoding="utf-8") as f:
            f.write(f"\n\n## {rotulo}\n{texto}\n")
        if marcar_ok:
            self.estado[marcar_ok] = "ok"
            self.salvar()

    def salvar(self) -> None:
        self.arq_est.write_text(json.dumps(self.estado, indent=1, ensure_ascii=False), encoding="utf-8")


def _vistos(nome: str) -> dict:
    arq = EST / f"{nome}.json"
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}


def _salvar_vistos(nome: str, d) -> None:
    (EST / f"{nome}.json").write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")


# ------------------------------------------------------------------ rotinas
def job_pesquisa(force: bool) -> None:
    """Lê arquivos novos de workspace/pesquisa/entrada e gera um relatório de leitura."""
    j = Job("pesquisa", force)
    pasta = P["pesquisa"]
    entrada = pasta / "entrada"
    vistos = _vistos("pesquisa-processados")
    novos = [f for f in sorted(entrada.iterdir())
             if f.is_file() and not f.name.startswith(("_", ".")) and vistos.get(f.name) != f.stat().st_mtime
             ][: CFG["pesquisa"]["max_arquivos_dia"]]
    if not novos:
        j.nota("Leitura de documentos", "Sem arquivos novos em `pesquisa/entrada/`. Nenhuma chamada feita.", "leitura")
        return
    lista = "\n".join(f"- entrada/{f.name}" for f in novos)

    def fn() -> str:
        if tem_claude():
            t = claude_pasta(pasta, "research/contexto-longo", prompt("pesquisa-leitura", ARQUIVOS=lista), max_turns=12)
        else:
            t = api_chat("research/contexto-longo",
                         prompt("pesquisa-leitura", ARQUIVOS=lista) + "\n\nCONTEÚDO DOS ARQUIVOS:\n" + anexar_arquivos(novos))
        (pasta / "saida" / f"{HOJE}-leitura.md").write_text(t, encoding="utf-8")
        return t

    j.etapa("leitura", "research/contexto-longo", fn)
    if j.estado.get("leitura") == "ok":
        for f in novos:
            vistos[f.name] = f.stat().st_mtime
        _salvar_vistos("pesquisa-processados", vistos)


def job_carreira(force: bool) -> None:
    """Aula do dia com exercício (corrige a resposta de ontem), plano do dia e rascunho de post a partir de um PR."""
    j = Job("carreira", force)
    pasta = P["carreira"]
    tema = CFG["carreira"]["temas_por_dia"][DIA_SEM]
    ontem = (AGORA.date() - dt.timedelta(days=1)).isoformat()
    ontem_aula = ler(pasta / "aulas" / f"{ontem}.md", 5000)
    resp = ler(pasta / "respostas" / f"{ontem}.md", 6000)

    def aula() -> str:
        t = agente_ou_api(pasta, "carreira/estudo-guiado",
                          prompt("carreira-aula", TEMA=tema, AULA_ONTEM=ontem_aula or "(nenhuma)",
                                 RESPOSTA_ONTEM=resp or "(sem respostas enviadas)"), max_turns=4)
        (pasta / "aulas" / f"{HOJE}.md").write_text(t, encoding="utf-8")
        return t

    j.etapa("Aula do dia + exercício", "carreira/estudo-guiado", aula)

    objetivos = ler(comum.RAIZ / "objetivos-semana.md", 2000)
    recentes = "\n\n".join(ler(p / "carreira.md", 3500) for p in sorted(REL.glob("20??-??-??"))[-4:-1])
    j.etapa("Plano do dia", "geral/generalista", lambda: agente_ou_api(
        pasta, "geral/generalista",
        prompt("carreira-plano", OBJETIVOS=objetivos or "(sem objetivos da semana: use o objetivo do perfil)",
               RECENTES=recentes or "(sem histórico ainda)"), max_turns=3))

    if not CFG["carreira"].get("post_de_pr", True):
        return

    def post_tecnico() -> str:
        gh = shutil.which("gh")
        if not gh:
            return "`gh` (GitHub CLI) não encontrado: sem PR para transformar em post. Pulado."
        r = subprocess.run([gh, "search", "prs", "--author", "@me", "--merged", "--sort", "updated",
                            "--limit", "1", "--json", "title,url,repository,body,closedAt"],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        if r.returncode != 0 or r.stdout.strip() in ("", "[]"):
            return "Nenhum PR mesclado encontrado (ou `gh` sem login). Pulado."
        pr = json.loads(r.stdout)[0]
        vistos = _vistos("post-tecnico-vistos")
        if pr["url"] in vistos:
            return f"O último PR ({pr['url']}) já virou rascunho antes. Nenhuma chamada feita."
        t = api_chat("carreira/post-tecnico", prompt("carreira-post-tecnico", PR=json.dumps(pr, ensure_ascii=False)[:6000]))
        vistos[pr["url"]] = HOJE
        _salvar_vistos("post-tecnico-vistos", vistos)
        return f"PR: {pr['url']}\n\n{t}"

    j.etapa("Rascunho de post técnico", "carreira/post-tecnico", post_tecnico)


def job_dev(force: bool) -> None:
    """Puzzle do dia (pipeline), puzzle difícil (fusion), revisão de repositório e crítica de telas."""
    j = Job("desenvolvimento", force)
    pasta = P["desenvolvimento"]
    cfg = CFG["dev"]
    tema = cfg["temas_por_dia"][DIA_SEM]
    j.etapa("Puzzle do dia (médio, já verificado)", "puzzle/pipeline",
            lambda: api_chat("puzzle/pipeline", prompt("dev-puzzle", TEMA=tema)))
    if DIA_SEM in cfg["dias_conselho"]:
        j.etapa("Puzzle difícil (painel de modelos)", "puzzle/conselho",
                lambda: api_chat("puzzle/conselho", prompt("dev-puzzle-dificil", TEMA=tema)))

    repos = cfg.get("repos_revisao") or []
    if repos:
        nome = repos[AGORA.toordinal() % len(repos)]
        repo = Path(os.path.expanduser(nome))
        repo = repo if repo.is_absolute() else P["repos"] / nome
        if repo.exists():
            agente = DIA_SEM in cfg["dias_agente"]
            sessao = "puzzle/agente" if agente else "code/principal"
            texto = prompt("dev-repo", REPO=repo.name, CAMINHO=str(repo))
            if tem_claude():
                fn = lambda: claude_pasta(pasta, sessao, texto, max_turns=16 if agente else 10, add_dirs=[repo])  # noqa: E731
            else:
                fn = lambda: api_chat(sessao, texto + "\n\nRETRATO DO REPOSITÓRIO:\n" + resumo_repo(repo))  # noqa: E731
            j.etapa(f"Revisão do repo {repo.name}", sessao, fn)
        else:
            j.nota("Revisão de repo", f"`{repo}` não existe; ajuste `dev.repos_revisao` ou `pastas.repos` no config.json.")

    visual = pasta / "visual"
    vistos = _vistos("visual-processados")
    novas = [f for f in sorted(visual.iterdir()) if f.suffix.lower() in {".png", ".jpg", ".jpeg"}
             and vistos.get(f.name) != f.stat().st_mtime][:3]
    if novas:
        rot = "Crítica de UI (imagens em desenvolvimento/visual)"
        j.etapa(rot, "frontend/visual", lambda: api_chat(
            "frontend/visual", prompt("dev-visual", ARQUIVOS=", ".join(f.name for f in novas)), imagens=novas))
        if j.estado.get(rot) == "ok":
            for f in novas:
                vistos[f.name] = f.stat().st_mtime
            _salvar_vistos("visual-processados", vistos)


def _extrair(rotulo: str, texto: str) -> str:
    m = re.search(rf"^{rotulo}\s*:\s*(.+)$", texto, re.M | re.I)
    return m.group(1).strip() if m else ""


def job_conteudo(force: bool) -> None:
    """Ideias -> 3 posts -> revisão (postar ou não) -> roteiro de vídeo (JSON) -> vídeo nos dias configurados."""
    j = Job("conteudo", force)
    pasta = P["conteudo"]
    cfg = CFG["conteudo"]
    fila = pasta / "fila" / HOJE
    fila.mkdir(parents=True, exist_ok=True)
    tema = cfg["temas"][AGORA.toordinal() % len(cfg["temas"])]
    gerador = comum.GERADOR
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}

    if os.environ.get("THREADS_TOKEN") and (gerador / "config.toml").exists():
        def referencias() -> str:
            r = subprocess.run([sys.executable, "gerar_video.py", "referencias", "--tema", tema, "--limite", "15"],
                               cwd=gerador, env=env, capture_output=True, text=True, encoding="utf-8", timeout=600)
            return (r.stdout + r.stderr)[-1500:]
        j.etapa("Referências do Threads (API oficial)", "conteudo/curadoria", referencias)
    refs = ""
    pasta_ref = gerador / "saida" / "referencias"
    if pasta_ref.exists():
        recentes = sorted(pasta_ref.glob("*.ideias.md"), key=lambda p: p.stat().st_mtime)[-1:]
        refs = "\n".join(ler(p, 5000) for p in recentes)

    def curadoria() -> str:
        t = agente_ou_api(pasta, "conteudo/curadoria", prompt(
            "conteudo-curadoria", TEMA=tema,
            REFS=refs or "(sem referências coletadas: crie ideias originais sobre o tema)"), max_turns=3)
        (fila / "1-ideias.md").write_text(t, encoding="utf-8")
        return t

    j.etapa("Ideias (curadoria)", "conteudo/curadoria", curadoria)

    def posts() -> str:
        t = agente_ou_api(pasta, "conteudo/post-texto", prompt("conteudo-posts", IDEIAS=ler(fila / "1-ideias.md")), max_turns=3)
        (fila / "2-posts.md").write_text(t, encoding="utf-8")
        return t

    j.etapa("Posts candidatos (3)", "conteudo/post-texto", posts)

    def revisao() -> str:
        t = agente_ou_api(pasta, "conteudo/revisor", prompt("conteudo-revisor", POSTS=ler(fila / "2-posts.md")), max_turns=3)
        (fila / "3-decisao.md").write_text(t, encoding="utf-8")
        return t

    j.etapa("Decisão: postar ou não", "conteudo/revisor", revisao)
    melhor = _extrair("MELHOR_IDEIA", ler(fila / "3-decisao.md")) or tema

    if cfg.get("roteiro_diario", True):
        def roteiro() -> str:
            t = api_chat("conteudo/roteiro-video", f"Pedido: vídeo sobre: {melhor}")
            (fila / "4-roteiro.json").write_text(t, encoding="utf-8")
            return f"Roteiro salvo em `conteudo/fila/{HOJE}/4-roteiro.json`.\n\n" + t[:2500]
        j.etapa("Roteiro de vídeo (pipeline)", "conteudo/roteiro-video", roteiro)

    if DIA_SEM in cfg.get("dias_video", []):
        if not (gerador / "config.toml").exists():
            j.nota("Vídeo", "Pulado: falta `gerador-video/config.toml` (copie o config.exemplo.toml).")
        else:
            def video() -> str:
                for c in ("conteudo/roteiro-video", "conteudo/revisor", "midia/imagem"):
                    checar_cota(c)
                t0 = time.time()
                roteiro_json = fila / "4-roteiro.json"
                args = ["--roteiro", str(roteiro_json)] if roteiro_json.exists() else ["--ideia", melhor]
                r = subprocess.run([sys.executable, "gerar_video.py", "video", *args], cwd=gerador, env=env,
                                   capture_output=True, text=True, encoding="utf-8", timeout=2400,
                                   creationflags=comum.NO_WINDOW)
                ok = r.returncode == 0
                registrar("midia/imagem", ok, time.time() - t0, "" if ok else (r.stderr or "")[-200:])
                if not ok:
                    raise RuntimeError((r.stderr or r.stdout)[-600:])
                return "```\n" + r.stdout[-1200:] + "\n```\nVídeo, legenda e revisão estão em gerador-video/saida/."
            j.etapa("Vídeo completo (gerar_video.py)", "midia/imagem + roteiro", video)


def job_lote(force: bool) -> None:
    """Fila de prompts (workspace/lote/fila/*.txt) na sessão lote/gratuito + teste de saúde das sessões."""
    j = Job("lote", force)
    pasta = P["lote"]
    fila, feito, saida = pasta / "fila", pasta / "fila" / "feito", pasta / "saida"
    feito.mkdir(parents=True, exist_ok=True)
    tarefas = sorted(fila.glob("*.txt"))[: CFG["lote"]["max_tarefas_dia"]]
    if not tarefas:
        j.nota("Fila em lote", "Fila vazia (`lote/fila/*.txt`). Cada .txt é um prompt.")
    for t in tarefas:
        def rodar(t=t) -> str:
            r = api_chat("lote/gratuito", t.read_text(encoding="utf-8"))
            (saida / f"{HOJE}_{t.stem}.md").write_text(r, encoding="utf-8")
            shutil.move(str(t), feito / t.name)
            return r[:1500]
        j.etapa(f"Tarefa {t.name}", "lote/gratuito", rodar)

    pesado = DIA_SEM == CFG["saude"]["dia_pesada"]
    alvo = CFG["saude"]["leve"] + (CFG["saude"]["pesada"] if pesado else [])
    linhas = ["| Sessão | Resultado | Tempo | Obs |", "|---|---|---|---|"]
    hist = EST / "historico-saude.csv"
    novo = not hist.exists()
    with hist.open("a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if novo:
            w.writerow(["data", "combo", "ok", "segundos", "erro"])
        for sessao in alvo:
            t0, ok, erro = time.time(), False, ""
            try:
                api_chat(sessao, "Responda apenas: OK", contar_limite=False)
                ok = True
            except Esgotado as e:
                erro = str(e)
            except Exception as e:  # noqa: BLE001
                erro = f"{e.__class__.__name__}: {str(e)[:120]}"
            seg = round(time.time() - t0, 1)
            w.writerow([HOJE, sessao, ok, seg, erro])
            linhas.append(f"| `{sessao}` | {'✅' if ok else '❌'} | {seg}s | {erro} |")
        if pesado:  # imagem: 1 teste real e barato por semana. A rota de imagens não aceita sessões: tenta modelo a modelo.
            t0, ok, erro = time.time(), False, ""
            for m_img in CFG["modelos_imagem"]:
                st, txt = comum.http("POST", BASE + "/v1/images/generations",
                                     {"model": m_img, "prompt": "simple warm sunrise, minimal", "n": 1,
                                      "size": "512x512", "response_format": "b64_json"},
                                     {"Authorization": "Bearer " + comum.chave_api()}, timeout=240)
                ok, erro = st == 200, "" if st == 200 else f"{m_img}: HTTP {st}"
                if ok:
                    break
            registrar("midia/imagem", ok, time.time() - t0, erro)
            w.writerow([HOJE, "midia/imagem", ok, round(time.time() - t0, 1), erro])
            linhas.append(f"| `midia/imagem` | {'✅' if ok else '❌'} | {round(time.time() - t0, 1)}s | {erro} |")
        else:
            linhas.append(f"| _sessões pesadas (fusion/pipeline/agente/imagem)_ | testadas só no dia `{CFG['saude']['dia_pesada']}` | | |")
    j.nota("Saúde das sessões", "\n".join(linhas), "saude")


def job_personalizados(force: bool) -> None:
    """Rotinas definidas em "jobs_personalizados" no config.json (sem escrever código)."""
    for jp in CFG.get("jobs_personalizados", []):
        if not jp.get("ativo") or (jp.get("dias") and DIA_SEM not in jp["dias"]):
            continue
        nome = re.sub(r"[^\w-]", "_", jp["nome"])
        j = Job(nome, force)
        texto = prompt(jp["prompt"], **{k: str(v) for k, v in (jp.get("variaveis") or {}).items()})
        j.etapa(jp.get("titulo", jp["nome"]), jp["sessao"], lambda: api_chat(jp["sessao"], texto))


def tabela_uso() -> str:
    u = uso()
    linhas = ["| Sessão | Chamadas / limite local | OK | Falhas | Tempo | Estado |", "|---|---|---|---|---|---|"]
    for sessao in sorted({k for k in CFG["limites_dia"] if not k.startswith("_")} | set(u)):
        c = u.get(sessao, {})
        lim = CFG["limites_dia"].get(sessao, "—")
        no_lim = isinstance(lim, int) and c.get("chamadas", 0) >= lim
        estado = "⛔ 429 hoje" if c.get("esgotado") else ("⚠ no limite" if no_lim else "ok")
        linhas.append(f"| `{sessao}` | {c.get('chamadas', 0)} / {lim} | {c.get('ok', 0)} | {c.get('falhas', 0)} | "
                      f"{c.get('segundos', 0)}s | {estado if c else '—'} |")
    return "\n".join(linhas)


def notificar(titulo: str, texto: str) -> None:
    """Notificação do sistema (Windows: toast; macOS: osascript; Linux: notify-send). Falha em silêncio."""
    try:
        if comum.WINDOWS:
            ps = ("[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] | Out-Null;"
                  "$t=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent('ToastText02');"
                  f"$t.GetElementsByTagName('text')[0].AppendChild($t.CreateTextNode('{titulo}'))|Out-Null;"
                  f"$t.GetElementsByTagName('text')[1].AppendChild($t.CreateTextNode('{texto}'))|Out-Null;"
                  "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
                  "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe')"
                  ".Show([Windows.UI.Notifications.ToastNotification]::new($t))")
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], timeout=30, creationflags=comum.NO_WINDOW)
        elif sys.platform == "darwin":
            subprocess.run(["osascript", "-e", f'display notification "{texto}" with title "{titulo}"'], timeout=30)
        elif shutil.which("notify-send"):
            subprocess.run(["notify-send", titulo, texto], timeout=30)
    except Exception:  # noqa: BLE001
        pass


ROTINAS_RESUMO = ("carreira", "desenvolvimento", "conteudo", "pesquisa", "lote")


def job_consolidar(force: bool) -> None:
    """Junta os relatórios do dia em 00-RESUMO-DO-DIA.md (+ HOJE.md, INDEX.md e revisão semanal no domingo)."""
    j = Job("consolidar", force)
    pasta = P["pesquisa"]
    extras = [re.sub(r"[^\w-]", "_", jp["nome"]) for jp in CFG.get("jobs_personalizados", []) if jp.get("ativo")]
    partes, status = [], {}
    for nome in (*ROTINAS_RESUMO, *extras):
        arq, est = DIA / f"{nome}.md", EST / f"job-{HOJE}-{nome}.json"
        v = set(json.loads(est.read_text(encoding="utf-8")).values()) if est.exists() else set()
        status[nome] = "não rodou" if not arq.exists() or not v else ("ok" if v == {"ok"} else "parcial")
        if arq.exists():
            partes.append(f"=== {nome} ===\n{ler(arq, 6500)}")
    cabecalho = (f"# Resumo do dia — {HOJE} ({DIA_SEM})\n\n| Rotina | Status |\n|---|---|\n"
                 + "\n".join(f"| {k} | {v} |" for k, v in status.items())
                 + "\n\n## Uso das sessões hoje\n\n" + tabela_uso() + "\n\n")
    corpo = j.etapa("Síntese", "research/contexto-longo", lambda: agente_ou_api(
        pasta, "research/contexto-longo",
        prompt("consolidar", RELATORIOS="\n\n".join(partes) or "(nenhum relatório hoje)", USO=tabela_uso()), max_turns=2))
    anterior = ler(j.md, 20000)
    sintese = corpo or (anterior.split("## Síntese", 1)[-1] if "## Síntese" in anterior else "")
    texto = cabecalho + (sintese or "_Síntese indisponível hoje (veja a tabela acima e os relatórios de cada rotina)._")
    (DIA / "00-RESUMO-DO-DIA.md").write_text(texto, encoding="utf-8")
    (REL / "HOJE.md").write_text(texto, encoding="utf-8")

    if DIA_SEM == "dom":
        semana = "\n\n".join(f"=== {p.name} ===\n{ler(p / '00-RESUMO-DO-DIA.md', 5000)}"
                             for p in sorted(REL.glob("20??-??-??"))[-7:])
        r = j.etapa("Revisão semanal", "geral/generalista", lambda: agente_ou_api(
            pasta, "geral/generalista", prompt("consolidar-semana", RESUMOS=semana), max_turns=2))
        if r:
            (DIA / "01-REVISAO-SEMANAL.md").write_text(r, encoding="utf-8")
            (REL / "SEMANA.md").write_text(r, encoding="utf-8")

    idx = REL / "INDEX.md"
    if not idx.exists():
        idx.write_text("# Índice\n\n| Dia | Rotinas |\n|---|---|\n", encoding="utf-8")
    atual = idx.read_text(encoding="utf-8")
    if f"[{HOJE}]" not in atual:
        resumo = ", ".join(f"{k}: {v}" for k, v in status.items())
        idx.write_text(atual + f"| [{HOJE}]({HOJE}/00-RESUMO-DO-DIA.md) | {resumo} |\n", encoding="utf-8")
    notificar("Relatórios do OmniRoute prontos", f"{HOJE}: abra o painel ou relatorios/HOJE.md")


JOBS = {"pesquisa": job_pesquisa, "carreira": job_carreira, "dev": job_dev, "conteudo": job_conteudo,
        "lote": job_lote, "personalizados": job_personalizados, "consolidar": job_consolidar}


def ativo(nome: str) -> bool:
    if nome == "personalizados":
        return any(jp.get("ativo") for jp in CFG.get("jobs_personalizados", []))
    return bool(CFG["jobs"].get(nome, {}).get("ativo", True))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rotina", choices=[*JOBS, "tudo"])
    ap.add_argument("--force", action="store_true", help="refaz mesmo o que já foi feito hoje")
    a = ap.parse_args()
    if not comum.chave_api():
        log("OMNIROUTE_API_KEY vazio: preencha o .env (copie de .env.example). Rotina cancelada.")
        sys.exit(2)
    if not comum.garantir_omniroute(log=log):
        log(f"OmniRoute não respondeu em {BASE}. Ligue com `omniroute` (ou ative omniroute.ligar_automaticamente). Rotina cancelada.")
        sys.exit(2)
    with trava():
        nomes = [n for n in JOBS if ativo(n)] if a.rotina == "tudo" else [a.rotina]
        for nome in nomes:
            try:
                JOBS[nome](a.force)
            except Exception as e:  # noqa: BLE001
                log(f"{nome}: erro inesperado {e.__class__.__name__}: {e}")


if __name__ == "__main__":
    main()
