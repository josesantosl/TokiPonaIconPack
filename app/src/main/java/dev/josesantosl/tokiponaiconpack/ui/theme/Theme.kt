package dev.josesantosl.tokiponaiconpack.ui.theme

import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import dev.josesantosl.tokiponaiconpack.BuildConfig

private val Laso = Color(0xFF12129A)
private val Jelo = Color(0xFFFFF27A)

/**
 * Tema fijo según el flavor: la app de líneas blancas (dark) siempre oscura, la de líneas
 * negras (light) siempre clara, sin seguir el modo del sistema ni el dynamic color, para que
 * la app se vea como los iconos que trae.
 */
@Composable
fun TokiPonaTheme(content: @Composable () -> Unit) {
    val colors = if (BuildConfig.DARK_UI) {
        // Blanco como acento, igual que las líneas de los iconos de este flavor.
        darkColorScheme(primary = Color.White, onPrimary = Color(0xFF1B1B1F), secondary = Laso)
    } else {
        lightColorScheme(primary = Laso, secondary = Jelo)
    }
    MaterialTheme(colorScheme = colors, content = content)
}

/** enableEdgeToEdge con iconos de barras acordes al tema fijo, no al del sistema. */
fun ComponentActivity.enableTokiPonaEdgeToEdge() {
    // Mismos scrims que usa androidx.activity por defecto (solo se ven con navegación de 3 botones).
    val lightScrim = android.graphics.Color.argb(0xe6, 0xFF, 0xFF, 0xFF)
    val darkScrim = android.graphics.Color.argb(0x80, 0x1b, 0x1b, 0x1b)
    val transparent = android.graphics.Color.TRANSPARENT
    if (BuildConfig.DARK_UI) {
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(transparent),
            navigationBarStyle = SystemBarStyle.dark(darkScrim),
        )
    } else {
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.light(transparent, transparent),
            navigationBarStyle = SystemBarStyle.light(lightScrim, darkScrim),
        )
    }
}
