# ClipMaster AI para Android — versión funcional con YouTube

Aplicación Android nativa (Kotlin + Jetpack Compose) que crea clips
verticales desde enlaces de YouTube, con su propio backend FastAPI y el
motor de clips PapoClips (descarga, transcripción con faster-whisper,
detección de momentos calientes y render 9:16 con subtítulos quemados).

## Qué funciona ahora
- Pegar un enlace de **YouTube** (por ahora solo YouTube).
- Elegir la duración de cada clip: 15, 30, 60 o 90 segundos (3 clips
  por trabajo).
- La app envía el enlace al servidor (`POST /v1/jobs`), consulta el
  estado cada 5 segundos y muestra el progreso.
- Al terminar, lista los clips con título, potencial viral %, duración
  y rango de tiempo, con botón **Descargar** por clip y **Descargar
  todo (.zip)** (van a la carpeta Descargas/ClipMasterAI del teléfono).
- El backend procesa los trabajos en orden, uno a la vez, y guarda
  cada trabajo en `backend/jobs/<job_id>/` (clips + `clips.json` +
  `clips.zip`).

## Configurar el servidor en la app
1. Levanta el backend (ver `backend/README_ES.md`).
2. En la app, arriba del todo está la tarjeta **Servidor de clips**:
   escribe la dirección, por ejemplo `http://192.168.1.10:8000`
   (o `http://127.0.0.1:8000` si el servidor corre en el mismo equipo
   que un emulador), y pulsa **Guardar servidor**.
3. La dirección se guarda en el teléfono. Sin servidor configurado la
   app avisa que falta y no envía nada.
4. Pega el enlace de YouTube, elige la duración y pulsa
   **Preparar clips con IA**.

No pongas claves secretas dentro de la aplicación Android. No se debe
intentar eludir DRM, inicios de sesión, controles de acceso ni
restricciones de descarga de las plataformas: usa enlaces de contenido
propio o autorizado.

## Qué todavía NO hace
- Otras plataformas (Facebook, TikTok, Instagram): la app las detecta
  pero el servidor las rechaza por ahora.
- Subir un video desde el teléfono (solo enlaces de YouTube).
- Publicar o programar los clips: solo los crea y los deja listos para
  descargar.

## Abrir y compilar
1. Descomprime el ZIP.
2. Abre la carpeta `ClipMasterAI_Android` en Android Studio.
3. Espera la sincronización de Gradle.
4. Conecta un teléfono Android con depuración USB o usa un emulador.
5. Pulsa Run para instalar la app de prueba.

Requisitos: Android Studio compatible con Android Gradle Plugin 8.7.3, JDK 17 y conexión a internet para descargar dependencias.

## Backend y compilación en la nube
- `backend/` contiene la API FastAPI con el motor de clips en
  `backend/engine/` (copia autocontenida de PapoClips). Ver
  `backend/README_ES.md` para ejecutarlo y desplegarlo.
- `.github/workflows/android.yml` compila un APK de depuración con
  GitHub Actions al subir el proyecto a la rama `main`.

## Qué falta: el servidor público
La app necesita un servidor con el backend corriendo y accesible desde
el teléfono por internet (HTTPS). Eso todavía no está desplegado: el
backend corre en local y el teléfono debe estar en la misma red o
alcanzar la dirección configurada. El despliegue público (hosting,
dominio y certificado) es un paso aparte.
