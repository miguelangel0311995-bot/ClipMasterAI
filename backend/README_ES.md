# Backend de ClipMaster AI

API FastAPI con el motor de clips integrado (`engine/`, copia
autocontenida de PapoClips): descarga el video de YouTube con yt-dlp,
lo transcribe con faster-whisper, detecta los momentos calientes y
renderiza clips verticales 9:16 con subtítulos quemados.

## Ejecutar localmente
```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Documentación interactiva: http://127.0.0.1:8000/docs

El motor necesita en el equipo: `ffmpeg` y `ffprobe` en el PATH, la
fuente DejaVu Sans Bold (`/usr/share/fonts/truetype/dejavu/`) y un
Python con faster-whisper para transcribir. Si ese Python no es el
mismo que corre el backend, apunta con la variable
`CLIPMASTER_FW_PYTHON` (por ejemplo, al venv de faster-whisper) y
`CLIPMASTER_YTDLP` si yt-dlp no está en el PATH.

La primera vez que se transcribe, faster-whisper descarga el modelo
`base` (~145 MB) a la caché de Hugging Face; tarda unos minutos.

## Rutas
- `GET /health`: comprobación del servidor.
- `POST /v1/jobs`: crea un trabajo. Cuerpo JSON: `url` (YouTube),
  `duration_seconds` (15, 30, 60 o 90; por defecto 30), `count`
  (1–10; por defecto 3). Otras plataformas dan error 400.
- `GET /v1/jobs/{job_id}`: estado (`en_cola`, `procesando`, `listo`,
  `fallo`), mensaje de progreso y, al terminar, la lista de clips
  (título, categoría, potencial viral, duración, rango, cita y URL de
  descarga).
- `GET /v1/jobs/{job_id}/clips/{clip-NN.mp4}`: descarga un clip.
- `GET /v1/jobs/{job_id}/clips.zip`: descarga todos los clips + `clips.json`.

Los trabajos se procesan en orden, uno a la vez (un hilo trabajador).
Cada trabajo guarda sus archivos en `jobs/<job_id>/` (`clips/` y
`trabajo/` con la fuente, la transcripción y el log del motor). Si el
servidor reinicia, los trabajos en cola se recuperan solos.

## Desplegar con Docker
```bash
cd backend
docker build -t clipmaster-backend .
docker run -p 8000:8000 clipmaster-backend
```

La imagen instala ffmpeg, la fuente DejaVu, yt-dlp y faster-whisper.
El modelo de whisper se descarga en el primer uso (ver arriba): en un
host con poco disco o sin internet en arranque, pre-descárgalo o monta
una caché. El contenedor procesa un trabajo a la vez y usa bastante
CPU y RAM (transcripción + render de video): conviene al menos 2 GB de
RAM y 2 vCPU para que un trabajo de 3 clips no tarde demasiado.

No introducir cookies de sesión, contraseñas, tokens personales ni claves privadas en la app Android o en el repositorio. No eludir DRM ni restricciones de las plataformas: usa enlaces de contenido propio o autorizado.
