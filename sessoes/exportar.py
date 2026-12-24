"""Salva as sessões do seu OmniRoute de volta no sessoes/combos.json (para versionar suas mudanças).

Uso:
    python sessoes/exportar.py                 # todas as sessões
    python sessoes/exportar.py --prefixo conteudo/ code/
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import comum  # noqa: E402

ARQ = Path(__file__).with_name("combos.json")
CAMPOS = ("name", "displayName", "description", "strategy", "config", "system_message")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefixo", nargs="*", help="só sessões cujo nome começa com estes prefixos")
    a = ap.parse_args()
    st, txt = comum.gestao("GET", "/api/combos")
    if st != 200:
        sys.exit(f"API de gestão recusou ({st}): {txt[:300]}")
    saida = []
    for c in json.loads(txt).get("combos", []):
        if c.get("isHidden") or (a.prefixo and not c["name"].startswith(tuple(a.prefixo))):
            continue
        n = {k: c[k] for k in CAMPOS if c.get(k) not in (None, "")}
        n["config"] = c.get("config") or {}
        n["models"] = [{k: m[k] for k in ("kind", "providerId", "provider", "comboName", "model", "label", "prompt", "weight")
                        if m.get(k) not in (None, "")} for m in c.get("models", [])]
        saida.append(n)
    atual = json.loads(ARQ.read_text(encoding="utf-8")) if ARQ.exists() else {}
    if a.prefixo:  # mantém no arquivo as sessões que não foram exportadas agora
        novos = {c["name"] for c in saida}
        saida = [c for c in atual.get("combos", []) if c["name"] not in novos] + saida
    atual["combos"] = saida
    ARQ.write_text(json.dumps(atual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(saida)} sessões salvas em {ARQ}")


if __name__ == "__main__":
    main()
