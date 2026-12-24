"""Agenda as rotinas diárias nos horários do config.json ("jobs" → "horario").

Uso:
    python scripts/agendar.py --mostrar     # só mostra o que seria agendado
    python scripts/agendar.py --instalar    # Windows: Agendador de Tarefas (OmniRoute-<rotina>); Linux/macOS: crontab
    python scripts/agendar.py --remover     # remove os agendamentos criados por este script

Rotinas com "ativo": false não são agendadas. Rode de novo depois de mudar horários.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
import comum  # noqa: E402

MARCA = "# omniroute-orquestrador:"
SCRIPT = RAIZ / "agendador" / "omni_diario.py"


def rotinas() -> list[tuple[str, str]]:
    out = []
    for nome, cfg in comum.CFG["jobs"].items():
        if nome.startswith("_") or not isinstance(cfg, dict) or not cfg.get("horario"):
            continue
        if nome == "personalizados":
            ativo = any(j.get("ativo") for j in comum.CFG.get("jobs_personalizados", []))
        else:
            ativo = cfg.get("ativo", True)
        if ativo:
            out.append((nome, cfg["horario"]))
    return out


def windows(instalar: bool) -> None:
    py = comum.PYTHONW
    r = subprocess.run(["schtasks", "/Query", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace")
    for linha in r.stdout.splitlines():
        nome = linha.split(",")[0].strip('"').lstrip("\\")
        if nome.startswith("OmniRoute-"):
            subprocess.run(["schtasks", "/Delete", "/TN", nome, "/F"], capture_output=True)
            print(f"  - removida {nome}")
    if not instalar:
        return
    for nome, hora in rotinas():
        tr = f'"{py}" "{SCRIPT}" {nome}'
        r = subprocess.run(["schtasks", "/Create", "/TN", f"OmniRoute-{nome}", "/TR", tr, "/SC", "DAILY",
                            "/ST", hora, "/F"], capture_output=True, text=True, errors="replace")
        print(f"  {'+' if r.returncode == 0 else 'X'} OmniRoute-{nome} às {hora} {r.stderr.strip()}")
    print("\nDica: no Agendador de Tarefas, marque 'Executar o mais cedo possível após uma inicialização agendada ser perdida'.")


def cron(instalar: bool) -> None:
    atual = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
    linhas = [l for l in atual.splitlines() if MARCA not in l]
    if instalar:
        for nome, hora in rotinas():
            h, m = hora.split(":")
            linhas.append(f"{int(m)} {int(h)} * * * cd '{RAIZ}' && '{sys.executable}' '{SCRIPT}' {nome} "
                          f">> '{comum.EST / 'cron.log'}' 2>&1 {MARCA}{nome}")
            print(f"  + {nome} às {hora}")
    subprocess.run(["crontab", "-"], input="\n".join(linhas) + "\n", text=True, check=True)
    print("crontab atualizado.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--mostrar", action="store_true")
    g.add_argument("--instalar", action="store_true")
    g.add_argument("--remover", action="store_true")
    a = ap.parse_args()
    comum.criar_pastas()
    if a.mostrar:
        for nome, hora in rotinas():
            print(f"  {hora}  {nome}")
        return
    if comum.WINDOWS:
        windows(a.instalar)
    else:
        cron(a.instalar)


if __name__ == "__main__":
    main()
