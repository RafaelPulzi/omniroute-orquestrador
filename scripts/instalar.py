"""Primeira configuração do orquestrador.

Uso:
    python scripts/instalar.py                    # interativo
    python scripts/instalar.py --chave sk-...     # sem perguntas (a chave vai só para o .env local)
    python scripts/instalar.py --sem-sessoes      # não importa as sessões no OmniRoute

O que faz:
  1. cria config.json, .env e objetivos-semana.md a partir dos exemplos (se ainda não existirem)
  2. cria as pastas do workspace
  3. confere se o OmniRoute está no ar (e liga, se puder)
  4. importa as 16 sessões (só as que faltam; use sessoes/importar.py --atualizar para sobrescrever)
  5. faz um teste rápido de chamada
"""
from __future__ import annotations

import argparse
import getpass
import os
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def copiar_exemplo(exemplo: str, destino: str) -> bool:
    d = RAIZ / destino
    if d.exists():
        print(f"  = {destino} já existe (mantido)")
        return False
    shutil.copy(RAIZ / exemplo, d)
    print(f"  + {destino} criado a partir de {exemplo}")
    return True


def gravar_chave(chave: str) -> None:
    env = RAIZ / ".env"
    linhas = env.read_text(encoding="utf-8").splitlines()
    linhas = [f"OMNIROUTE_API_KEY={chave}" if l.startswith("OMNIROUTE_API_KEY=") else l for l in linhas]
    env.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    os.environ["OMNIROUTE_API_KEY"] = chave


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--chave", help="chave do OmniRoute (Dashboard → Endpoints)")
    ap.add_argument("--sem-sessoes", action="store_true")
    a = ap.parse_args()

    if sys.version_info < (3, 10):
        sys.exit("Precisa do Python 3.10 ou mais novo.")
    print("1) Arquivos pessoais (ficam fora do Git)")
    copiar_exemplo("config.exemplo.json", "config.json")
    copiar_exemplo(".env.example", ".env")
    copiar_exemplo("objetivos-semana.exemplo.md", "objetivos-semana.md")

    sys.path.insert(0, str(RAIZ))
    import comum  # noqa: PLC0415  (depois de criar o .env)

    if a.chave:
        gravar_chave(a.chave.strip())
    elif not comum.chave_api():
        print("\n   Abra o Dashboard do OmniRoute (http://localhost:20128) → Endpoints e copie a chave.")
        chave = getpass.getpass("   Cole a chave aqui (não aparece na tela; Enter para pular): ").strip()
        if chave:
            gravar_chave(chave)

    print("\n2) Pastas do workspace")
    comum.criar_pastas()
    print(f"   {comum.WS}")

    print("\n3) OmniRoute")
    if not shutil.which("omniroute") and not Path(comum.omniroute_exe()).exists():
        print("   ! comando `omniroute` não encontrado. Instale com: npm install -g omniroute   (Node 22+)")
    if comum.garantir_omniroute(180):
        print(f"   OmniRoute respondendo em {comum.BASE}")
    else:
        print(f"   ! OmniRoute não respondeu em {comum.BASE}. Rode `omniroute`, conecte provedores no Dashboard e repita.")
        return

    if not a.sem_sessoes:
        print("\n4) Sessões (combos)")
        subprocess.run([sys.executable, str(RAIZ / "sessoes" / "importar.py"), "--filtrar"], check=False)

    print("\n5) Teste rápido")
    if comum.chave_api():
        ok, txt, modelo = comum.chat("code/rapido", "Quanto é 17*23? Responda só o número.", timeout=120)
        print(f"   code/rapido -> {'OK' if ok else 'FALHOU'}: {txt[:120]} {('(' + modelo + ')') if modelo else ''}")
    else:
        print("   pulado: sem chave no .env")

    print("\nPronto. Próximos passos:")
    print("  - Painel:        python painel/painel.py")
    print("  - Agendamentos:  python scripts/agendar.py --instalar")
    print("  - Teste completo: python painel/testar_tudo.py --rapido")
    print("  - Personalizar:  edite config.json, agendador/prompts/*.md e sessoes/combos.json (ou use o painel)")


if __name__ == "__main__":
    main()
