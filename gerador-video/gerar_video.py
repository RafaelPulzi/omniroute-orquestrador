"""
Gerador de vídeos verticais curtos (roteiro, imagens, narração e legenda) usando as sessões do OmniRoute.

Comandos:
  python gerar_video.py referencias --tema "recomeços"      # busca oficial no Threads + curadoria
  python gerar_video.py video --ideia "vizinha que rega as plantas de todo o prédio"
  python gerar_video.py video --roteiro ../workspace/conteudo/fila/2026-01-01/4-roteiro.json  # roteiro pronto
  python gerar_video.py video --ideia "..." --clipes ~/Videos/clipes  # usa trechos dos SEUS vídeos
  python gerar_video.py video --offline                      # teste sem internet nem OmniRoute
  python gerar_video.py publicar --pasta saida/2026-11-07_1930 --video-url https://...

Requisitos: Python 3.11+, ffmpeg no PATH, `pip install requests pillow edge-tts`.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import textwrap
import time
import tomllib
from datetime import datetime
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

AQUI = Path(__file__).resolve().parent
try:  # usa o .env da raiz do projeto, se existir
    sys.path.insert(0, str(AQUI.parent))
    import comum  # noqa: F401,E402  (carrega .env para os.environ)
except Exception:  # noqa: BLE001
    pass
W, H, FPS = 1080, 1920, 30
EXT_VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
EXT_IMG = {".jpg", ".jpeg", ".png", ".webp"}
EXT_AUDIO = {".mp3", ".wav", ".m4a", ".ogg"}


# ---------------------------------------------------------------- configuração
def carregar_config() -> dict:
    caminho = AQUI / "config.toml"
    if not caminho.exists():
        sys.exit(f"Não achei {caminho}. Copie config.exemplo.toml para config.toml e preencha.")
    with caminho.open("rb") as f:
        cfg = tomllib.load(f)
    cfg["omniroute"]["chave"] = os.environ.get(cfg["omniroute"].get("variavel_chave", "OMNIROUTE_API_KEY"), "")
    saida = Path(os.path.expanduser(cfg["video"].get("pasta_saida") or "saida"))
    cfg["video"]["pasta_saida"] = str(saida if saida.is_absolute() else AQUI / saida)
    cfg.setdefault("threads", {})["token"] = os.environ.get(
        cfg["threads"].get("variavel_token", "THREADS_TOKEN"), "")
    return cfg


def rodar(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"Falhou: {' '.join(cmd[:4])}...\n{r.stderr[-1500:]}")


def duracao_midia(caminho: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(caminho)], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


# ---------------------------------------------------------------- OmniRoute
class OmniRoute:
    def __init__(self, cfg: dict):
        self.base = cfg["omniroute"]["base_url"].rstrip("/")
        self.headers = {"Authorization": f"Bearer {cfg['omniroute']['chave']}"}
        if not cfg["omniroute"]["chave"]:
            sys.exit("Defina OMNIROUTE_API_KEY no .env da raiz do projeto (ou como variável de ambiente).")

    def chat(self, modelo: str, prompt: str, timeout: int = 600) -> str:
        r = requests.post(f"{self.base}/v1/chat/completions", headers=self.headers, timeout=timeout,
                          json={"model": modelo, "stream": False,
                                "messages": [{"role": "user", "content": prompt}]})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]

    # A rota de imagens do OmniRoute não aceita combos ("midia/imagem"): só provedor/modelo.
    # Por isso tentamos os modelos da sessão midia/imagem um por um.
    MODELOS_IMAGEM = ["pollinations/flux", "gemini/gemini-3.1-flash-image-preview"]

    def imagem(self, modelo, prompt: str, destino: Path) -> bool:
        modelos = modelo if isinstance(modelo, list) else ([modelo] if "/" in modelo and modelo != "midia/imagem" else [])
        for m in modelos or self.MODELOS_IMAGEM:
            if self._imagem(m, prompt, destino):
                return True
        return False

    def _imagem(self, modelo: str, prompt: str, destino: Path) -> bool:
        try:
            r = requests.post(f"{self.base}/v1/images/generations", headers=self.headers, timeout=240,
                              json={"model": modelo, "prompt": prompt, "n": 1, "size": "1024x1792",
                                    "response_format": "b64_json"})
            r.raise_for_status()
            item = r.json()["data"][0]
            if item.get("b64_json"):
                import base64
                destino.write_bytes(base64.b64decode(item["b64_json"]))
            elif item.get("url"):
                destino.write_bytes(requests.get(item["url"], timeout=120).content)
            else:
                return False
            Image.open(destino).verify()
            return True
        except Exception as e:  # noqa: BLE001 - qualquer falha cai no plano B
            print(f"    imagem falhou em {modelo} ({e.__class__.__name__}); tentando o próximo")
            return False

    def fala(self, modelo: str, voz: str, texto: str, destino: Path) -> None:
        r = requests.post(f"{self.base}/v1/audio/speech", headers=self.headers, timeout=180,
                          json={"model": modelo, "voice": voz, "input": texto, "response_format": "mp3"})
        r.raise_for_status()
        destino.write_bytes(r.content)


def extrair_json(texto: str) -> dict:
    texto = re.sub(r"^```(?:json)?|```$", "", texto.strip(), flags=re.M).strip()
    inicio, fim = texto.find("{"), texto.rfind("}")
    if inicio < 0 or fim < 0:
        raise ValueError("A sessão de roteiro não devolveu JSON.")
    return json.loads(texto[inicio:fim + 1])


ROTEIRO_EXEMPLO = {
    "titulo": "O bilhete no elevador",
    "duracao_s": 24,
    "gancho": "Alguém deixou um bilhete no elevador",
    "cenas": [
        {"texto_tela": "Alguém deixou um bilhete no elevador", "duracao_s": 4,
         "narracao": "Hoje cedo tinha um bilhete colado no espelho do elevador.",
         "prompt_imagem": "small handwritten note taped to an elevator mirror, warm morning light"},
        {"texto_tela": "\"Bom dia. Você está indo bem.\"", "duracao_s": 4,
         "narracao": "Dizia só: bom dia, você está indo bem.",
         "prompt_imagem": "close up of a paper note, soft focus, golden hour"},
        {"texto_tela": "No fim do dia, tinha resposta", "duracao_s": 5,
         "narracao": "No fim do dia, outras pessoas tinham respondido embaixo.",
         "prompt_imagem": "several small colorful notes on a mirror, cozy light"},
        {"texto_tela": "Gentileza pega", "duracao_s": 5,
         "narracao": "Gentileza pega. Qual foi a sua de hoje?",
         "prompt_imagem": "city window at sunset, plants on the sill, hopeful mood"},
    ],
    "humor_musica": "piano calmo",
    "legenda": "Um bilhete, um prédio inteiro respondendo. Qual gentileza você viu hoje?",
    "hashtags": ["#hopecore", "#gentileza", "#bomdia", "#esperança", "#pequenasvitorias"],
    "creditos": [],
}


# ---------------------------------------------------------------- composição visual
def fonte(cfg: dict, tamanho: int) -> ImageFont.FreeTypeFont:
    candidatos = [cfg["video"].get("fonte", ""), r"C:\Windows\Fonts\segoeuib.ttf",
                  r"C:\Windows\Fonts\arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
    for c in candidatos:
        if c and Path(c).exists():
            return ImageFont.truetype(c, tamanho)
    return ImageFont.load_default()


def cobrir(img: Image.Image, w: int = W, h: int = H) -> Image.Image:
    img = img.convert("RGB")
    escala = max(w / img.width, h / img.height)
    img = img.resize((round(img.width * escala) + 1, round(img.height * escala) + 1), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def fundo_alternativo(indice: int, destino: Path) -> None:
    """Gradiente quente quando não há imagem nem clipe."""
    paletas = [((255, 183, 94), (237, 100, 166)), ((255, 221, 148), (250, 137, 123)),
               ((134, 227, 206), (208, 230, 165)), ((255, 170, 165), (255, 211, 182))]
    a, b = paletas[indice % len(paletas)]
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        t = y / H
        cor = tuple(round(a[i] * (1 - t) + b[i] * t) for i in range(3))
        for x in range(W):
            px[x, y] = cor
    img.filter(ImageFilter.GaussianBlur(2)).save(destino)


def camada_texto(cfg: dict, texto: str, destino: Path) -> None:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = fonte(cfg, 76)
    linhas = textwrap.wrap(texto, width=20) or [""]
    alt_linha = 96
    y = int(H * 0.62) - (len(linhas) * alt_linha) // 2
    faixa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(faixa).rounded_rectangle(
        (60, y - 40, W - 60, y + len(linhas) * alt_linha + 30), radius=40, fill=(0, 0, 0, 95))
    img = Image.alpha_composite(img, faixa.filter(ImageFilter.GaussianBlur(6)))
    d = ImageDraw.Draw(img)
    for linha in linhas:
        largura = d.textlength(linha, font=f)
        x = (W - largura) / 2
        d.text((x + 3, y + 3), linha, font=f, fill=(0, 0, 0, 160))
        d.text((x, y), linha, font=f, fill=(255, 255, 255, 255))
        y += alt_linha
    img.save(destino)


# ---------------------------------------------------------------- áudio
def narrar(cfg: dict, omni: OmniRoute | None, texto: str, destino: Path, offline: bool) -> float:
    motor = cfg["voz"].get("motor", "edge")
    try:
        if offline:
            raise RuntimeError("offline")
        if motor == "omniroute" and omni:
            omni.fala(cfg["voz"]["modelo_omniroute"], cfg["voz"].get("voz_omniroute", "alloy"), texto, destino)
        else:
            rodar([sys.executable, "-m", "edge_tts", "--voice", cfg["voz"]["voz_edge"],
                   "--rate", cfg["voz"].get("velocidade", "+0%"), "--text", texto,
                   "--write-media", str(destino)])
    except Exception as e:  # noqa: BLE001
        if not offline:
            print(f"    narração falhou ({e}); cena fica sem voz")
        rodar(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "0.5", str(destino)])
    return duracao_midia(destino)


# ---------------------------------------------------------------- vídeo
def clipe_de_cena(cfg: dict, fonte_visual: Path, overlay: Path, dur: float, destino: Path) -> None:
    quadros = max(int(dur * FPS), FPS)
    if fonte_visual.suffix.lower() in EXT_VIDEO:
        total = duracao_midia(fonte_visual)
        inicio = random.uniform(0, max(total - dur - 0.1, 0)) if total > dur else 0
        entrada = ["-ss", f"{inicio:.2f}", "-t", f"{dur:.2f}", "-i", str(fonte_visual)]
        base = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                f"fps={FPS},setsar=1,eq=saturation=1.08[bg]")
    else:
        entrada = ["-loop", "1", "-t", f"{dur:.2f}", "-i", str(fonte_visual)]
        base = (f"[0:v]scale={W * 2}:{H * 2},zoompan=z='min(zoom+0.0007,1.10)':d={quadros}:"
                f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS},setsar=1[bg]")
    rodar(["ffmpeg", "-y", *entrada, "-i", str(overlay), "-filter_complex",
           f"{base};[bg][1:v]overlay=0:0,format=yuv420p,fade=t=in:st=0:d=0.3[v]",
           "-map", "[v]", "-frames:v", str(quadros), "-r", str(FPS), "-c:v", "libx264",
           "-preset", "veryfast", "-crf", "20", "-an", str(destino)])


def montar(cfg: dict, pasta: Path, cenas: list[dict], musica: Path | None) -> Path:
    lista = pasta / "cenas.txt"
    lista.write_text("".join(f"file '{c['video'].name}'\n" for c in cenas), encoding="utf-8")
    rodar(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lista), "-c", "copy",
           str(pasta / "_video.mp4")])
    # narração contínua com o mesmo tempo de cada cena
    partes = []
    for c in cenas:
        alvo = pasta / f"_voz_{c['n']:02d}.wav"
        rodar(["ffmpeg", "-y", "-i", str(c["voz"]), "-af", f"apad,atrim=0:{c['dur']:.3f}",
               "-ar", "44100", "-ac", "2", str(alvo)])
        partes.append(alvo)
    lista_a = pasta / "vozes.txt"
    lista_a.write_text("".join(f"file '{p.name}'\n" for p in partes), encoding="utf-8")
    rodar(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lista_a), "-c", "copy",
           str(pasta / "_voz.wav")])
    total = sum(c["dur"] for c in cenas)
    saida = pasta / "video_final.mp4"
    vol = cfg["video"].get("volume_musica", 0.14)
    if musica:
        filtro = (f"[2:a]volume={vol},afade=t=in:d=1,afade=t=out:st={max(total - 2, 0):.2f}:d=2[m];"
                  f"[1:a][m]amix=inputs=2:duration=first:dropout_transition=0[a]")
        rodar(["ffmpeg", "-y", "-i", str(pasta / "_video.mp4"), "-i", str(pasta / "_voz.wav"),
               "-stream_loop", "-1", "-i", str(musica), "-filter_complex", filtro,
               "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
               "-t", f"{total:.2f}", "-movflags", "+faststart", str(saida)])
    else:
        rodar(["ffmpeg", "-y", "-i", str(pasta / "_video.mp4"), "-i", str(pasta / "_voz.wav"),
               "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
               "-t", f"{total:.2f}", "-movflags", "+faststart", str(saida)])
    return saida


def listar(pasta: str | None, extensoes: set[str]) -> list[Path]:
    if not pasta or not Path(pasta).exists():
        return []
    return sorted(p for p in Path(pasta).rglob("*") if p.suffix.lower() in extensoes)


def cmd_video(cfg: dict, args) -> None:
    pasta = Path(cfg["video"]["pasta_saida"]) / datetime.now().strftime("%Y-%m-%d_%H%M%S")
    pasta.mkdir(parents=True, exist_ok=True)
    omni = None if args.offline else OmniRoute(cfg)

    # 1) roteiro
    if args.roteiro:
        roteiro = extrair_json(Path(args.roteiro).read_text(encoding="utf-8"))
    elif args.offline:
        roteiro = ROTEIRO_EXEMPLO
    else:
        refs = ""
        if args.referencias:
            refs = "\n\nReferências (use só como inspiração; credite autor/URL):\n" + \
                   Path(args.referencias).read_text(encoding="utf-8")[:12000]
        print("1/4 roteiro:", cfg["sessoes"]["roteiro"])
        bruto = omni.chat(cfg["sessoes"]["roteiro"], f"Pedido: vídeo sobre: {args.ideia}{refs}")
        roteiro = extrair_json(bruto)
        if not args.sem_revisao:
            print("    revisão:", cfg["sessoes"]["revisor"])
            parecer = omni.chat(cfg["sessoes"]["revisor"], json.dumps(roteiro, ensure_ascii=False))
            (pasta / "revisao.md").write_text(parecer, encoding="utf-8")
    (pasta / "roteiro.json").write_text(json.dumps(roteiro, ensure_ascii=False, indent=2), encoding="utf-8")

    clipes = listar(args.clipes or cfg["video"].get("pasta_clipes"), EXT_VIDEO | EXT_IMG)
    random.shuffle(clipes)
    cenas = []
    for n, cena in enumerate(roteiro["cenas"], 1):
        print(f"2/4 cena {n}/{len(roteiro['cenas'])}: {cena['texto_tela']}")
        # visual: seu clipe/foto > imagem gerada > gradiente
        if clipes:
            visual = clipes[(n - 1) % len(clipes)]
        else:
            visual = pasta / f"img_{n:02d}.png"
            ok = (not args.offline) and omni.imagem(cfg["sessoes"]["imagem"],
                                                    cena["prompt_imagem"] + ", vertical 9:16", visual)
            if ok:
                cobrir(Image.open(visual)).save(visual)
            else:
                fundo_alternativo(n, visual)
        overlay = pasta / f"txt_{n:02d}.png"
        camada_texto(cfg, cena["texto_tela"], overlay)
        voz = pasta / f"voz_{n:02d}.mp3"
        dur_voz = narrar(cfg, omni, cena["narracao"], voz, args.offline)
        dur = max(float(cena.get("duracao_s", 4)), dur_voz + 0.5, 2.5)
        video = pasta / f"cena_{n:02d}.mp4"
        clipe_de_cena(cfg, visual, overlay, dur, video)
        cenas.append({"n": n, "video": video, "voz": voz, "dur": dur})

    print("3/4 montagem")
    musicas = listar(cfg["video"].get("pasta_musicas"), EXT_AUDIO)
    final = montar(cfg, pasta, cenas, random.choice(musicas) if musicas else None)

    creditos = roteiro.get("creditos") or []
    legenda = roteiro.get("legenda", "") + "\n\n" + " ".join(roteiro.get("hashtags", []))
    if creditos:
        legenda += "\n\nInspirado em: " + ", ".join(creditos)
    (pasta / "legenda.txt").write_text(legenda.strip(), encoding="utf-8")
    for tmp in pasta.glob("_*"):
        tmp.unlink(missing_ok=True)
    print(f"4/4 pronto: {final}  ({duracao_midia(final):.1f}s)\n    legenda: {pasta / 'legenda.txt'}")


# ---------------------------------------------------------------- Threads (API oficial)
GRAPH = "https://graph.threads.net/v1.0"


def cmd_referencias(cfg: dict, args) -> None:
    token = cfg["threads"]["token"]
    if not token:
        sys.exit("Defina THREADS_TOKEN no .env (veja docs/PERSONALIZAR.md). Sem a permissão "
                 "threads_keyword_search aprovada, a busca só retorna os SEUS posts.")
    r = requests.get(f"{GRAPH}/keyword_search", timeout=60, params={
        "q": args.tema, "search_type": "TOP", "access_token": token,
        "fields": "id,text,media_type,permalink,timestamp,username"})
    r.raise_for_status()
    posts = [p for p in r.json().get("data", []) if p.get("text")][: args.limite]
    pasta = Path(cfg["video"]["pasta_saida"]) / "referencias"
    pasta.mkdir(parents=True, exist_ok=True)
    nome = re.sub(r"\W+", "-", args.tema.lower()).strip("-")
    arq = pasta / f"{datetime.now():%Y-%m-%d}_{nome}.json"
    arq.write_text(json.dumps(posts, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(posts)} referências salvas em {arq}")
    omni = OmniRoute(cfg)
    ideias = omni.chat(cfg["sessoes"]["curadoria"], json.dumps(posts, ensure_ascii=False))
    (arq.with_suffix(".ideias.md")).write_text(ideias, encoding="utf-8")
    print(f"ideias: {arq.with_suffix('.ideias.md')}\n"
          f"próximo passo: python gerar_video.py video --ideia \"...\" --referencias \"{arq}\"")


def cmd_publicar(cfg: dict, args) -> None:
    token, uid = cfg["threads"]["token"], cfg["threads"].get("user_id", "me")
    if not token:
        sys.exit("Defina THREADS_TOKEN no .env.")
    legenda = (Path(args.pasta) / "legenda.txt").read_text(encoding="utf-8")[:500]
    dados = {"text": legenda, "access_token": token}
    if args.video_url:
        dados |= {"media_type": "VIDEO", "video_url": args.video_url}
    else:
        dados |= {"media_type": "TEXT"}
    if args.citar:
        dados["quote_post_id"] = args.citar  # citação nativa: o autor original aparece e é creditado
    c = requests.post(f"{GRAPH}/{uid}/threads", data=dados, timeout=60)
    c.raise_for_status()
    criacao = c.json()["id"]
    if args.video_url:
        for _ in range(30):  # o Threads processa o vídeo antes de publicar
            s = requests.get(f"{GRAPH}/{criacao}", timeout=30,
                             params={"fields": "status,error_message", "access_token": token}).json()
            if s.get("status") == "FINISHED":
                break
            if s.get("status") == "ERROR":
                sys.exit(f"Threads recusou o vídeo: {s.get('error_message')}")
            time.sleep(10)
    p = requests.post(f"{GRAPH}/{uid}/threads_publish", timeout=60,
                      data={"creation_id": criacao, "access_token": token})
    p.raise_for_status()
    print("Publicado no Threads, id:", p.json()["id"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("referencias", help="busca posts públicos no Threads e gera ideias")
    r.add_argument("--tema", required=True)
    r.add_argument("--limite", type=int, default=25)
    v = sub.add_parser("video", help="gera um vídeo vertical")
    v.add_argument("--ideia", default="uma pequena gentileza entre vizinhos")
    v.add_argument("--roteiro", help="arquivo JSON de roteiro pronto (ex.: o 4-roteiro.json da rotina de conteúdo)")
    v.add_argument("--referencias", help="arquivo .json gerado pelo comando referencias")
    v.add_argument("--clipes", help="pasta com SEUS vídeos/fotos (ou de bancos com licença livre)")
    v.add_argument("--offline", action="store_true", help="teste sem internet e sem OmniRoute")
    v.add_argument("--sem-revisao", action="store_true")
    p = sub.add_parser("publicar", help="publica a legenda (e o vídeo, se tiver URL pública) no Threads")
    p.add_argument("--pasta", required=True)
    p.add_argument("--video-url", help="URL pública do MP4 (o Threads baixa o vídeo dela)")
    p.add_argument("--citar", help="id de um post de referência para citar com crédito")
    args = ap.parse_args()
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg não encontrado. Instale com: winget install Gyan.FFmpeg")
    cfg = carregar_config()
    {"video": cmd_video, "referencias": cmd_referencias, "publicar": cmd_publicar}[args.cmd](cfg, args)


if __name__ == "__main__":
    main()
