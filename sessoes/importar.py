"""Cria (ou atualiza) as sessões do sessoes/combos.json no seu OmniRoute.

Uso:
    python sessoes/importar.py                # cria as que faltam, não mexe nas que já existem
    python sessoes/importar.py --atualizar    # também sobrescreve as que já existem (faz backup antes)
    python sessoes/importar.py --filtrar      # tira dos combos os provedores que você não conectou
    python sessoes/importar.py --so code/rapido geral/generalista
    python sessoes/importar.py --simular      # só mostra o que faria

Usa a API de gestão do OmniRoute com o token local da CLI (mesma máquina, sem senha).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import comum  # noqa: E402

ARQ = Path(__file__).with_name("combos.json")
BACKUPS = Path(__file__).with_name("backups")


def provedores_conectados() -> set[str]:
    st, txt = comum.gestao("GET", "/api/providers")
    if st != 200:
        return set()
    d = json.loads(txt)
    lista = d.get("connections") or d.get("providers") or (d if isinstance(d, list) else [])
    ativos = set()
    for p in lista:
        if isinstance(p, dict) and p.get("isActive", True):
            for chave in ("provider", "providerId", "id", "type"):
                if p.get(chave):
                    ativos.add(str(p[chave]))
    return ativos


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--atualizar", action="store_true", help="sobrescreve sessões que já existem")
    ap.add_argument("--filtrar", action="store_true", help="remove modelos de provedores não conectados")
    ap.add_argument("--so", nargs="*", help="só estas sessões")
    ap.add_argument("--simular", action="store_true")
    a = ap.parse_args()

    if not comum.garantir_omniroute(120):
        sys.exit(f"OmniRoute não está respondendo em {comum.BASE}. Ligue com `omniroute` e tente de novo.")
    st, txt = comum.gestao("GET", "/api/combos")
    if st != 200:
        sys.exit(f"API de gestão recusou ({st}): {txt[:300]}\n"
                 "Dica: rode este script na mesma máquina do OmniRoute, ou defina OMNIROUTE_MANAGE_TOKEN no .env.")
    existentes = {c["name"]: c for c in json.loads(txt).get("combos", [])}
    if a.atualizar and not a.simular:
        BACKUPS.mkdir(exist_ok=True)
        bk = BACKUPS / f"antes-de-importar-{datetime.now():%Y%m%d-%H%M%S}.json"
        bk.write_text(txt, encoding="utf-8")
        print(f"Backup das sessões atuais: {bk}")

    conectados = provedores_conectados() if a.filtrar else set()
    if a.filtrar:
        print("Provedores conectados:", ", ".join(sorted(conectados)) or "(não consegui listar; nada será filtrado)")

    combos = json.loads(ARQ.read_text(encoding="utf-8"))["combos"]
    criadas = atualizadas = puladas = 0
    for c in combos:
        if a.so and c["name"] not in a.so:
            continue
        corpo = {k: v for k, v in c.items() if not k.startswith("_")}
        if a.filtrar and conectados:
            ok = [m for m in corpo["models"] if m.get("kind") != "model" or m.get("providerId") in conectados]
            if corpo.get("strategy") == "pipeline" and ok:
                # num pipeline cada passo tem o seu prompt: troca só o modelo do passo, sem remover o passo
                substituto = next(m for m in ok if m.get("kind") == "model")
                ms = [m if m in ok else {**m, "providerId": substituto["providerId"], "model": substituto["model"]}
                      for m in corpo["models"]]
                trocados = sum(1 for m in corpo["models"] if m not in ok)
                if trocados:
                    print(f"  - {c['name']}: {trocados} passo(s) trocado(s) para {substituto['model']} (provedor não conectado)")
                corpo["models"] = ms
                ok = ms
            ms = ok
            if not ms:
                print(f"  ! {c['name']}: nenhum provedor desta sessão está conectado; pulada")
                puladas += 1
                continue
            if len(ms) < len(corpo["models"]):
                print(f"  - {c['name']}: {len(corpo['models']) - len(ms)} modelo(s) removido(s) (provedor não conectado)")
            corpo["models"] = ms
        if c["name"] in existentes:
            if not a.atualizar:
                print(f"  = {c['name']} (já existe; use --atualizar para sobrescrever)")
                puladas += 1
                continue
            if a.simular:
                print(f"  ~ {c['name']} (seria atualizada)")
                continue
            st, txt = comum.gestao("PUT", f"/api/combos/{existentes[c['name']]['id']}", corpo)
            ok = st == 200
            atualizadas += ok
            print(f"  {'~' if ok else 'X'} {c['name']} {'atualizada' if ok else f'ERRO {st}: {txt[:200]}'}")
        else:
            if a.simular:
                print(f"  + {c['name']} (seria criada)")
                continue
            st, txt = comum.gestao("POST", "/api/combos", corpo)
            ok = st in (200, 201)
            criadas += ok
            print(f"  {'+' if ok else 'X'} {c['name']} {'criada' if ok else f'ERRO {st}: {txt[:200]}'}")
    print(f"\nCriadas: {criadas} · atualizadas: {atualizadas} · puladas: {puladas}")


if __name__ == "__main__":
    main()
