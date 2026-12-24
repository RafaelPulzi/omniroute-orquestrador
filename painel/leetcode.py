"""Aba LeetCode do Painel OmniRoute.

- Busca problemas no LeetCode (enunciado, código inicial, exemplos) e guarda em <pasta leetcode>/.cache
- Salva rascunhos em <pasta leetcode>/solucoes/<id>-<slug>/solucao.<ext>
- Roda localmente (Python) ou no próprio LeetCode (todas as linguagens, inclusive SQL)
- Envia (Submit) ao LeetCode com a SUA sessão (cookies colados por você; ficam só nesta máquina)
- Publica no GitHub com o git do computador (só as suas soluções e anotações, nunca o enunciado)
- Pede dica / revisão às sessões do OmniRoute

Só usa a biblioteca padrão do Python.
"""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

LC = os.environ.get("PAINEL_LEETCODE", "https://leetcode.com")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

EXT = {"python3": "py", "python": "py", "pythondata": "py", "mysql": "sql", "mssql": "sql", "oraclesql": "sql",
       "postgresql": "sql", "cpp": "cpp", "c": "c", "java": "java", "javascript": "js", "typescript": "ts",
       "csharp": "cs", "golang": "go", "rust": "rs", "kotlin": "kt", "swift": "swift", "ruby": "rb",
       "scala": "scala", "php": "php", "dart": "dart", "elixir": "ex", "erlang": "erl", "racket": "rkt"}

Q_PROBLEMA = """query problema($titleSlug: String!) { question(titleSlug: $titleSlug) {
  questionId questionFrontendId title titleSlug content isPaidOnly difficulty categoryTitle
  exampleTestcases sampleTestCase metaData hints status topicTags { name slug }
  codeSnippets { lang langSlug code } } }"""
Q_DIARIO = """query { activeDailyCodingChallengeQuestion { date link question { titleSlug } } }"""
Q_USUARIO = """query { userStatus { isSignedIn username } }"""

HARNESS = r'''
import json, sys, io, time, traceback, contextlib
from typing import *
import collections, heapq, math, bisect, itertools, functools, string, re, random, operator
from collections import *
from heapq import *
from bisect import *
from functools import *
from itertools import *
from math import *

class ListNode:
    def __init__(self, val=0, next=None):
        self.val = val; self.next = next
class TreeNode:
    def __init__(self, val=0, left=None, right=None):
        self.val = val; self.left = left; self.right = right

def _para_lista(v):
    cab = atual = ListNode()
    for x in v or []:
        atual.next = ListNode(x); atual = atual.next
    return cab.next
def _de_lista(no):
    out, vistos = [], 0
    while no is not None and vistos < 100000:
        out.append(no.val); no = no.next; vistos += 1
    return out
def _para_arvore(v):
    if not v or v[0] is None: return None
    raiz = TreeNode(v[0]); fila = collections.deque([raiz]); i = 1
    while fila and i < len(v):
        no = fila.popleft()
        if i < len(v) and v[i] is not None:
            no.left = TreeNode(v[i]); fila.append(no.left)
        i += 1
        if i < len(v) and v[i] is not None:
            no.right = TreeNode(v[i]); fila.append(no.right)
        i += 1
    return raiz
def _de_arvore(r):
    out, fila = [], collections.deque([r])
    while fila:
        no = fila.popleft()
        if no is None: out.append(None); continue
        out.append(no.val); fila.append(no.left); fila.append(no.right)
    while out and out[-1] is None: out.pop()
    return out
def _entrada(v, t):
    if t == "ListNode": return _para_lista(v)
    if t == "TreeNode": return _para_arvore(v)
    if t == "ListNode[]": return [_para_lista(x) for x in v]
    if t == "TreeNode[]": return [_para_arvore(x) for x in v]
    return v
def _saida(v, t):
    if isinstance(v, ListNode) or t == "ListNode": return _de_lista(v)
    if isinstance(v, TreeNode) or t == "TreeNode": return _de_arvore(v) if v is not None else []
    if t in ("ListNode[]",): return [_de_lista(x) for x in v]
    if t in ("TreeNode[]",): return [_de_arvore(x) for x in v]
    if isinstance(v, float) and t in ("double", "float"): return round(v, 5)
    return v

d = json.load(sys.stdin)
ns = dict(globals())
res = []
try:
    import linecache
    linecache.cache["<solucao>"] = (len(d["codigo"]), None, d["codigo"].splitlines(True), "<solucao>")
    exec(compile(d["codigo"], "<solucao>", "exec"), ns)
except Exception:
    print(json.dumps({"erro_compilacao": traceback.format_exc(limit=-3)})); sys.exit(0)
meta = d["meta"]
for caso in d["casos"]:
    buf = io.StringIO(); t0 = time.perf_counter()
    try:
        args = [_entrada(json.loads(lin), p["type"]) for lin, p in zip(caso, meta["params"])]
        with contextlib.redirect_stdout(buf):
            r = getattr(ns["Solution"](), meta["name"])(*args)
        rt = meta.get("return", {}).get("type", "")
        if rt == "void" and args:
            r = args[0]; rt = meta["params"][0]["type"]
        res.append({"saida": json.dumps(_saida(r, rt), ensure_ascii=False), "stdout": buf.getvalue()[-2000:],
                    "ms": round((time.perf_counter() - t0) * 1000, 2)})
    except Exception:
        tb = traceback.format_exc()
        partes = tb.split('File "<solucao>"', 1)
        res.append({"erro": ("Traceback (sua solução):\n  File \"<solucao>\"" + partes[1]) if len(partes) > 1 else tb[-1500:],
                    "stdout": buf.getvalue()[-2000:]})
print(json.dumps({"casos": res}, ensure_ascii=False))
'''


class SemSessao(Exception):
    pass


class LeetCode:
    def __init__(self, pasta: Path, objetivos: Path, chat, perfil: dict | None = None):
        """chat(combo, prompt) -> (ok, texto, modelo) é a ponte para o OmniRoute (vem do painel)."""
        self.pasta = pasta
        self.perfil = perfil or {}
        self.cache = self.pasta / ".cache"
        self.problemas = self.cache / "problemas"
        self.solucoes = self.pasta / "solucoes"
        self.arq_estado = self.cache / "painel-leetcode.json"
        self.arq_sessao = self.cache / "sessao-leetcode.json"
        self.objetivos = objetivos
        self.chat = chat

    # ------------------------------------------------------------ estado local
    def _ler(self, p: Path, padrao):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return padrao

    def _gravar(self, p: Path, obj) -> None:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(p)

    def estado(self) -> dict:
        e = self._ler(self.arq_estado, {})
        e.setdefault("fila", [])
        e.setdefault("historico", [])
        e.setdefault("notas", {})
        e.setdefault("opcoes", {"publicar_ao_aceitar": True, "linguagem": "python3"})
        return e

    def salvar_estado(self, e: dict) -> None:
        self._gravar(self.arq_estado, e)

    def sessao(self) -> dict:
        s = self._ler(self.arq_sessao, {})
        return s if s.get("LEETCODE_SESSION") and s.get("csrftoken") else {}

    # ------------------------------------------------------------ HTTP LeetCode
    def _req(self, metodo: str, caminho: str, corpo=None, slug: str | None = None, auth=False, timeout=30):
        h = {"User-Agent": UA, "Content-Type": "application/json", "Accept": "application/json",
             "Origin": LC, "Referer": f"{LC}/problems/{slug}/" if slug else f"{LC}/problemset/"}
        s = self.sessao()
        if s:
            h["Cookie"] = f"LEETCODE_SESSION={s['LEETCODE_SESSION']}; csrftoken={s['csrftoken']}"
            h["x-csrftoken"] = s["csrftoken"]
        elif auth:
            raise SemSessao("Conecte sua conta do LeetCode (botão “Conectar LeetCode”).")
        dados = json.dumps(corpo).encode() if corpo is not None else None
        req = urllib.request.Request(LC + caminho, data=dados, method=metodo, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            return 0, f"{e.__class__.__name__}: {e}"

    def _gql(self, query: str, variaveis=None, slug=None):
        st, txt = self._req("POST", "/graphql", {"query": query, "variables": variaveis or {}}, slug)
        if st != 200:
            raise RuntimeError(self._explicar(st, txt))
        d = json.loads(txt)
        if d.get("errors"):
            raise RuntimeError("; ".join(e.get("message", "") for e in d["errors"]))
        return d["data"]

    @staticmethod
    def _explicar(st: int, txt: str) -> str:
        if st in (401, 403):
            if "cloudflare" in txt.lower() or "<html" in txt.lower():
                return (f"O LeetCode recusou a chamada (HTTP {st}). Normalmente é sessão expirada: "
                        "reconecte com cookies novos.")
            return f"Sessão do LeetCode inválida ou expirada (HTTP {st}). Reconecte com cookies novos."
        if st == 429:
            return "O LeetCode pediu para esperar (muitas execuções seguidas). Tente de novo em 1 minuto."
        if st == 0:
            return f"Sem conexão com o LeetCode: {txt}"
        return f"LeetCode respondeu HTTP {st}: {re.sub(r'<[^>]+>', ' ', txt)[:300]}"

    # ------------------------------------------------------------ problemas
    @staticmethod
    def slug_de(texto: str) -> str:
        texto = (texto or "").strip()
        m = re.search(r"leetcode\.(?:com|cn)/problems/([a-z0-9-]+)", texto)
        if m:
            return m.group(1)
        return re.sub(r"[^a-z0-9-]", "", texto.lower().replace(" ", "-"))

    def problema(self, slug: str, renovar=False) -> dict:
        arq = self.problemas / f"{slug}.json"
        if arq.exists() and not renovar:
            p = self._ler(arq, None)
            if p:
                return p
        q = self._gql(Q_PROBLEMA, {"titleSlug": slug}, slug)["question"]
        if not q:
            raise RuntimeError(f"Problema “{slug}” não existe no LeetCode.")
        q["_buscado"] = datetime.now().isoformat(timespec="seconds")
        self._gravar(arq, q)
        return q

    def pasta_solucao(self, p: dict) -> Path:
        return self.solucoes / f"{int(p['questionFrontendId']):04d}-{p['titleSlug']}" \
            if str(p.get("questionFrontendId", "")).isdigit() else self.solucoes / p["titleSlug"]

    def _status_local(self, slug: str, hist: list) -> str:
        meus = [h for h in hist if h["slug"] == slug and h.get("tipo") == "envio"]
        if any(h.get("status") == "Accepted" for h in meus):
            return "aceito"
        return "tentado" if meus else "novo"

    def lista(self) -> dict:
        e = self.estado()
        itens = []
        for slug in e["fila"]:
            p = self._ler(self.problemas / f"{slug}.json", {})
            itens.append({"slug": slug, "titulo": p.get("title", slug), "id": p.get("questionFrontendId", ""),
                          "dificuldade": p.get("difficulty", ""), "categoria": p.get("categoryTitle", ""),
                          "tags": [t["name"] for t in p.get("topicTags") or []][:4],
                          "status": self._status_local(slug, e["historico"])})
        s = self.sessao()
        return {"itens": itens, "pasta": str(self.pasta), "sessao": {"conectada": bool(s), "usuario": s.get("_usuario", "")},
                "git": self.git_estado(), "opcoes": e["opcoes"],
                "resolvidos": len({h["slug"] for h in e["historico"] if h.get("status") == "Accepted" and h.get("tipo") == "envio"})}

    def adicionar(self, texto: str) -> dict:
        slug = self.slug_de(texto)
        if not slug:
            raise RuntimeError("Cole o link ou o slug do problema (ex.: two-sum).")
        p = self.problema(slug)
        if p.get("isPaidOnly"):
            raise RuntimeError(f"“{p['title']}” é só para assinantes Premium.")
        e = self.estado()
        if slug not in e["fila"]:
            e["fila"].insert(0, slug)
            self.salvar_estado(e)
        return {"ok": True, "slug": slug, "titulo": p["title"]}

    def remover(self, slug: str) -> dict:
        e = self.estado()
        e["fila"] = [s for s in e["fila"] if s != slug]
        self.salvar_estado(e)
        return {"ok": True}

    def diario(self) -> dict:
        d = self._gql(Q_DIARIO)["activeDailyCodingChallengeQuestion"]
        return self.adicionar(d["question"]["titleSlug"]) | {"data": d["date"]}

    def detalhe(self, slug: str) -> dict:
        p = self.problema(slug)
        pasta = self.pasta_solucao(p)
        rascunhos = {}
        if pasta.exists():
            for f in pasta.glob("solucao.*"):
                rascunhos[f.suffix[1:]] = f.read_text(encoding="utf-8", errors="replace")
        e = self.estado()
        return {"problema": {k: p.get(k) for k in ("questionId", "questionFrontendId", "title", "titleSlug", "content",
                                                     "difficulty", "categoryTitle", "exampleTestcases",
                                                     "sampleTestCase", "metaData", "hints", "topicTags",
                                                     "codeSnippets", "isPaidOnly")},
                "esperados": self.saidas_esperadas(p), "rascunhos": rascunhos,
                "nota": e["notas"].get(slug, ""),
                "historico": [h for h in e["historico"] if h["slug"] == slug][-20:][::-1],
                "pasta": str(pasta)}

    @staticmethod
    def saidas_esperadas(p: dict) -> list[str]:
        bruto = re.sub(r"(?i)<br\s*/?>|</(p|pre|div|li|tr)>", "\n", p.get("content") or "")
        txt = html.unescape(re.sub(r"<[^>]+>", "", bruto))
        return [m.strip() for m in re.findall(r"Output:[ \t]*\n?[ \t]*([^\n]+)", txt)]

    def salvar(self, slug: str, lang: str, codigo: str, nota: str | None = None) -> dict:
        p = self.problema(slug)
        pasta = self.pasta_solucao(p)
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / f"solucao.{EXT.get(lang, 'txt')}").write_text(codigo, encoding="utf-8")
        e = self.estado()
        e["opcoes"]["linguagem"] = lang
        if nota is not None:
            e["notas"][slug] = nota
        self.salvar_estado(e)
        return {"ok": True, "arquivo": str(pasta / f"solucao.{EXT.get(lang, 'txt')}")}

    # ------------------------------------------------------------ executar
    def _casos(self, p: dict, entrada: str) -> list[list[str]]:
        meta = json.loads(p.get("metaData") or "{}")
        n = len(meta.get("params", [])) or 1
        linhas = [l for l in (entrada or "").replace("\r", "").split("\n") if l.strip()]
        return [linhas[i:i + n] for i in range(0, len(linhas) - n + 1, n)]

    def rodar_local(self, slug: str, codigo: str, entrada: str) -> dict:
        p = self.problema(slug)
        meta = json.loads(p.get("metaData") or "{}")
        if meta.get("classname") or "systemdesign" in meta or not meta.get("name"):
            return {"erro": "Problema de “design” (classe com vários métodos): use “Rodar no LeetCode”."}
        casos = self._casos(p, entrada)
        if not casos:
            return {"erro": "Sem casos de teste: preencha a caixa de entrada (um valor por linha, na ordem dos parâmetros)."}
        harness = self.cache / "harness_local.py"
        harness.parent.mkdir(parents=True, exist_ok=True)
        harness.write_text(HARNESS, encoding="utf-8")
        t0 = time.time()
        try:
            r = subprocess.run([sys.executable, "-I", str(harness)], input=json.dumps(
                {"codigo": codigo, "meta": meta, "casos": casos}), capture_output=True, text=True, timeout=15,
                encoding="utf-8", errors="replace", creationflags=NO_WINDOW, cwd=str(self.cache))
        except subprocess.TimeoutExpired:
            return {"erro": "Tempo esgotado (15 s): provável laço infinito ou solução muito lenta."}
        if not r.stdout.strip():
            return {"erro": (r.stderr or "sem saída")[-2000:]}
        d = json.loads(r.stdout.strip().splitlines()[-1])
        if d.get("erro_compilacao"):
            return {"erro": d["erro_compilacao"]}
        esperados = self.saidas_esperadas(p)
        out = []
        for i, (c, res) in enumerate(zip(casos, d["casos"])):
            esp = esperados[i] if i < len(esperados) and len(esperados) == len(casos) else None
            item = {"entrada": c, **res, "esperado": esp}
            if esp is not None and "saida" in res:
                item["confere"] = self._iguais(res["saida"], esp)
            out.append(item)
        return {"local": True, "casos": out, "seg": round(time.time() - t0, 2)}

    @staticmethod
    def _iguais(a: str, b: str):
        def norm(s):
            s = s.strip()
            try:
                return json.loads(s)
            except Exception:  # noqa: BLE001
                return s.strip('"')
        x, y = norm(a), norm(b)
        if x == y:
            return True
        if isinstance(x, list) and isinstance(y, list) and len(x) == len(y):
            try:
                if sorted(map(json.dumps, x)) == sorted(map(json.dumps, y)):
                    return "ordem"  # mesmos elementos em outra ordem (vale se o problema aceita qualquer ordem)
            except Exception:  # noqa: BLE001
                pass
        return False

    def _checar(self, ident, slug: str, limite_s=60) -> dict:
        t0 = time.time()
        while time.time() - t0 < limite_s:
            time.sleep(1.5)
            st, txt = self._req("GET", f"/submissions/detail/{ident}/check/", slug=slug, auth=True)
            if st != 200:
                raise RuntimeError(self._explicar(st, txt))
            d = json.loads(txt)
            if d.get("state") == "SUCCESS":
                return d
        raise RuntimeError("O LeetCode não terminou de avaliar em 60 s. Tente de novo.")

    def rodar_remoto(self, slug: str, lang: str, codigo: str, entrada: str) -> dict:
        p = self.problema(slug)
        st, txt = self._req("POST", f"/problems/{slug}/interpret_solution/",
                            {"lang": lang, "question_id": p["questionId"], "typed_code": codigo,
                             "data_input": entrada}, slug, auth=True)
        if st != 200:
            raise RuntimeError(self._explicar(st, txt))
        d = self._checar(json.loads(txt)["interpret_id"], slug)
        self._registrar(slug, "execucao", lang, d)
        return {"remoto": True, **self._resumo(d)}

    def enviar(self, slug: str, lang: str, codigo: str) -> dict:
        self.salvar(slug, lang, codigo)
        p = self.problema(slug)
        st, txt = self._req("POST", f"/problems/{slug}/submit/",
                            {"lang": lang, "question_id": p["questionId"], "typed_code": codigo}, slug, auth=True)
        if st != 200:
            raise RuntimeError(self._explicar(st, txt))
        sid = json.loads(txt).get("submission_id")
        if not sid:
            raise RuntimeError(f"O LeetCode não aceitou o envio: {txt[:300]}")
        d = self._checar(sid, slug, 90)
        r = {"envio": True, "submission_id": sid, "link": f"{LC}/submissions/detail/{sid}/", **self._resumo(d)}
        self._registrar(slug, "envio", lang, d, sid)
        if r.get("status") == "Accepted" and self.estado()["opcoes"].get("publicar_ao_aceitar"):
            r["github"] = self.publicar(slug, lang, automatico=True)
        return r

    @staticmethod
    def _resumo(d: dict) -> dict:
        campos = ("status_msg", "status_runtime", "runtime_percentile", "status_memory", "memory_percentile",
                  "total_correct", "total_testcases", "compile_error", "full_compile_error", "runtime_error",
                  "full_runtime_error", "last_testcase", "expected_output", "code_output", "std_output",
                  "code_answer", "expected_code_answer", "correct_answer", "std_output_list", "lang")
        r = {k: d.get(k) for k in campos if d.get(k) not in (None, "", [])}
        r["status"] = d.get("status_msg", "")
        return r

    def _registrar(self, slug, tipo, lang, d, sid=None):
        e = self.estado()
        e["historico"].append({"slug": slug, "tipo": tipo, "lang": lang, "quando": datetime.now().isoformat(timespec="seconds"),
                               "status": d.get("status_msg", ""), "runtime": d.get("status_runtime"),
                               "runtime_pct": d.get("runtime_percentile"), "memoria": d.get("status_memory"),
                               "memoria_pct": d.get("memory_percentile"), "id": sid})
        e["historico"] = e["historico"][-2000:]
        self.salvar_estado(e)

    # ------------------------------------------------------------ conta LeetCode
    def conectar(self, sessao: str, csrf: str) -> dict:
        sessao, csrf = (sessao or "").strip(), (csrf or "").strip()
        if not sessao or not csrf:
            raise RuntimeError("Preencha os dois cookies: LEETCODE_SESSION e csrftoken.")
        self._gravar(self.arq_sessao, {"LEETCODE_SESSION": sessao, "csrftoken": csrf})
        try:
            u = self._gql(Q_USUARIO)["userStatus"]
        except Exception as e:  # noqa: BLE001
            self.arq_sessao.unlink(missing_ok=True)
            raise RuntimeError(f"Não consegui confirmar a sessão: {e}") from e
        if not u.get("isSignedIn"):
            self.arq_sessao.unlink(missing_ok=True)
            raise RuntimeError("Os cookies não correspondem a uma sessão ativa. Copie de novo com o LeetCode aberto e logado.")
        self._gravar(self.arq_sessao, {"LEETCODE_SESSION": sessao, "csrftoken": csrf, "_usuario": u["username"],
                                       "_quando": datetime.now().isoformat(timespec="seconds")})
        return {"ok": True, "usuario": u["username"]}

    def desconectar(self) -> dict:
        self.arq_sessao.unlink(missing_ok=True)
        return {"ok": True}

    def opcoes(self, novas: dict) -> dict:
        e = self.estado()
        e["opcoes"].update({k: v for k, v in novas.items() if k in ("publicar_ao_aceitar", "linguagem")})
        self.salvar_estado(e)
        return {"ok": True, "opcoes": e["opcoes"]}

    # ------------------------------------------------------------ GitHub (git local)
    def _git(self, *args, timeout=90):
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        r = subprocess.run(["git", *args], cwd=str(self.pasta), capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace", creationflags=NO_WINDOW, env=env)
        return r.returncode, (r.stdout + r.stderr).strip()

    def git_estado(self) -> dict:
        if not shutil.which("git"):
            return {"git": False, "msg": "Git não instalado (winget install Git.Git)."}
        if not (self.pasta / ".git").exists():
            return {"git": True, "repo": False, "msg": "Repositório ainda não configurado."}
        c, remoto = self._git("remote", "get-url", "origin", timeout=10)
        _, nome = self._git("config", "user.name", timeout=10)
        _, email = self._git("config", "user.email", timeout=10)
        tem_remoto = c == 0 and bool(remoto)
        return {"git": True, "repo": True, "remoto": remoto if tem_remoto else "", "identidade": bool(nome and email),
                "nome": nome, "email": email,
                "msg": "pronto" if tem_remoto and nome and email else "falta o endereço do GitHub ou nome/e-mail do git"}

    def git_configurar(self, url: str, nome: str = "", email: str = "") -> dict:
        if not shutil.which("git"):
            raise RuntimeError("Git não instalado. Instale com: winget install Git.Git")
        self.pasta.mkdir(parents=True, exist_ok=True)
        if not (self.pasta / ".git").exists():
            c, out = self._git("init", "-b", "main")
            if c:
                raise RuntimeError(out)
        gi = self.pasta / ".gitignore"
        regras = [".cache/", ".claude/", "CLAUDE.md", "__pycache__/", "*.tmp"]
        atual = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
        gi.write_text("\n".join(atual + [r for r in regras if r not in atual]) + "\n", encoding="utf-8")
        if nome:
            self._git("config", "user.name", nome)
        if email:
            self._git("config", "user.email", email)
        url = (url or "").strip()
        if url:
            if not re.match(r"^(https://github\.com/[\w.-]+/[\w.-]+?(\.git)?|git@github\.com:[\w.-]+/[\w.-]+?(\.git)?)$", url):
                raise RuntimeError("Endereço inválido. Use algo como https://github.com/seu-usuario/leetcode.git")
            c, _ = self._git("remote", "get-url", "origin", timeout=10)
            self._git("remote", "set-url" if c == 0 else "add", "origin", url)
        self._readme_geral()
        return {"ok": True, **self.git_estado()}

    def _readme_geral(self) -> None:
        e = self.estado()
        aceitos = {}
        for h in e["historico"]:
            if h.get("status") == "Accepted" and h.get("tipo") == "envio":
                aceitos[h["slug"]] = h
        linhas = ["# LeetCode", "", "Minhas soluções do LeetCode, publicadas pelo Painel OmniRoute.", "",
                  f"Resolvidos: **{len(aceitos)}**", "", "| # | Problema | Dificuldade | Linguagem | Tempo | Data |",
                  "|---|---|---|---|---|---|"]
        for slug, h in sorted(aceitos.items(), key=lambda kv: kv[1]["quando"], reverse=True):
            p = self._ler(self.problemas / f"{slug}.json", {})
            pasta = self.pasta_solucao(p).name if p else slug
            linhas.append(f"| {p.get('questionFrontendId', '')} | [{p.get('title', slug)}](solucoes/{pasta}) | "
                          f"{p.get('difficulty', '')} | {h['lang']} | {h.get('runtime') or ''} | {h['quando'][:10]} |")
        (self.pasta / "README.md").write_text("\n".join(linhas) + "\n", encoding="utf-8")

    def _readme_problema(self, p: dict, lang: str) -> None:
        e = self.estado()
        ult = next((h for h in reversed(e["historico"]) if h["slug"] == p["titleSlug"] and h.get("status") == "Accepted"
                    and h.get("tipo") == "envio"), None)
        tags = ", ".join(t["name"] for t in p.get("topicTags") or [])
        txt = [f"# {p['questionFrontendId']}. {p['title']}", "",
               f"- Problema: {LC}/problems/{p['titleSlug']}/",
               f"- Dificuldade: {p.get('difficulty', '')}", f"- Tópicos: {tags}", f"- Linguagem: {lang}"]
        if ult:
            txt += [f"- Resultado: Accepted, {ult.get('runtime') or '?'} (melhor que {round(ult.get('runtime_pct') or 0, 1)}%), "
                    f"{ult.get('memoria') or '?'} de memória", f"- Data: {ult['quando'][:10]}"]
        nota = e["notas"].get(p["titleSlug"], "").strip()
        if nota:
            txt += ["", "## Anotações", "", nota]
        (self.pasta_solucao(p) / "README.md").write_text("\n".join(txt) + "\n", encoding="utf-8")

    def publicar(self, slug: str, lang: str | None = None, automatico=False) -> dict:
        g = self.git_estado()
        if not g.get("repo") or not g.get("remoto") or not g.get("identidade"):
            msg = "Configure o GitHub na aba LeetCode (endereço do repositório e nome/e-mail do git)."
            if automatico:
                return {"ok": False, "msg": msg}
            raise RuntimeError(msg)
        p = self.problema(slug)
        pasta = self.pasta_solucao(p)
        if not pasta.exists() or not list(pasta.glob("solucao.*")):
            raise RuntimeError("Ainda não há solução salva para esse problema.")
        lang = lang or self.estado()["opcoes"].get("linguagem", "python3")
        self._readme_problema(p, lang)
        self._readme_geral()
        rel = pasta.relative_to(self.pasta).as_posix()
        self._git("add", "--", rel, "README.md", ".gitignore")
        c, out = self._git("commit", "-m", f"{p['questionFrontendId']}. {p['title']} ({lang})")
        if c and "nothing to commit" not in out and "nada a submeter" not in out:
            return {"ok": False, "msg": f"git commit falhou: {out[-400:]}"}
        c, out = self._git("push", "-u", "origin", "HEAD:main", timeout=180)
        if c:
            dica = (" Faça o primeiro envio pelo terminal (git push) para o Git pedir o login do GitHub."
                    if re.search(r"auth|credential|403|denied|terminal prompts", out, re.I) else "")
            return {"ok": False, "msg": f"git push falhou: {out[-400:]}{dica}"}
        url = g["remoto"].removesuffix(".git").replace("git@github.com:", "https://github.com/")
        return {"ok": True, "msg": "publicado", "link": f"{url}/tree/main/{rel}"}

    # ------------------------------------------------------------ IA (OmniRoute)
    def _texto(self, p: dict) -> str:
        t = html.unescape(re.sub(r"<[^>]+>", "", p.get("content") or ""))
        return re.sub(r"\n{3,}", "\n\n", t).strip()[:6000]

    def ia(self, slug: str, tipo: str, lang: str = "", codigo: str = "", resultado: str = "", nivel: int = 1) -> dict:
        p = self.problema(slug)
        base = f"Problema do LeetCode: {p['title']} ({p['difficulty']}).\nEnunciado:\n{self._texto(p)}\n\n"
        cod = f"Meu código atual ({lang}):\n```\n{codigo[:8000]}\n```\n\n" if codigo.strip() else "Ainda não escrevi código.\n\n"
        if tipo == "dica":
            combo = "code/rapido"
            pedido = (f"Estou praticando para entrevistas. Dê UMA dica curta de nível {nivel} de 3 "
                      "(1 = só a direção, 2 = a técnica/estrutura de dados, 3 = o passo-chave do algoritmo). "
                      f"NÃO escreva a solução nem código completo. Responda em {self.perfil.get('idioma', 'português')}, em no máximo 4 linhas. "
                      "Se o meu código tiver um erro de lógica, aponte só onde olhar.")
        elif tipo == "erro":
            combo = "code/rapido"
            pedido = (f"O LeetCode devolveu isto ao testar meu código:\n{resultado[:3000]}\n\n"
                      f"Explique em {self.perfil.get('idioma', 'português')}, em até 6 linhas, por que falhou e onde corrigir, "
                      "sem reescrever a solução inteira.")
        else:  # revisao
            combo = "code/principal"
            pedido = (f"Minha solução foi aceita. Faça uma revisão de entrevista em {self.perfil.get('idioma', 'português')}: complexidade de tempo e "
                      "espaço, se existe abordagem melhor (só descreva), legibilidade e nomes, e 2 perguntas de follow-up "
                      "que um entrevistador faria. Seja direto, use tópicos curtos.")
        ok, texto, modelo = self.chat(combo, base + cod + pedido)
        if not ok:
            raise RuntimeError(f"OmniRoute ({combo}) não respondeu: {texto[:300]}")
        return {"texto": texto, "modelo": modelo, "combo": combo}

    def sugerir(self, quantidade: int = 3) -> dict:
        e = self.estado()
        feitos = set(e["fila"]) | {h["slug"] for h in e["historico"]}
        obj = self.objetivos.read_text(encoding="utf-8", errors="replace")[:1500] if self.objetivos.exists() else ""
        objetivo = self.perfil.get("objetivo", "praticar para entrevistas de programação")
        area = self.perfil.get("area", "desenvolvimento de software")
        pedido = (f"Sugira problemas GRATUITOS (não Premium) do LeetCode para quem quer {objetivo} (área: {area}). "
                  "Mistura: 1 de SQL (categoria Database), 1 Easy e 1 Medium de algoritmos "
                  "(arrays, hash map, strings, dois ponteiros, janela deslizante, pilha, BFS/DFS, heap, intervalos). "
                  f"Não repita estes: {', '.join(sorted(feitos)) or 'nenhum'}.\n"
                  + (f"Objetivos desta semana:\n{obj}\n" if obj else "")
                  + 'Responda SÓ com JSON: {"slugs": ["slug-1", "slug-2", ...]} com 6 slugs reais em ordem de prioridade.')
        ok, texto, _ = self.chat("geral/generalista", pedido)
        if not ok:
            raise RuntimeError(f"OmniRoute não respondeu: {texto[:300]}")
        m = re.search(r"\{.*\}", texto, re.S)
        candidatos = json.loads(m.group(0)).get("slugs", []) if m else re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)+", texto)
        adicionados, ignorados = [], []
        for c in candidatos:
            if len(adicionados) >= quantidade:
                break
            slug = self.slug_de(c)
            if not slug or slug in feitos:
                continue
            try:
                r = self.adicionar(slug)
                adicionados.append(r["titulo"])
                feitos.add(slug)
            except Exception as ex:  # noqa: BLE001  (slug inventado ou Premium)
                ignorados.append(f"{slug}: {str(ex)[:80]}")
        return {"ok": bool(adicionados), "adicionados": adicionados, "ignorados": ignorados}

    # ------------------------------------------------------------ rotas
    def rota(self, metodo: str, caminho: str, q: dict, b: dict):
        """Devolve (objeto, status) ou None se a rota não for da aba LeetCode."""
        if not caminho.startswith("/api/leetcode/"):
            return None
        r = caminho[len("/api/leetcode/"):]
        try:
            if metodo == "GET":
                if r == "lista":
                    return self.lista(), 200
                if r == "problema":
                    return self.detalhe(q["slug"]), 200
            elif metodo == "POST":
                acoes = {
                    "adicionar": lambda: self.adicionar(b.get("texto", "")),
                    "remover": lambda: self.remover(b["slug"]),
                    "diario": self.diario,
                    "sugerir": lambda: self.sugerir(int(b.get("quantidade", 3))),
                    "salvar": lambda: self.salvar(b["slug"], b["lang"], b.get("codigo", ""), b.get("nota")),
                    "rodar-local": lambda: self.rodar_local(b["slug"], b.get("codigo", ""), b.get("entrada", "")),
                    "rodar": lambda: self.rodar_remoto(b["slug"], b["lang"], b.get("codigo", ""), b.get("entrada", "")),
                    "enviar": lambda: self.enviar(b["slug"], b["lang"], b.get("codigo", "")),
                    "publicar": lambda: self.publicar(b["slug"], b.get("lang")),
                    "ia": lambda: self.ia(b["slug"], b.get("tipo", "dica"), b.get("lang", ""), b.get("codigo", ""),
                                          b.get("resultado", ""), int(b.get("nivel", 1))),
                    "conectar": lambda: self.conectar(b.get("LEETCODE_SESSION", ""), b.get("csrftoken", "")),
                    "desconectar": self.desconectar,
                    "opcoes": lambda: self.opcoes(b),
                    "git": lambda: self.git_configurar(b.get("url", ""), b.get("nome", ""), b.get("email", "")),
                    "atualizar": lambda: {"ok": True, "titulo": self.problema(b["slug"], renovar=True)["title"]},
                }
                if r in acoes:
                    return acoes[r](), 200
            return {"erro": "rota desconhecida"}, 404
        except SemSessao as e:
            return {"erro": str(e), "sem_sessao": True}, 401
        except KeyError as e:
            return {"erro": f"faltou o campo {e}"}, 400
        except Exception as e:  # noqa: BLE001
            return {"erro": str(e)}, 400
