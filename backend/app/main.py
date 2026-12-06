"""ClipMaster AI API — backend real con el motor PapoClips.

Flujo: POST /v1/jobs crea un trabajo (solo YouTube por ahora) y un
hilo trabajador lo procesa en orden con el motor de clips
(backend/engine/clip_tool.py): descarga el video, lo transcribe con
faster-whisper, detecta los momentos calientes y renderiza clips
verticales 9:16 con subtítulos quemados.

Las salidas de cada trabajo quedan en backend/jobs/<job_id>/:
clips/ (clip-NN.mp4, clips.json, clips.zip) y trabajo/ (fuente,
transcripción, log del motor).
"""
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, HttpUrl

BASE_DIR = Path(__file__).resolve().parent.parent
JOBS_DIR = BASE_DIR / "jobs"
ENGINE = BASE_DIR / "engine" / "clip_tool.py"

YOUTUBE_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be",
    "www.youtu.be", "music.youtube.com",
}
DURATION_PRESET = {15: "corto", 30: "corto", 60: "medio", 90: "largo"}

# Python con faster-whisper para la transcripción. En Docker es el propio
# Python (faster-whisper instalado); en esta VM es el venv fwvenv.
FW_VENV = Path.home() / "workspace" / "tools" / "fwvenv" / "bin" / "python"


class ClipRequest(BaseModel):
    url: HttpUrl
    duration_seconds: int = Field(default=30, ge=15, le=90)
    count: int = Field(default=3, ge=1, le=10)


class Job:
    def __init__(self, job_id, url, duration_seconds, count):
        self.job_id = job_id
        self.url = url
        self.duration_seconds = duration_seconds
        self.count = count
        self.status = "en_cola"  # en_cola | procesando | listo | fallo
        self.message = "Trabajo en cola."
        self.clips = []
        self.error = None
        self.created_at = time.strftime("%Y-%m-%d %H:%M:%S")

    def to_dict(self):
        return {
            "job_id": self.job_id,
            "status": self.status,
            "message": self.message,
            "url": self.url,
            "duration_seconds": self.duration_seconds,
            "count": self.count,
            "created_at": self.created_at,
            "clips": self.clips,
            "error": self.error,
        }

    def save(self):
        d = JOBS_DIR / self.job_id
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "job.json", "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)


JOBS: dict[str, Job] = {}
JOBS_LOCK = threading.Lock()
WORK_QUEUE: "queue.Queue[Job]" = queue.Queue()


def _load_job(job_id: str):
    """Recupera un trabajo de memoria o del disco (job.json)."""
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if job is not None:
        return job
    jf = JOBS_DIR / job_id / "job.json"
    if jf.exists():
        with open(jf, encoding="utf-8") as f:
            data = json.load(f)
        job = Job(data["job_id"], data["url"], data["duration_seconds"],
                  data["count"])
        job.status = data["status"]
        job.message = data["message"]
        job.clips = data.get("clips", [])
        job.error = data.get("error")
        job.created_at = data.get("created_at", "")
        with JOBS_LOCK:
            JOBS[job_id] = job
        return job
    return None


def _set_status(job: Job, status: str, message: str):
    with JOBS_LOCK:
        job.status = status
        job.message = message
        job.save()


def _worker():
    """Procesa los trabajos en orden, uno a la vez."""
    while True:
        job = WORK_QUEUE.get()
        try:
            _run_job(job)
        except Exception as e:  # noqa: BLE001 — el fallo queda en el trabajo
            _set_status(job, "fallo", f"Error inesperado: {e}")
            with JOBS_LOCK:
                job.error = str(e)[:500]
                job.save()
        finally:
            WORK_QUEUE.task_done()


def _run_job(job: Job):
    job_dir = JOBS_DIR / job.job_id
    clips_dir = job_dir / "clips"
    work_dir = job_dir / "trabajo"
    clips_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    log_path = work_dir / "engine.log"

    _set_status(job, "procesando", "Descargando el video de YouTube…")
    preset = DURATION_PRESET.get(job.duration_seconds, "corto")
    cmd = [
        sys.executable, str(ENGINE),
        "--url", job.url,
        "--duration", preset,
        "--count", str(job.count),
        "--format", "inteligente",
        "--quality", "720p",
        "--subs", "elite",
        "--hook",
        "--model", "base",
        "--outdir", str(clips_dir),
        "--workdir", str(work_dir),
    ]
    env = dict(os.environ)
    if "CLIPMASTER_FW_PYTHON" not in env and FW_VENV.exists():
        env["CLIPMASTER_FW_PYTHON"] = str(FW_VENV)

    with open(log_path, "w", encoding="utf-8") as logf:
        proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT,
                                env=env)
        # Mientras corre, refleja el progreso del motor (progreso.json).
        while proc.poll() is None:
            prog = work_dir / "progreso.json"
            if prog.exists():
                try:
                    etapa = json.loads(prog.read_text(
                        encoding="utf-8")).get("etapa", "")
                    if etapa:
                        _set_status(job, "procesando",
                                    f"Procesando: {etapa}")
                except (json.JSONDecodeError, OSError):
                    pass
            time.sleep(2)
        rc = proc.returncode

    if rc != 0:
        tail = ""
        try:
            lines = log_path.read_text(
                encoding="utf-8", errors="replace").strip().splitlines()
            tail = "\n".join(lines[-60:])
        except OSError:
            pass
        with JOBS_LOCK:
            job.error = (tail or "El motor falló sin mensaje.")[-6000:]
            job.save()
        _set_status(job, "fallo",
                    "No se pudieron crear los clips. Revisa el enlace "
                    "e inténtalo de nuevo.")
        return

    meta_path = clips_dir / "clips.json"
    if not meta_path.exists():
        _set_status(job, "fallo", "El motor terminó sin clips.")
        return
    with open(meta_path, encoding="utf-8") as f:
        meta = json.load(f)
    clips = []
    for m in meta.get("clips", []):
        clips.append({
            "n": m["n"],
            "file": m["file"],
            "title": m["title"],
            "category": m["category"],
            "viral_score": m["viral_score"],
            "duration": m["duration"],
            "time_range": m["time_range"],
            "quote": m["quote"],
            "description": m["description"],
            "download_url": f"/v1/jobs/{job.job_id}/clips/{m['file']}",
        })
    if not clips:
        _set_status(job, "fallo", "No se encontraron momentos para cortar.")
        return
    with JOBS_LOCK:
        job.clips = clips
        job.save()
    _set_status(job, "listo", f"Listo: {len(clips)} clips creados.")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    t = threading.Thread(target=_worker, daemon=True, name="clip-worker")
    t.start()
    # Recupera trabajos que quedaron en cola si el servidor reinició.
    for jf in sorted(JOBS_DIR.glob("*/job.json")):
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if data.get("status") in ("en_cola", "procesando"):
            job = _load_job(data["job_id"])
            if job is not None:
                job.status = "en_cola"
                job.message = "Trabajo en cola."
                job.save()
                WORK_QUEUE.put(job)
    yield


app = FastAPI(
    title="ClipMaster AI API",
    version="0.2.0",
    description="API de ClipMaster AI: crea clips virales desde enlaces "
                "de YouTube con el motor PapoClips.",
    lifespan=lifespan,
)


@app.get("/health")
def health():
    return {"status": "ok", "service": "clipmaster-api", "version": "0.2.0"}


@app.post("/v1/jobs")
def create_job(request: ClipRequest):
    host = (urlparse(str(request.url)).hostname or "").lower()
    if host not in YOUTUBE_HOSTS:
        raise HTTPException(
            status_code=400,
            detail="Solo se admiten enlaces de YouTube por ahora.")
    if request.duration_seconds not in DURATION_PRESET:
        raise HTTPException(
            status_code=400,
            detail="La duración debe ser 15, 30, 60 o 90 segundos.")
    job_id = str(uuid.uuid4())
    job = Job(job_id, str(request.url), request.duration_seconds,
              request.count)
    with JOBS_LOCK:
        JOBS[job_id] = job
        job.save()
    WORK_QUEUE.put(job)
    return {"job_id": job_id, "status": "en_cola",
            "message": "Trabajo creado. Se procesará en orden.",
            "url": job.url, "duration_seconds": job.duration_seconds,
            "count": job.count}


@app.get("/v1/jobs/{job_id}")
def get_job(job_id: str):
    job = _load_job(job_id)
    if job is None:
        raise HTTPException(status_code=404,
                            detail="Trabajo no encontrado.")
    return job.to_dict()


@app.get("/v1/jobs/{job_id}/clips/{filename}")
def download_clip(job_id: str, filename: str):
    if not re.fullmatch(r"clip-\d+\.mp4|clips\.json", filename):
        raise HTTPException(status_code=400,
                            detail="Nombre de archivo no válido.")
    path = JOBS_DIR / job_id / "clips" / filename
    if not path.is_file():
        raise HTTPException(status_code=404,
                            detail="Archivo no encontrado.")
    media = ("video/mp4" if filename.endswith(".mp4")
             else "application/json")
    return FileResponse(path, media_type=media, filename=filename)


@app.get("/v1/jobs/{job_id}/clips.zip")
def download_zip(job_id: str):
    path = JOBS_DIR / job_id / "clips" / "clips.zip"
    if not path.is_file():
        raise HTTPException(status_code=404,
                            detail="El zip todavía no está listo.")
    return FileResponse(path, media_type="application/zip",
                        filename="clips.zip")
