# Backend inicial de ClipMaster AI

Este backend es una base de API, no un extractor funcional.

## Ejecutar localmente
```bash
cd backend
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows:
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Documentación interactiva: http://127.0.0.1:8000/docs

## Rutas
- `GET /health`: comprobación del servidor.
- `POST /v1/jobs`: valida dominio y crea una solicitud pendiente.
- `GET /v1/jobs/{job_id}`: reservado para consultar trabajos una vez se conecte la base de datos.

## Para activar el procesamiento real
Configurar un proveedor que entregue el video mediante una integración oficial o autorización explícita del propietario. Después añadir cola de trabajos, almacenamiento temporal, transcripción, análisis de momentos, FFmpeg y enlaces de descarga con caducidad.

No introducir cookies de sesión, contraseñas, tokens personales ni claves privadas en la app Android o en el repositorio. No eludir DRM ni restricciones de las plataformas.
