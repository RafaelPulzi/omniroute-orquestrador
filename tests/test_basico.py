"""Testes rápidos (sem rede, sem OmniRoute): python -m unittest discover -s tests"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
os.environ.setdefault("ORQ_WORKSPACE", tempfile.mkdtemp(prefix="orq-ws-"))
sys.path[:0] = [str(RAIZ), str(RAIZ / "painel"), str(RAIZ / "agendador")]

import comum  # noqa: E402


class TestConfig(unittest.TestCase):
    def test_exemplo_valido(self):
        cfg = json.loads((RAIZ / "config.exemplo.json").read_text(encoding="utf-8"))
        for chave in ("omniroute", "painel", "pastas", "perfil", "jobs", "limites_dia", "saude"):
            self.assertIn(chave, cfg)

    def test_mescla_mantem_chaves_novas(self):
        self.assertEqual(comum._mesclar({"a": 1, "b": {"c": 2, "d": 3}}, {"b": {"c": 9}}), {"a": 1, "b": {"c": 9, "d": 3}})

    def test_limites_cobrem_sessoes(self):
        nomes = {c["name"] for c in json.loads((RAIZ / "sessoes" / "combos.json").read_text(encoding="utf-8"))["combos"]}
        self.assertTrue(nomes <= set(comum.CFG["limites_dia"]), nomes - set(comum.CFG["limites_dia"]))


class TestSessoes(unittest.TestCase):
    def setUp(self):
        self.combos = json.loads((RAIZ / "sessoes" / "combos.json").read_text(encoding="utf-8"))["combos"]

    def test_nomes_unicos_e_modelos(self):
        nomes = [c["name"] for c in self.combos]
        self.assertEqual(len(nomes), len(set(nomes)))
        for c in self.combos:
            self.assertTrue(c["models"], c["name"])
            for m in c["models"]:
                self.assertTrue(m.get("model") and m.get("providerId"), (c["name"], m))

    def test_pipeline_tem_prompt_em_cada_passo(self):
        for c in self.combos:
            if c["strategy"] == "pipeline":
                self.assertTrue(all(m.get("prompt") for m in c["models"]), c["name"])

    def test_fusion_sem_juiz_nulo(self):
        for c in self.combos:
            if c["strategy"] == "fusion":
                self.assertIsNot(c.get("config", {}).get("judgeModel", "x"), None)


class TestPrompts(unittest.TestCase):
    def test_variaveis_preenchidas(self):
        sys.argv = ["omni_diario.py", "lote"]
        import omni_diario as o  # noqa: PLC0415
        conhecidas = {"TEMA", "AULA_ONTEM", "RESPOSTA_ONTEM", "OBJETIVOS", "RECENTES", "PR", "RELATORIOS", "USO",
                      "RESUMOS", "REFS", "IDEIAS", "POSTS", "REPO", "CAMINHO", "ARQUIVOS"}
        for arq in sorted((RAIZ / "agendador" / "prompts").glob("*.md")):
            texto = o.prompt(arq.stem, **{k: "x" for k in conhecidas})
            self.assertEqual(re.findall(r"\{\{\w+\}\}", texto), [], arq.name)


class TestLeetCodeLocal(unittest.TestCase):
    def test_rodar_local(self):
        from leetcode import LeetCode  # noqa: PLC0415
        pasta = Path(tempfile.mkdtemp())
        lc = LeetCode(pasta, pasta / "obj.md", lambda *a: (False, "", ""), {"idioma": "português"})
        (pasta / ".cache" / "problemas").mkdir(parents=True)
        (pasta / ".cache" / "problemas" / "two-sum.json").write_text(json.dumps({
            "questionId": "1", "questionFrontendId": "1", "title": "Two Sum", "titleSlug": "two-sum",
            "content": "<pre><strong>Output:</strong> [0,1]</pre>",
            "metaData": json.dumps({"name": "twoSum", "params": [{"name": "nums", "type": "integer[]"},
                                                                  {"name": "target", "type": "integer"}],
                                    "return": {"type": "integer[]"}})}), encoding="utf-8")
        codigo = ("class Solution:\n    def twoSum(self, nums, target):\n        d = {}\n"
                  "        for i, x in enumerate(nums):\n            if target - x in d: return [d[target - x], i]\n"
                  "            d[x] = i\n")
        r = lc.rodar_local("two-sum", codigo, "[2,7,11,15]\n9")
        self.assertEqual(r["casos"][0]["saida"], "[0, 1]")
        self.assertIs(r["casos"][0]["confere"], True)


class TestPainel(unittest.TestCase):
    def test_permissoes_de_escrita(self):
        import painel  # noqa: PLC0415
        self.assertTrue(painel.pode_gravar(painel.caminho_escrita("config.json")))
        self.assertTrue(painel.pode_gravar(painel.caminho_escrita("agendador/prompts/dev-puzzle.md")))
        self.assertFalse(painel.pode_gravar(painel.caminho_escrita("../../etc/passwd")))
        self.assertFalse(painel.pode_gravar(painel.caminho_escrita("agendador/omni_diario.py")))


class TestSemSegredos(unittest.TestCase):
    def test_nenhuma_chave_no_repositorio(self):
        padrao = re.compile(r"sk-[A-Za-z0-9]{8,}|ghp_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|gsk_[A-Za-z0-9]{20,}|nvapi-[A-Za-z0-9_-]{20,}")
        ignorar = {"cm-bundle.js", "marked.min.js"}
        for p in RAIZ.rglob("*"):
            if p.is_file() and ".git" not in p.parts and "workspace" not in p.parts and p.name not in ignorar \
                    and p.name not in (".env", "config.json") and p.suffix in {".py", ".md", ".json", ".toml", ".yml", ".sh", ".cmd", ".html", ".mjs", ".env", ".example", ""}:
                achou = padrao.findall(p.read_text(encoding="utf-8", errors="ignore"))
                self.assertEqual(achou, [], str(p))


if __name__ == "__main__":
    unittest.main()
