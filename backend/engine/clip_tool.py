#!/usr/bin/env python3
"""PapoClips — motor CLI para crear clips virales verticales desde un video o un en vivo.

Replica la funcionalidad de la herramienta del video de @payanomonetiza
("Sacando clips de la casa de alofoke"), con interfaz y nombre propios:
descarga/graba la fuente, transcribe con faster-whisper, detecta los
momentos calientes (energía de audio + palabras clave + densidad de habla),
y renderiza clips verticales 9:16 con subtítulos quemados, título gancho
y logo opcional.

Uso:
    python3 clip_tool.py --url <enlace> [--record-minutes N]
    python3 clip_tool.py --file <video.mp4>
    --duration corto|medio|largo  --count 1-10
    --format inteligente|completo|doble|doble-video
    --quality 720p|1080p  --subs elite|neon|limpio|none
    [--logo ruta.png] [--hook "TEXTO" | --no-hook] [--model base|small]
"""
import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import zipfile
from datetime import datetime

# Rutas resolvibles por entorno para que el motor sea autocontenido y
# desplegable: en Docker, yt-dlp viene del pip y faster-whisper está en
# el propio Python; en esta VM se pueden apuntar con variables de entorno.
YTDLP = (os.environ.get("CLIPMASTER_YTDLP")
         or shutil.which("yt-dlp")
         or os.path.expanduser("~/workspace/tools/yt-dlp"))
FW_PYTHON = os.environ.get("CLIPMASTER_FW_PYTHON") or sys.executable
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TRANSCRIBE_PY = os.path.join(BASE_DIR, "transcribe.py")
FONT = os.environ.get("CLIPMASTER_FONT",
                      "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")

# YouTube bloquea las descargas desde IPs de centros de datos con
# "Sign in to confirm you're not a bot". Los clientes de reproductor
# alternativos evitan ese bloqueo sin cookies:
# - android_music (YouTube Music): lista completa de formatos, 720p.
# - android: solo el formato combinado 18 (360p).
# - web: 720p cuando la IP no está bloqueada.
# Se prueban en ese orden, con 3 reintentos cada uno.
YT_PLAYER_CLIENTS = (
    ("android_music",
     "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best"),
    ("android", "18/best"),
    (None, "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best"),
)


def _cookies_path():
    """Ruta del archivo de cookies de YouTube, si hay.

    La variable YTDLP_COOKIES_B64 guarda un cookies.txt Netscape
    (exportado de una sesión de YouTube iniciada) en base64. Con una
    sesión válida YouTube deja de pedir "Sign in to confirm you're not
    a bot" desde IPs de centros de datos. El contenido NUNCA se imprime
    en el log: solo se pasa la ruta del archivo a yt-dlp.
    """
    b64 = os.environ.get("YTDLP_COOKIES_B64", "").strip()
    if not b64:
        return None
    try:
        data = base64.b64decode(b64)
    except Exception:
        log("YTDLP_COOKIES_B64 no es base64 válido; se ignora.")
        return None
    if not data.startswith(b"# Netscape HTTP Cookie File"):
        log("YTDLP_COOKIES_B64 no parece un cookies.txt; se ignora.")
        return None
    path = os.path.join(tempfile.gettempdir(), "yt-cookies.txt")
    with open(path, "wb") as f:
        f.write(data)
    return path


_COOKIES = _cookies_path()


def ytdlp_args(client):
    """Argumentos base de yt-dlp para un cliente de reproductor dado."""
    args = [YTDLP, "--no-warnings"]
    if _COOKIES:
        args += ["--cookies", _COOKIES]
    if client:
        args += ["--extractor-args", f"youtube:player_client={client}"]
    return args
DURATIONS = {
    "corto": (22, 15, 30),
    "medio": (45, 30, 60),
    "largo": (68, 60, 75),
}

# Palabras clave por categoría (sin tildes, en minúsculas)
KEYWORDS = {
    "Pelea / discusión": [
        "pelea", "discusion", "lio", "grito", "gritos", "confrontacion",
        "pleito", "mentira", "traicion", "chisme", "callate", "verguenza",
        "hipocrita", "falso", "falsa", "respeta", "estupido", "idiota",
        "vete", "fuera", "odio", "amenaza", "golpe", "puno", "calla",
        "no me", "te dije", "en serio", "que te pasa",
    ],
    "Baile": [
        "baila", "bailando", "baile", "musica", "ritmo", "cancion",
        "bailen", "mueve", "perreo", "dembow", "bailar", "fiesta",
    ],
    "Chiste": [
        "risa", "jajaja", "jeje", "chiste", "gracioso", "broma", "payaso",
        "loco", "disparate", "reir", "muerto de risa",
    ],
    "Sorpresa": [
        "wow", "increible", "no puede ser", "sorpresa", "dios mio",
        "que locura", "impresionante", "no lo creo", "en serio",
    ],
    "Juego": [
        "juego", "reto", "gana", "puntos", "competencia", "equipo",
        "pierde", "ganador", "jugando", "ganar",
    ],
}
STRONG_WORDS = ["mentira", "traicion", "pelea", "lio", "pleito", "chisme"]

TITLES = {
    "Pelea / discusión": [
        "SE ARMÓ EL LÍO", "¡SE PRENDIÓ!", "CHOQUE DIRECTO",
        "LA DISCUSIÓN EXPLOTÓ", "ASÍ NO SE HABLA",
    ],
    "Baile": ["¡A BAILAR!", "EL RITMO DE LA CASA", "SE PRENDIÓ EL BAILE"],
    "Chiste": ["¡QUÉ RISA!", "NO AGUANTO LA RISA", "ESTO ES UN CHISTE"],
    "Sorpresa": ["¡NO LO PUEDO CREER!", "MIRA ESTO", "¡QUÉ SORPRESA!"],
    "Juego": ["¡QUÉ JUEGO!", "ESTO SE PUSO BUENO", "EL RETO DEL DÍA"],
    "Conversación": [
        "MOMENTO DE LA CASA", "ASÍ HABLAN EN LA CASA", "ESTO PASÓ EN VIVO",
    ],
}
DESCRIPTIONS = {
    "Pelea / discusión": "Subida de tono, choque directo y frases de confrontación.",
    "Baile": "Música, movimiento y la casa entera bailando.",
    "Chiste": "Risas y un momento de chercha que no te puedes perder.",
    "Sorpresa": "Reacción inesperada que dejó a todos en shock.",
    "Juego": "Competencia, tensión y un ganador que nadie esperaba.",
    "Conversación": "Charla que se puso interesante en medio del en vivo.",
}

# Estilos de subtítulos ASS: (color_primario, outline, shadow, tamaño_base_720p)
SUB_STYLES = {
    "elite": ("&H0000D7FF", 2.5, 1, 46),   # dorado
    "neon": ("&H0014FF39", 3.0, 2, 46),    # verde neón
    "limpio": ("&H00FFFFFF", 2.5, 1, 46),  # blanco limpio
}


def log(msg):
    print(f"[papoclips {datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def run(cmd, check=True):
    log(" ".join(str(c) for c in cmd[:6]) + (" ..." if len(cmd) > 6 else ""))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(
            f"Falló: {' '.join(str(c) for c in cmd)}\n{r.stderr[-2000:]}")
    return r


def norm_text(s):
    """Minúsculas sin tildes para comparar palabras clave."""
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def ffprobe(path):
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height,duration,codec_name",
             "-show_entries", "format=duration",
             "-of", "json", path])
    j = json.loads(r.stdout)
    st = j["streams"][0]
    dur = float(st.get("duration") or j["format"]["duration"])
    return {"width": int(st["width"]), "height": int(st["height"]),
            "duration": dur, "codec": st.get("codec_name")}


def has_audio(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0",
                        "-show_entries", "stream=codec_name",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    return bool(r.stdout.strip())


# ---------------------------------------------------------------- adquisición
def acquire(args, workdir):
    """Descarga el video o graba N minutos del en vivo. Devuelve la ruta."""
    src = os.path.join(workdir, "fuente.mp4")
    if args.file:
        if not os.path.exists(args.file):
            raise FileNotFoundError(f"No existe el archivo: {args.file}")
        shutil.copy(args.file, src)
        return src
    # --url
    is_live = False
    r = subprocess.run(ytdlp_args("android") + ["--skip-download",
                        "--print", "%(is_live)s", args.url],
                       capture_output=True, text=True, timeout=120)
    is_live = r.stdout.strip().lower() == "true"
    if is_live:
        minutes = args.record_minutes or 5
        log(f"En vivo detectado: grabando {minutes} minutos...")
        # Los en vivos de YouTube no tienen formato combinado ("best"):
        # hay que pedir video + audio por separado.
        urls = subprocess.run(
            ytdlp_args("android") + ["-f",
             "bestvideo[height<=720]+bestaudio/bestvideo+bestaudio",
             "-g", args.url], capture_output=True, text=True, timeout=120)
        streams = [u for u in urls.stdout.strip().splitlines() if u.strip()]
        if not streams:
            raise RuntimeError(
                "No se pudo obtener la URL del en vivo. ¿El directo sigue "
                f"en curso? yt-dlp dijo: {urls.stderr.strip()[-300:]}")
        cmd = ["ffmpeg", "-v", "error", "-y"]
        for u in streams[:2]:
            cmd += ["-i", u]
        if len(streams) >= 2:
            cmd += ["-map", "0:v", "-map", "1:a"]
        cmd += ["-t", str(minutes * 60), "-c", "copy", src]
        run(cmd)
    else:
        log("Descargando video...")
        downloaded = False
        for client, fmt in YT_PLAYER_CLIENTS:
            for attempt in range(3):
                cmd = ytdlp_args(client) + [
                    "-f", fmt,
                    "--merge-output-format", "mp4", "-o", src, args.url]
                try:
                    run(cmd)
                    downloaded = True
                    break
                except Exception as e:
                    log(f"Descarga con cliente {client or 'web'} "
                        f"(intento {attempt + 1}/3) falló: {str(e)[-200:]}")
                    if os.path.exists(src):
                        os.remove(src)
                    if attempt < 2:
                        time.sleep(5)
            if downloaded:
                break
        if not downloaded:
            raise RuntimeError(
                "La descarga falló con todos los clientes de YouTube.")
    if not os.path.exists(src) or os.path.getsize(src) < 10000:
        raise RuntimeError("La descarga/grabación falló o quedó vacía.")
    return src


# ---------------------------------------------------------------- transcripción
def transcribe(source, workdir, model):
    """Transcribe con faster-whisper (audio como array numpy, 16 kHz mono).
    Devuelve (transcript, energy_por_segundo). Con checkpoint."""
    tpath = os.path.join(workdir, "transcript.json")
    epath = os.path.join(workdir, "energy.json")
    if os.path.exists(tpath) and os.path.exists(epath):
        log("Transcripción en checkpoint, se reutiliza.")
        with open(tpath) as f:
            tr = json.load(f)
        with open(epath) as f:
            en = json.load(f)
        return tr, en
    log(f"Transcribiendo con faster-whisper ({model})... (esto tarda)")
    run([FW_PYTHON, TRANSCRIBE_PY, "--audio", source, "--model", model,
         "--out", tpath, "--energy-out", epath])
    with open(tpath) as f:
        tr = json.load(f)
    with open(epath) as f:
        en = json.load(f)
    return tr, en

# ---------------------------------------------------------------- detección
def words_in_window(tr, start, end):
    out = []
    for seg in tr["segments"]:
        for w in seg.get("words", []):
            if w["end"] >= start and w["start"] <= end:
                out.append(w)
    return out


def score_windows(tr, energy, duration, window_len, count):
    """Puntúa ventanas por energía + keywords + densidad de habla.
    Devuelve las N mejores sin solaparse."""
    step = 5.0
    cands = []
    t = 0.0
    while t + window_len <= duration + 0.01:
        cands.append((t, min(t + window_len, duration)))
        t += step
    if not cands:  # fuente más corta que la ventana: un solo clip completo
        cands = [(0.0, duration)]
    scored = []
    for (s, e) in cands:
        ws = words_in_window(tr, s, e)
        text = norm_text(" ".join(w["word"] for w in ws))
        # energía media en la ventana (RMS por segundo)
        e_vals = energy[int(s):max(int(s) + 1, int(e))] or [0.0]
        e_mean = sum(e_vals) / len(e_vals)
        # keywords por categoría
        hits = {}
        for cat, kws in KEYWORDS.items():
            hits[cat] = sum(text.count(k) for k in kws)
        kw_total = sum(hits.values())
        # densidad de habla: segundos cubiertos por palabras / ventana
        covered = sum(min(w["end"], e) - max(w["start"], s)
                      for w in ws if w["end"] > s and w["start"] < e)
        density = max(0.0, min(1.0, covered / max(1.0, e - s)))
        scored.append({"start": s, "end": e, "energy": e_mean,
                       "kw_total": kw_total, "hits": hits,
                       "density": density, "words": ws,
                       "text": " ".join(w["word"] for w in ws)})
    # normalización min-max por componente
    def norm(vals):
        lo, hi = min(vals), max(vals)
        return [(v - lo) / (hi - lo) if hi > lo else 0.0 for v in vals]
    e_n = norm([c["energy"] for c in scored])
    k_n = norm([float(c["kw_total"]) for c in scored])
    for c, en, kn in zip(scored, e_n, k_n):
        c["score"] = round(100 * (0.5 * en + 0.3 * kn + 0.2 * c["density"]), 1)
        c["category"] = max(c["hits"], key=c["hits"].get) \
            if c["kw_total"] > 0 else "Conversación"
    scored.sort(key=lambda c: c["score"], reverse=True)
    picked = []
    for c in scored:
        if len(picked) >= count:
            break
        if all(c["start"] >= p["end"] - 0.5 or c["end"] <= p["start"] + 0.5
               for p in picked):
            picked.append(c)
    picked.sort(key=lambda c: c["start"])
    return picked


def make_title(clip, idx):
    text = norm_text(clip["text"])
    for w in STRONG_WORDS:
        if w in text:
            return f"¡{w.upper()} EN LA CASA!"
    titles = TITLES[clip["category"]]
    return titles[idx % len(titles)]


def make_quote(tr, clip):
    """Cita textual corta del segmento con más palabras en la ventana."""
    best, best_n = None, 0
    for seg in tr["segments"]:
        n = sum(1 for w in seg.get("words", [])
                if w["end"] >= clip["start"] and w["start"] <= clip["end"])
        if n > best_n:
            best, best_n = seg, n
    if not best:
        return ""
    txt = re.sub(r"\s+", " ", best["text"]).strip()
    if len(txt) > 90:
        txt = txt[:87].rsplit(" ", 1)[0] + "…"
    return txt


# ---------------------------------------------------------------- subtítulos ASS
def ass_time(sec):
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def group_words(words, max_chars=42, max_dur=2.4):
    """Agrupa palabras en líneas de subtítulo."""
    lines, cur = [], []
    for w in words:
        if cur and (len(" ".join(x["word"] for x in cur + [w])) > max_chars
                    or w["end"] - cur[0]["start"] > max_dur):
            lines.append(cur)
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(cur)
    out = []
    for g in lines:
        out.append({"start": g[0]["start"], "end": g[-1]["end"] + 0.08,
                    "text": " ".join(x["word"] for x in g).strip()})
    return out


def build_ass(clip_words, clip_start, style_name, hook_text, out_path,
              width, height, margin_v_bottom=None):
    """ASS con subtítulos sincronizados + título gancho (primeros 3 s).
    margin_v_bottom: distancia del borde inferior a los subtítulos
    (por defecto 110*scale; en doble-video sube para quedar sobre el video)."""
    scale = width / 720.0
    fs = int(46 * scale)
    fs_hook = int(58 * scale)
    margin_v = (int(margin_v_bottom) if margin_v_bottom is not None
                else int(110 * scale))
    margin_h = int(40 * scale)
    lines = group_words(clip_words)
    if style_name == "none":
        lines = []
    color, outline, shadow, _ = SUB_STYLES.get(
        style_name, SUB_STYLES["elite"])
    ass = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}",
           f"PlayResY: {height}", "ScaledBorderAndShadow: yes", "",
           "[V4+ Styles]",
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour,"
           " OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut,"
           " ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow,"
           " Alignment, MarginL, MarginR, MarginV, Encoding",
           f"Style: Sub,DejaVu Sans,{fs},{color},{color},&H00000000,"
           f"&H80000000,-1,0,0,0,100,100,0,0,1,{outline},{shadow},2,"
           f"{margin_h},{margin_h},{margin_v},1",
           f"Style: Hook,DejaVu Sans,{fs_hook},&H0000D7FF,&H0000D7FF,"
           f"&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,1,8,"
           f"{margin_h},{margin_h},{int(80 * scale)},1",
           "", "[Events]",
           "Format: Layer, Start, End, Style, Name, MarginL, MarginR,"
           " MarginV, Effect, Text"]
    if hook_text:
        ass.append(f"Dialogue: 0,0:00:00.00,0:00:03.00,Hook,,0,0,0,,"
                   f"{hook_text}")
    for ln in lines:
        s = ass_time(ln["start"] - clip_start)
        e = ass_time(ln["end"] - clip_start)
        txt = ln["text"].replace("{", "").replace("}", "")
        ass.append(f"Dialogue: 0,{s},{e},Sub,,0,0,0,,{txt}")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(ass))
    return out_path


# ---------------------------------------------------------------- render
def render_clip(source, clip, idx, args, out_path, workdir):
    """Renderiza un clip vertical 9:16 con el formato pedido."""
    W, H = (1080, 1920) if args.quality == "1080p" else (720, 1280)
    dur = clip["end"] - clip["start"]
    fmt = args.format
    ass = os.path.join(workdir, f"subs-{idx:02d}.ass")
    hook = None
    if args.hook != "NONE":
        hook = args.hook if args.hook not in (None, "AUTO") else clip["title"]
    # en doble-video los subtítulos van sobre la mitad del video (arriba)
    margin_v = (H // 2 + int(40 * (W / 720.0)) if fmt == "doble-video"
                else None)
    build_ass(clip["words"], clip["start"], args.subs, hook, ass, W, H,
              margin_v)
    # filtro de video según formato
    if fmt == "inteligente":
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,"
              f"crop={W}:{H},setsar=1")
        extra_inputs, extra_maps = [], []
    elif fmt == "completo":
        vf = (f"split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio="
              f"increase,crop={W}:{H},gblur=sigma=40[bg];[b]scale={W}:-2[fg];"
              f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1")
        extra_inputs, extra_maps = [], []
    elif fmt == "doble":
        hw = W // 2
        vf = (f"split[l][r];[l]crop=iw/2:ih:0:0,"
              f"scale={hw}:{H}:force_original_aspect_ratio=increase,"
              f"crop={hw}:{H}[a];"
              f"[r]crop=iw/2:ih:iw/2:0,"
              f"scale={hw}:{H}:force_original_aspect_ratio=increase,"
              f"crop={hw}:{H}[b];[a][b]hstack,setsar=1")
        extra_inputs, extra_maps = [], []
    elif fmt == "doble-video":
        gh = H // 2
        vf = (f"[0:v]scale={W}:{gh}:force_original_aspect_ratio=increase,"
              f"crop={W}:{gh},setsar=1[top];[1:v]crop={W}:{gh}:0:40,"
              f"setsar=1[bot];"
              f"[top][bot]vstack,setsar=1")
        extra_inputs = ["-f", "lavfi", "-i",
                        f"testsrc2=size={W}x{gh + 40}:rate=30:"
                        f"duration={dur:.1f}"]
        extra_maps = []
    else:
        raise ValueError(f"Formato desconocido: {fmt}")
    vf += f",ass='{ass}'"
    if args.logo:
        vf += ",scale=iw:ih"  # no-op para mantener la cadena válida
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-ss", f"{clip['start']:.2f}", "-t", f"{dur:.2f}", "-i", source]
    cmd += extra_inputs
    cmd += ["-filter_complex", vf, "-map", "0:a", "-c:v", "libx264",
            "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
            out_path]
    if args.logo:
        # logo abajo a la derecha, ~15% del ancho
        lw = max(80, int(W * 0.15))
        cmd = ["ffmpeg", "-v", "error", "-y",
               "-ss", f"{clip['start']:.2f}", "-t", f"{dur:.2f}", "-i", source]
        cmd += extra_inputs
        logo_vf = vf.replace(",scale=iw:ih", "")
        cmd += ["-i", args.logo, "-filter_complex",
                f"{logo_vf}[v];[1:v]scale={lw}:-1[lg];[v][lg]"
                f"overlay=W-w-20:H-h-20",
                "-map", "0:a", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "aac",
                "-b:a", "128k", "-movflags", "+faststart", out_path]
        if fmt == "doble-video":
            # el logo es la entrada 2 cuando hay gameplay
            cmd[cmd.index("-filter_complex") + 1] = (
                f"{logo_vf}[v];[2:v]scale={lw}:-1[lg];[v][lg]"
                f"overlay=W-w-20:H-h-20")
    run(cmd)
    if not os.path.exists(out_path) or os.path.getsize(out_path) < 10000:
        raise RuntimeError(f"El render del clip {idx} quedó vacío.")


# ---------------------------------------------------------------- principal
def main():
    ap = argparse.ArgumentParser(description="PapoClips — clips virales")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--url", help="Enlace del video o del en vivo de YouTube")
    src.add_argument("--file", help="Archivo de video local")
    ap.add_argument("--duration", choices=["corto", "medio", "largo"],
                    default="medio")
    ap.add_argument("--count", type=int, default=3)
    ap.add_argument("--format", choices=["inteligente", "completo", "doble",
                                         "doble-video"], default="inteligente")
    ap.add_argument("--quality", choices=["720p", "1080p"], default="720p")
    ap.add_argument("--subs", choices=["elite", "neon", "limpio", "none"],
                    default="elite")
    ap.add_argument("--logo", default=None)
    ap.add_argument("--hook", nargs="?", const="AUTO", default="AUTO",
                    help="Texto del título gancho (primeros 3 s). "
                         "Sin valor = título automático.")
    ap.add_argument("--no-hook", action="store_true",
                    help="Sin título gancho (solo subtítulos)")
    ap.add_argument("--record-minutes", type=int, default=5,
                    help="Minutos a grabar si es un en vivo")
    ap.add_argument("--model", choices=["base", "small"], default="base")
    ap.add_argument("--outdir", default=None)
    ap.add_argument("--workdir", default=None,
                    help="Carpeta de trabajo (fuente, transcripción, ASS).")
    args = ap.parse_args()
    if args.no_hook:
        args.hook = "NONE"
    if not 1 <= args.count <= 10:
        ap.error("--count debe ser de 1 a 10")
    if args.logo and not os.path.exists(args.logo):
        ap.error(f"No existe el logo: {args.logo}")

    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    outdir = args.outdir or os.path.join(BASE_DIR, "salida", stamp)
    workdir = args.workdir or os.path.join(BASE_DIR, "trabajo", stamp)
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(workdir, exist_ok=True)
    log(f"Salida: {outdir}")

    with open(os.path.join(workdir, "progreso.json"), "w") as f:
        json.dump({"etapa": "inicio", "outdir": outdir}, f)

    source = acquire(args, workdir)
    info = ffprobe(source)
    log(f"Fuente: {info['width']}x{info['height']}, "
        f"{info['duration']:.1f} s")
    if not has_audio(source):
        raise RuntimeError("La fuente no tiene audio; no se puede analizar.")
    window_len, _, _ = DURATIONS[args.duration]
    if info["duration"] < 15:
        raise RuntimeError("La fuente dura menos de 15 s; no hay de dónde "
                           "sacar clips.")

    tr, energy = transcribe(source, workdir, args.model)
    log(f"Transcripción: {len(tr['segments'])} segmentos, "
        f"{sum(len(s.get('words', [])) for s in tr['segments'])} palabras")
    clips = score_windows(tr, energy, info["duration"], window_len,
                          args.count)
    if not clips:
        raise RuntimeError("No se encontraron momentos para cortar.")
    log(f"Momentos elegidos: {len(clips)}")

    meta = []
    for i, c in enumerate(clips, 1):
        c["title"] = make_title(c, i - 1)
        c["quote"] = make_quote(tr, c)
        c["description"] = DESCRIPTIONS[c["category"]]
        out = os.path.join(outdir, f"clip-{i:02d}.mp4")
        log(f"Clip {i}: {c['start']:.0f}-{c['end']:.0f}s | "
            f"{c['category']} | {c['score']}% | {c['title']}")
        render_clip(source, c, i, args, out, workdir)
        p = ffprobe(out)
        meta.append({
            "n": i, "file": os.path.basename(out),
            "title": c["title"], "category": c["category"],
            "viral_score": c["score"],
            "start": round(c["start"], 1), "end": round(c["end"], 1),
            "duration": round(p["duration"], 1),
            "time_range": (f"{int(c['start'] // 60)}:{int(c['start'] % 60):02d}"
                           f"-{int(c['end'] // 60)}:{int(c['end'] % 60):02d}"),
            "quote": c["quote"], "description": c["description"],
        })
        with open(os.path.join(workdir, "progreso.json"), "w") as f:
            json.dump({"etapa": f"clip {i}/{len(clips)}", "outdir": outdir}, f)

    with open(os.path.join(outdir, "clips.json"), "w",
              encoding="utf-8") as f:
        json.dump({"source": args.url or args.file, "format": args.format,
                   "quality": args.quality, "subs": args.subs,
                   "duration_preset": args.duration,
                   "clips": meta}, f, ensure_ascii=False, indent=2)
    zpath = os.path.join(outdir, "clips.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for m in meta:
            z.write(os.path.join(outdir, m["file"]), m["file"])
        z.write(os.path.join(outdir, "clips.json"), "clips.json")
    log(f"Listo: {len(meta)} clips en {outdir} (+ clips.zip)")
    for m in meta:
        print(f"  clip-{m['n']:02d}.mp4  {m['duration']}s  "
              f"{m['viral_score']}%  {m['title']}  [{m['category']}]")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
