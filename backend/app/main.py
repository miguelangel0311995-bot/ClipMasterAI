from enum import Enum
from typing import Optional
from uuid import uuid4
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, HttpUrl, Field

app = FastAPI(
    title="ClipMaster AI API",
    version="0.1.0",
    description="API inicial para coordinar trabajos de creación de clips."
)

class Platform(str, Enum):
    youtube = "youtube"
    facebook = "facebook"
    tiktok = "tiktok"
    instagram = "instagram"

class ClipRequest(BaseModel):
    url: HttpUrl
    platform: Platform
    duration_seconds: int = Field(default=30, ge=15, le=90)
    aspect_ratio: str = "9:16"
    subtitles: bool = True

ALLOWED_HOSTS = {
    "youtube": {"youtube.com", "www.youtube.com", "youtu.be", "m.youtube.com"},
    "facebook": {"facebook.com", "www.facebook.com", "fb.watch", "m.facebook.com"},
    "tiktok": {"tiktok.com", "www.tiktok.com", "vm.tiktok.com", "vt.tiktok.com"},
    "instagram": {"instagram.com", "www.instagram.com"}
}

def host_matches(host: str, allowed: set[str]) -> bool:
    host = host.lower().split(":")[0]
    return any(host == item or host.endswith("." + item) for item in allowed)

@app.get("/health")
def health():
    return {"status": "ok", "service": "clipmaster-api", "version": "0.1.0"}

@app.post("/v1/jobs")
def create_job(request: ClipRequest):
    host = urlparse(str(request.url)).hostname or ""
    if not host_matches(host, ALLOWED_HOSTS[request.platform.value]):
        raise HTTPException(status_code=400, detail="El dominio no coincide con la plataforma seleccionada.")

    # Integración pendiente:
    # En este punto debe llamarse al proveedor oficial/autorizado que tenga
    # permiso para entregar el archivo fuente. No se descargan ni se eluden
    # controles de acceso, DRM, sesiones o restricciones de la plataforma.
    job_id = str(uuid4())
    return {
        "job_id": job_id,
        "status": "awaiting_authorized_source",
        "platform": request.platform.value,
        "duration_seconds": request.duration_seconds,
        "aspect_ratio": request.aspect_ratio,
        "subtitles": request.subtitles,
        "message": (
            "Enlace validado. Falta configurar un proveedor autorizado "
            "de contenido para iniciar el procesamiento."
        )
    }

@app.get("/v1/jobs/{job_id}")
def get_job(job_id: str):
    # En producción, consultar el estado en una base de datos/cola de trabajos.
    raise HTTPException(
        status_code=404,
        detail="Trabajo no encontrado. El almacenamiento de trabajos aún no está configurado."
    )
