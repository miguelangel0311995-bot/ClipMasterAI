package com.clipmasterai.app

import android.app.DownloadManager
import android.content.ClipboardManager
import android.content.Context
import android.net.Uri
import android.os.Bundle
import android.os.Environment
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.ContentPaste
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.Link
import androidx.compose.material.icons.filled.Movie
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject

private val Navy = Color(0xFF101522)
private val Panel = Color(0xFF1B2435)
private val Blue = Color(0xFF22A7F0)
private val Gold = Color(0xFFFFC107)
private val Muted = Color(0xFF9AA8BD)

private const val PREFS = "clipmaster"
private const val KEY_SERVER = "server_url"
private val JSON_MEDIA = "application/json; charset=utf-8".toMediaType()

data class ClipItem(
    val n: Int,
    val file: String,
    val title: String,
    val category: String,
    val viralScore: Double,
    val duration: Double,
    val timeRange: String,
    val quote: String,
    val description: String,
    val downloadUrl: String
)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { ClipMasterApp(this) }
    }
}

private fun normalizeServerUrl(raw: String): String {
    var s = raw.trim().removeSuffix("/")
    if (s.isEmpty()) return ""
    if (!s.startsWith("http://") && !s.startsWith("https://")) {
        s = "http://$s"
    }
    return s
}

private fun downloadFile(context: Context, url: String, fileName: String) {
    val dm = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
    val req = DownloadManager.Request(Uri.parse(url))
        .setTitle("ClipMaster AI - $fileName")
        .setDescription("Descargando clip…")
        .setNotificationVisibility(
            DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
        .setDestinationInExternalPublicDir(
            Environment.DIRECTORY_DOWNLOADS, "ClipMasterAI/$fileName")
        .setAllowedOverMetered(true)
        .setAllowedOverRoaming(true)
    dm.enqueue(req)
}

@Composable
fun ClipMasterApp(context: Context) {
    val prefs = remember {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
    }
    val scope = rememberCoroutineScope()
    val client = remember { OkHttpClient() }

    var url by remember { mutableStateOf("") }
    var duration by remember { mutableStateOf("30 segundos") }
    var status by remember { mutableStateOf("Pega un enlace de un video que tengas derecho a procesar.") }
    var platform by remember { mutableStateOf("Plataforma no detectada") }
    var serverUrl by remember {
        mutableStateOf(prefs.getString(KEY_SERVER, "") ?: "")
    }
    var serverSaved by remember {
        mutableStateOf(prefs.contains(KEY_SERVER))
    }
    var working by remember { mutableStateOf(false) }
    var jobId by remember { mutableStateOf<String?>(null) }
    var clips by remember { mutableStateOf<List<ClipItem>>(emptyList()) }
    var pollJob by remember { mutableStateOf<Job?>(null) }

    fun detectPlatform(value: String): String {
        val s = value.lowercase()
        return when {
            "youtube.com" in s || "youtu.be" in s -> "YouTube"
            "facebook.com" in s || "fb.watch" in s -> "Facebook"
            "tiktok.com" in s -> "TikTok"
            "instagram.com" in s -> "Instagram"
            else -> "Plataforma no reconocida"
        }
    }

    fun durationSeconds(): Int = when (duration) {
        "15 segundos" -> 15
        "60 segundos" -> 60
        "90 segundos" -> 90
        else -> 30
    }

    fun parseClips(arr: JSONArray, base: String): List<ClipItem> {
        val out = mutableListOf<ClipItem>()
        for (i in 0 until arr.length()) {
            val o = arr.getJSONObject(i)
            out.add(
                ClipItem(
                    n = o.optInt("n", i + 1),
                    file = o.optString("file", "clip-${i + 1}.mp4"),
                    title = o.optString("title", "Clip ${i + 1}"),
                    category = o.optString("category", ""),
                    viralScore = o.optDouble("viral_score", 0.0),
                    duration = o.optDouble("duration", 0.0),
                    timeRange = o.optString("time_range", ""),
                    quote = o.optString("quote", ""),
                    description = o.optString("description", ""),
                    downloadUrl = base + o.optString("download_url", "")
                )
            )
        }
        return out
    }

    fun pollJob(id: String, base: String) {
        pollJob?.cancel()
        pollJob = scope.launch {
            while (true) {
                delay(5000)
                try {
                    val req = Request.Builder()
                        .url("$base/v1/jobs/$id").get().build()
                    val body = withContext(Dispatchers.IO) {
                        client.newCall(req).execute().use { it.body?.string() }
                    } ?: break
                    val o = JSONObject(body)
                    val st = o.optString("status", "")
                    status = o.optString("message", status)
                    if (st == "listo") {
                        clips = parseClips(o.optJSONArray("clips") ?: JSONArray(), base)
                        working = false
                        break
                    }
                    if (st == "fallo") {
                        working = false
                        break
                    }
                } catch (e: Exception) {
                    status = "No se pudo consultar el trabajo: ${e.message ?: "error de red"}"
                    working = false
                    break
                }
            }
        }
    }

    fun submitJob() {
        val base = normalizeServerUrl(serverUrl)
        if (base.isEmpty()) {
            status = "Primero escribe la dirección del servidor arriba y guárdala."
            return
        }
        if (url.isBlank()) {
            status = "Primero pega un enlace."
            return
        }
        if (detectPlatform(url) != "YouTube") {
            status = "Por ahora solo funcionan enlaces de YouTube."
            return
        }
        working = true
        clips = emptyList()
        status = "Enviando el enlace al servidor…"
        scope.launch {
            try {
                val payload = JSONObject().apply {
                    put("url", url.trim())
                    put("duration_seconds", durationSeconds())
                    put("count", 3)
                }.toString()
                val req = Request.Builder()
                    .url("$base/v1/jobs")
                    .post(payload.toRequestBody(JSON_MEDIA))
                    .build()
                val body = withContext(Dispatchers.IO) {
                    client.newCall(req).execute().use { resp ->
                        if (!resp.isSuccessful) {
                            val err = resp.body?.string().orEmpty()
                            val detail = try {
                                JSONObject(err).optString("detail", err)
                            } catch (_: Exception) {
                                err.ifEmpty { "error ${resp.code}" }
                            }
                            throw Exception(detail)
                        }
                        resp.body?.string()
                    }
                } ?: throw Exception("respuesta vacía del servidor")
                val id = JSONObject(body).optString("job_id", "")
                if (id.isEmpty()) throw Exception("el servidor no devolvió trabajo")
                jobId = id
                status = "Trabajo creado. Creando tus clips…"
                pollJob(id, base)
            } catch (e: Exception) {
                working = false
                status = "No se pudo crear el trabajo: ${e.message ?: "error de red"}. Revisa la dirección del servidor."
            }
        }
    }

    MaterialTheme(
        colorScheme = darkColorScheme(
            primary = Blue,
            background = Navy,
            surface = Panel,
            onBackground = Color.White,
            onSurface = Color.White
        )
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .background(Navy)
                .verticalScroll(rememberScrollState())
                .padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(18.dp)
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Surface(color = Blue.copy(alpha = 0.16f), shape = RoundedCornerShape(14.dp)) {
                    Icon(Icons.Default.Movie, null, tint = Blue, modifier = Modifier.padding(12.dp).size(30.dp))
                }
                Spacer(Modifier.width(12.dp))
                Column {
                    Text("ClipMaster AI", fontSize = 24.sp, fontWeight = FontWeight.Bold, color = Color.White)
                    Text("Crea clips a partir de tus videos", color = Muted, fontSize = 12.sp)
                }
            }

            Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(20.dp)) {
                Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Text("Servidor de clips", fontWeight = FontWeight.SemiBold, fontSize = 18.sp)
                    Text(
                        "Escribe la dirección del servidor donde corre el procesador (por ejemplo, http://192.168.1.10:8000). Sin servidor no se pueden crear clips.",
                        color = Muted, fontSize = 12.sp
                    )
                    OutlinedTextField(
                        value = serverUrl,
                        onValueChange = { serverUrl = it; serverSaved = false },
                        modifier = Modifier.fillMaxWidth(),
                        placeholder = { Text("http://…:8000", color = Muted) },
                        leadingIcon = { Icon(Icons.Default.Settings, null, tint = Blue) },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                        singleLine = true,
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = Blue,
                            unfocusedBorderColor = Muted.copy(alpha = 0.5f),
                            focusedTextColor = Color.White,
                            unfocusedTextColor = Color.White
                        )
                    )
                    OutlinedButton(
                        onClick = {
                            val norm = normalizeServerUrl(serverUrl)
                            if (norm.isEmpty()) {
                                status = "Escribe primero la dirección del servidor."
                            } else {
                                serverUrl = norm
                                prefs.edit().putString(KEY_SERVER, norm).apply()
                                serverSaved = true
                                status = "Servidor guardado: $norm"
                            }
                        },
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Text("Guardar servidor")
                    }
                    if (serverSaved) {
                        Text("Servidor configurado.", color = Blue, fontSize = 12.sp)
                    }
                }
            }

            Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(20.dp)) {
                Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Text("1. Enlace del video", fontWeight = FontWeight.SemiBold, fontSize = 18.sp)
                    OutlinedTextField(
                        value = url,
                        onValueChange = {
                            url = it
                            platform = detectPlatform(it)
                        },
                        modifier = Modifier.fillMaxWidth(),
                        placeholder = { Text("Pega aquí el enlace de YouTube...", color = Muted) },
                        leadingIcon = { Icon(Icons.Default.Link, null, tint = Blue) },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                        singleLine = true,
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = Blue,
                            unfocusedBorderColor = Muted.copy(alpha = 0.5f),
                            focusedTextColor = Color.White,
                            unfocusedTextColor = Color.White
                        )
                    )
                    OutlinedButton(
                        onClick = {
                            val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                            val clip = clipboard.primaryClip
                            if (clip != null && clip.itemCount > 0) {
                                url = clip.getItemAt(0).coerceToText(context).toString()
                                platform = detectPlatform(url)
                                status = "Enlace pegado. Verifica que tengas permiso para usar el video."
                            }
                        },
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Icon(Icons.Default.ContentPaste, null)
                        Spacer(Modifier.width(8.dp))
                        Text("Pegar enlace")
                    }
                    Text(platform, color = if (platform == "Plataforma no reconocida") Muted else Blue, fontWeight = FontWeight.Medium)
                }
            }

            Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(20.dp)) {
                Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Text("2. Duración de cada clip", fontWeight = FontWeight.SemiBold, fontSize = 18.sp)
                    val choices = listOf("15 segundos", "30 segundos", "60 segundos", "90 segundos")
                    choices.chunked(2).forEach { rowChoices ->
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            rowChoices.forEach { choice ->
                                FilterChip(
                                    selected = duration == choice,
                                    onClick = { duration = choice },
                                    label = { Text(choice) },
                                    modifier = Modifier.weight(1f)
                                )
                            }
                        }
                    }
                }
            }

            Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(20.dp)) {
                Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("3. Análisis inteligente", fontWeight = FontWeight.SemiBold, fontSize = 18.sp)
                    FeatureLine("Detectar momentos destacados")
                    FeatureLine("Preparar subtítulos automáticos")
                    FeatureLine("Formato vertical 9:16")
                    FeatureLine("Exportación MP4")
                    Button(
                        onClick = { submitJob() },
                        enabled = !working,
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(14.dp)
                    ) {
                        Icon(Icons.Default.AutoAwesome, null)
                        Spacer(Modifier.width(8.dp))
                        Text(if (working) "Creando clips…" else "Preparar clips con IA")
                    }
                    Text(status, color = Muted, fontSize = 12.sp)
                    if (working) {
                        LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                    }
                }
            }

            Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(20.dp)) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Default.Download, null, tint = Blue)
                        Spacer(Modifier.width(10.dp))
                        Text("Mis clips", fontWeight = FontWeight.SemiBold)
                    }
                    if (clips.isEmpty()) {
                        Text(
                            "Tus clips aparecerán aquí cuando el servidor termine.",
                            color = Muted, fontSize = 12.sp
                        )
                    } else {
                        OutlinedButton(
                            onClick = {
                                val base = normalizeServerUrl(serverUrl)
                                val id = jobId
                                if (base.isNotEmpty() && !id.isNullOrEmpty()) {
                                    downloadFile(
                                        context,
                                        "$base/v1/jobs/$id/clips.zip",
                                        "clips.zip"
                                    )
                                    status = "Descargando todos los clips (.zip)…"
                                }
                            },
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Icon(Icons.Default.Download, null)
                            Spacer(Modifier.width(8.dp))
                            Text("Descargar todo (.zip)")
                        }
                        clips.forEach { clip ->
                            Card(
                                colors = CardDefaults.cardColors(
                                    containerColor = Navy
                                ),
                                shape = RoundedCornerShape(14.dp)
                            ) {
                                Column(
                                    Modifier.padding(14.dp),
                                    verticalArrangement = Arrangement.spacedBy(6.dp)
                                ) {
                                    Text(clip.title, fontWeight = FontWeight.Bold, fontSize = 16.sp, color = Color.White)
                                    Text(
                                        "Potencial viral: ${clip.viralScore}%  ·  ${clip.duration}s  ·  ${clip.timeRange}",
                                        color = Gold, fontSize = 12.sp
                                    )
                                    if (clip.category.isNotEmpty()) {
                                        Text(clip.category, color = Muted, fontSize = 12.sp)
                                    }
                                    if (clip.quote.isNotEmpty()) {
                                        Text("“${clip.quote}”", color = Muted, fontSize = 12.sp)
                                    }
                                    OutlinedButton(
                                        onClick = {
                                            downloadFile(context, clip.downloadUrl, clip.file)
                                            status = "Descargando ${clip.file}…"
                                        },
                                        modifier = Modifier.fillMaxWidth()
                                    ) {
                                        Icon(Icons.Default.Download, null)
                                        Spacer(Modifier.width(8.dp))
                                        Text("Descargar clip")
                                    }
                                }
                            }
                        }
                    }
                }
            }

            Text(
                "Usa enlaces de contenido propio o autorizado. La disponibilidad de acceso y descarga depende de cada plataforma.",
                color = Muted, fontSize = 11.sp
            )
        }
    }
}

@Composable
private fun FeatureLine(text: String) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text("✓", color = Blue, fontWeight = FontWeight.Bold, fontSize = 18.sp)
        Spacer(Modifier.width(10.dp))
        Text(text, color = Color.White, fontSize = 14.sp)
    }
}
