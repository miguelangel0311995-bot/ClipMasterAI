# ClipMaster AI para Android — versión inicial

Este paquete contiene el proyecto fuente de una aplicación Android nativa (Kotlin + Jetpack Compose).

## Qué incluye esta versión
- Interfaz inicial en español.
- Campo para pegar enlaces.
- Detección local del dominio: YouTube, Facebook, TikTok e Instagram.
- Selector de duración: 15, 30, 60 y 90 segundos.
- Pantalla de estado y funciones previstas.

## Qué todavía NO hace
Esta es una primera base de aplicación, no un APK terminado ni un extractor funcional. No descarga videos ni genera clips todavía. Para ello hace falta:
1. Un backend HTTPS propio.
2. Una fuente de video autorizada para cada plataforma (por ejemplo, archivos del usuario o integraciones oficiales con permisos).
3. Un servicio de transcripción y análisis de escenas/audio.
4. Un procesador de video como FFmpeg en el servidor.
5. Almacenamiento temporal y enlaces seguros de descarga.

No se debe intentar eludir DRM, inicios de sesión, controles de acceso ni restricciones de descarga de las plataformas.

## Abrir y compilar
1. Descomprime el ZIP.
2. Abre la carpeta `ClipMasterAI_Android` en Android Studio.
3. Espera la sincronización de Gradle.
4. Conecta un teléfono Android con depuración USB o usa un emulador.
5. Pulsa Run para instalar la app de prueba.

Requisitos: Android Studio compatible con Android Gradle Plugin 8.7.3, JDK 17 y conexión a internet para descargar dependencias.

## Siguiente paso técnico
Configurar un backend y sustituir el mensaje de estado de demostración por una petición autenticada a una API propia. No pongas claves secretas dentro de la aplicación Android.


## Segunda etapa: backend y compilación en la nube
- `backend/` contiene una API FastAPI inicial para validar enlaces y registrar solicitudes pendientes.
- `.github/workflows/android.yml` permite compilar un APK de depuración con GitHub Actions al subir el proyecto a la rama `main`.
- La API todavía no descarga videos ni genera clips: falta integrar fuentes oficiales/autorizadas, cola de trabajos, almacenamiento y procesamiento.
