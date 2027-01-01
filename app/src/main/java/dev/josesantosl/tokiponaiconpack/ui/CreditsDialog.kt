package dev.josesantosl.tokiponaiconpack.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import dev.josesantosl.tokiponaiconpack.R

/** Una fuente usada por la app: texto, enlace y licencia (literal, de assets/licenses/; null = sin licencia). */
private data class FontCredit(val body: Int, val url: String, val urlLabel: String, val licenseAsset: String?)

private val FONTS = listOf(
    // Todos los glifos: icon pack y editor (y los compuestos que se componen con ella).
    FontCredit(
        R.string.credits_body_fairfax,
        "https://www.kreativekorp.com/software/fonts/fairfaxhd/",
        "kreativekorp.com/software/fonts/fairfaxhd",
        "licenses/fairfax-hd.txt",
    ),
    // No es una fuente: las glosas de la pulsación larga (tools/generate_glosses.py).
    FontCredit(
        R.string.credits_body_linku,
        "https://linku.la",
        "linku.la",
        "licenses/linku.txt",
    ),
    // Referencia para las traducciones propias de compuestos; pide un enlace, sin licencia.
    FontCredit(
        R.string.credits_body_compounds,
        "https://tokipona.org/compounds.txt",
        "tokipona.org/compounds.txt",
        null,
    ),
)

/** Créditos de las fuentes y sus licencias. */
@Composable
fun CreditsDialog(onDismiss: () -> Unit) {
    val context = LocalContext.current
    val uriHandler = LocalUriHandler.current
    val licenses = remember {
        FONTS.associateWith { f ->
            f.licenseAsset?.let { asset ->
                runCatching { context.assets.open(asset).bufferedReader().use { it.readText() } }.getOrNull()
            }.orEmpty()
        }
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.credits_title)) },
        text = {
            Column(
                Modifier
                    .heightIn(max = 480.dp)
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                FONTS.forEach { f ->
                    Text(stringResource(f.body), style = MaterialTheme.typography.bodyMedium)
                    TextButton(onClick = { uriHandler.openUri(f.url) }) { Text(f.urlLabel) }
                }
                // Las licencias se muestran siempre literales, en inglés.
                Text(
                    stringResource(R.string.credits_license_note),
                    style = MaterialTheme.typography.bodySmall,
                )
                FONTS.filter { !licenses[it].isNullOrEmpty() }.forEach { f ->
                    Text(
                        licenses[f].orEmpty(),
                        style = MaterialTheme.typography.bodySmall.copy(fontFamily = FontFamily.Monospace),
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("pona") } },
    )
}
