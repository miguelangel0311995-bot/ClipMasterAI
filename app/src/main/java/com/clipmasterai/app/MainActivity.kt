package com.clipmasterai.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ContentPaste
import androidx.compose.material.icons.filled.Link
import androidx.compose.material.icons.filled.Movie
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.Download
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import android.content.ClipboardManager
import android.content.Context

private val Navy = Color(0xFF101522)
private val Panel = Color(0xFF1B2435)
private val Blue = Color(0xFF22A7F0)
private val Muted = Color(0xFF9AA8BD)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { ClipMasterApp(this) }
    }
}

@Composable
fun ClipMasterApp(context: Context) {
    var url by remember { mutableStateOf("") }
    var duration by remember { mutableStateOf("30 segundos") }
    var status by remember { mutableStateOf("Pega un enlace de un video que tengas derecho a procesar.") }
    var platform by remember { mutableStateOf("Plataforma no detectada") }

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
                    Text("1. Enlace del video", fontWeight = FontWeight.SemiBold, fontSize = 18.sp)
                    OutlinedTextField(
                        value = url,
                        onValueChange = {
                            url = it
                            platform = detectPlatform(it)
                            status = "Enlace detectado. La conexión al procesador todavía debe configurarse."
                        },
                        modifier = Modifier.fillMaxWidth(),
                        placeholder = { Text("Pega aquí el enlace...", color = Muted) },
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
                        onClick = {
                            platform = detectPlatform(url)
                            status = when {
                                url.isBlank() -> "Primero pega un enlace."
                                platform == "Plataforma no reconocida" -> "El enlace no parece pertenecer a una plataforma compatible."
                                else -> "Solicitud preparada: $platform · $duration. Para generar clips reales falta conectar el servidor de IA y una fuente de video autorizada."
                            }
                        },
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(14.dp)
                    ) {
                        Icon(Icons.Default.AutoAwesome, null)
                        Spacer(Modifier.width(8.dp))
                        Text("Preparar clips con IA")
                    }
                    Text(status, color = Muted, fontSize = 12.sp)
                }
            }

            Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(20.dp)) {
                Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Default.Download, null, tint = Blue)
                    Spacer(Modifier.width(10.dp))
                    Column {
                        Text("Mis clips", fontWeight = FontWeight.SemiBold)
                        Text("Tus clips aparecerán aquí cuando se conecte el procesador.", color = Muted, fontSize = 12.sp)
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
