package dev.josesantosl.tokiponaiconpack.ui

import android.graphics.Bitmap
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.calculateEndPadding
import androidx.compose.foundation.layout.calculateStartPadding
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyGridScope
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.grid.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RichTooltip
import androidx.compose.material3.TooltipAnchorPosition
import androidx.compose.material3.TooltipBox
import androidx.compose.material3.TooltipDefaults
import androidx.compose.material3.rememberTooltipState
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.josesantosl.tokiponaiconpack.BuildConfig
import dev.josesantosl.tokiponaiconpack.IconPickerActivity
import dev.josesantosl.tokiponaiconpack.R
import dev.josesantosl.tokiponaiconpack.data.GlossIndex
import dev.josesantosl.tokiponaiconpack.data.IconGlosses
import java.util.Locale
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import androidx.compose.runtime.produceState
import dev.josesantosl.tokiponaiconpack.data.Glosses
import dev.josesantosl.tokiponaiconpack.data.PackCategory
import dev.josesantosl.tokiponaiconpack.data.PackIcon
import dev.josesantosl.tokiponaiconpack.data.PackIcons
import dev.josesantosl.tokiponaiconpack.data.SavedWordsStore
import dev.josesantosl.tokiponaiconpack.data.StyleStore
import dev.josesantosl.tokiponaiconpack.glyph.GlyphRenderer

/** Fondo de las miniaturas del pack (glifos sin fondo: blancos en el flavor dark, negros en light). */
private val PackTileBg = if (BuildConfig.DARK_UI) Color(0xFF3A4556) else Color(0xFFE4DFD3)

/** Selector para launchers: devuelve el icono elegido (del pack o una palabra guardada). */
@Composable
fun IconPickerScreen(
    onPickBitmap: (Bitmap) -> Unit,
    onPickResource: (Int) -> Unit,
    onCancel: () -> Unit,
) {
    val context = LocalContext.current
    val renderer = remember { GlyphRenderer(context) }
    val style = remember { StyleStore(context).load() }
    val wordsStore = remember { SavedWordsStore(context) }
    val saved by wordsStore.words.collectAsStateWithLifecycle()
    val savedHeader = stringResource(R.string.saved_in_app_header)

    PackIconGrid(
        title = stringResource(R.string.icon_picker_title),
        closeLabel = stringResource(R.string.cancel),
        onClose = onCancel,
        onIconClick = { onPickResource(it.resId) },
    ) { query, _ ->
        val shown = saved.filter { matches(it, query) }
        if (shown.isNotEmpty()) {
            header(savedHeader, key = "saved")
            items(shown, key = { "saved:$it" }) { word ->
                Tile(label = word, onClick = {
                    renderer.renderBitmap(word, IconPickerActivity.RESULT_PX, style)?.let(onPickBitmap)
                }) {
                    GlyphPreview(
                        renderer = renderer,
                        expr = word,
                        foreground = Color(style.foreground),
                        background = style.background?.let { Color(it) } ?: PackTileBg,
                        thin = style.thin,
                        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)),
                    )
                }
            }
        }
    }
}

/** Galería de solo lectura con todos los iconos del pack; tocar uno lo muestra en grande. */
@Composable
fun IconGalleryScreen(onClose: () -> Unit) {
    var selected by rememberSaveable { mutableStateOf<String?>(null) }
    val context = LocalContext.current
    val categories = remember { PackIcons.load(context) }
    val byName = remember(categories) { categories.flatMap { it.icons }.associateBy { it.name } }

    PackIconGrid(
        title = stringResource(R.string.gallery_title),
        closeLabel = stringResource(R.string.close),
        onClose = onClose,
        onIconClick = { selected = it.name },
        categories = categories,
    ) { _, found ->
        item(span = { GridItemSpan(maxLineSpan) }, key = "count") {
            Text(
                if (found == 0) stringResource(R.string.no_results)
                else pluralStringResource(R.plurals.gallery_count, found, found),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }

    selected?.let { byName[it] }?.let { icon ->
        val glosses = remember(icon.name) { Glosses.forIcon(context, icon.name) }
        AlertDialog(
            onDismissRequest = { selected = null },
            confirmButton = { TextButton(onClick = { selected = null }) { Text(stringResource(R.string.close)) } },
            title = { Text(icon.label) },
            text = {
                Column(
                    Modifier.fillMaxWidth().verticalScroll(rememberScrollState()),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(16.dp),
                ) {
                    PackIconImage(icon, Modifier.widthIn(max = 200.dp).fillMaxWidth(), corner = 28)
                    GlossList(glosses, Modifier.fillMaxWidth())
                }
            },
        )
    }
}

private val Separators = Regex("[\\s+\\-^_]+")

/** Sin separadores de compuesto: "ilo toki", "ilo+toki", "ilo-toki" e "ilo^toki" son lo mismo. */
private fun loose(text: String) = text.trim().lowercase().replace(Separators, " ")

/**
 * Búsqueda por subcadena, sin distinguir mayúsculas; vacía = todo. Un espacio en la búsqueda
 * vale por cualquier separador; '+' o '-' en la búsqueda piden ese tipo de compuesto.
 */
private fun matches(text: String, query: String): Boolean {
    val q = query.trim()
    if (q.isEmpty() || text.contains(q, ignoreCase = true)) return true
    return q.none { it == '+' || it == '-' || it == '^' } && loose(text).contains(loose(q))
}

/** Cuántas palabras forman el icono (`toki` = 1, `ilo+toki` = 2). */
private val PackIcon.parts: Int
    get() = label.split('+', '-').count { it.isNotEmpty() }

/**
 * Resultados de búsqueda sin categorías ni repetidos (un icono puede estar en varias).
 * Primero lo que coincide en toki pona: los simples y luego las combinaciones; a igual
 * tamaño, coincidencia exacta, luego los que empiezan por la búsqueda y luego el resto,
 * en el orden del pack. Después, por traducción: cada índice de [byMeaning] (idioma de la
 * app, luego inglés) añade los que aún no salieron, acepción exacta antes que parcial.
 */
private fun search(
    all: List<PackCategory>,
    query: String,
    byMeaning: List<GlossIndex> = emptyList(),
): List<PackIcon> {
    val q = query.trim().lowercase()
    fun closeness(icon: PackIcon) = when {
        icon.label == q || icon.name == q -> 0
        icon.label.startsWith(q) || icon.name.startsWith(q) -> 1
        else -> 2
    }
    val icons = all.flatMap { it.icons }.distinctBy { it.name }
    val found = icons
        .filter { matches(it.label, q) || matches(it.name, q) }
        .sortedWith(compareBy<PackIcon> { it.parts }.thenBy { closeness(it) })
        .toMutableList()
    val folded = GlossIndex.fold(q)
    // Con una sola letra casi todo coincide por traducción: ahí solo toki pona.
    if (folded.length < 2) return found
    val seen = found.mapTo(HashSet()) { it.name }
    for (index in byMeaning) {
        icons.mapNotNull { icon ->
            if (icon.name in seen) null else index.rank(icon.name, folded)?.let { icon to it }
        }
            .sortedWith(compareBy<Pair<PackIcon, Int>> { it.second }.thenBy { it.first.parts })
            .forEach { (icon, _) -> found += icon; seen += icon.name }
    }
    return found
}

/**
 * Rejilla común con barra de búsqueda: cabecera opcional (`leading`, recibe la búsqueda y
 * cuántos iconos del pack coinciden) y luego los iconos del pack por categoría, o los
 * resultados ordenados si se está buscando.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun PackIconGrid(
    title: String,
    closeLabel: String,
    onClose: () -> Unit,
    onIconClick: (PackIcon) -> Unit,
    categories: List<PackCategory>? = null,
    leading: LazyGridScope.(query: String, found: Int) -> Unit = { _, _ -> },
) {
    val context = LocalContext.current
    val all = categories ?: remember { PackIcons.load(context) }
    var query by rememberSaveable { mutableStateOf("") }
    // Índices de traducciones (idioma de la app y, si no es inglés, inglés), fuera del hilo
    // principal; mientras se crean, se busca solo en toki pona.
    val appLanguage = LocalConfiguration.current.locales[0].language
    val byMeaning by produceState(emptyList<GlossIndex>(), all, appLanguage) {
        value = withContext(Dispatchers.Default) {
            val names = all.flatMap { it.icons }.map { it.name }.distinct()
            val local = Glosses.searchIndex(context, names)
            if (appLanguage == Locale.ENGLISH.language) listOf(local)
            else listOf(local, Glosses.searchIndex(context, names, Locale.ENGLISH))
        }
    }
    val results = remember(all, query, byMeaning) {
        if (query.isBlank()) null else search(all, query, byMeaning)
    }
    val total = remember(all) { all.sumOf { it.icons.size } }
    val found = results?.size ?: total

    Scaffold(
        topBar = {
            // Fondo opaco: si no, la rejilla se ve a través del campo de búsqueda al desplazarla.
            Column(Modifier.background(MaterialTheme.colorScheme.surface)) {
                TopAppBar(
                    title = { Text(title) },
                    actions = { TextButton(onClick = onClose) { Text(closeLabel) } },
                )
                OutlinedTextField(
                    value = query,
                    onValueChange = { query = it },
                    placeholder = { Text(stringResource(R.string.search)) },
                    singleLine = true,
                    trailingIcon = if (query.isNotEmpty()) {
                        { TextButton(onClick = { query = "" }) { Text("×") } }
                    } else null,
                    keyboardOptions = KeyboardOptions(
                        capitalization = KeyboardCapitalization.None,
                        autoCorrectEnabled = false,
                        imeAction = ImeAction.Search,
                    ),
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 12.dp)
                        .padding(bottom = 4.dp),
                )
            }
        },
    ) { padding ->
        val dir = LocalLayoutDirection.current
        LazyVerticalGrid(
            columns = GridCells.Adaptive(72.dp),
            contentPadding = PaddingValues(
                start = padding.calculateStartPadding(dir) + 12.dp,
                end = padding.calculateEndPadding(dir) + 12.dp,
                top = padding.calculateTopPadding() + 8.dp,
                bottom = padding.calculateBottomPadding() + 16.dp,
            ),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            leading(query, found)
            if (results != null) {
                items(results, key = { "search:${it.name}" }) { icon ->
                    Tile(label = icon.label, onClick = { onIconClick(icon) }, glossOf = icon.name) {
                        PackIconImage(icon, Modifier.fillMaxWidth())
                    }
                }
            } else {
                // Claves por posición: los títulos de drawable.xml pueden repetirse.
                all.forEachIndexed { i, cat ->
                    header(cat.title, key = "cat:$i")
                    itemsIndexed(cat.icons, key = { j, _ -> "cat:$i:$j" }) { _, icon ->
                        Tile(label = icon.label, onClick = { onIconClick(icon) }, glossOf = icon.name) {
                            PackIconImage(icon, Modifier.fillMaxWidth())
                        }
                    }
                }
            }
        }
    }
}


@Composable
private fun PackIconImage(icon: PackIcon, modifier: Modifier, corner: Int = 14) {
    Image(
        painterResource(icon.resId),
        contentDescription = icon.label,
        modifier = modifier
            .aspectRatio(1f)
            .clip(RoundedCornerShape(corner.dp))
            .background(PackTileBg),
    )
}

private fun LazyGridScope.header(title: String, key: String) {
    item(span = { GridItemSpan(maxLineSpan) }, key = "header:$key") {
        Text(
            title,
            style = MaterialTheme.typography.titleSmall,
            modifier = Modifier.padding(top = 12.dp, bottom = 4.dp),
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun Tile(
    label: String,
    onClick: () -> Unit,
    glossOf: String? = null,
    content: @Composable () -> Unit,
) {
    if (glossOf == null) {
        TileBody(label, onClick, content)
        return
    }
    // Pulsación larga: qué significa cada palabra del icono (glosas de sona Linku).
    val context = LocalContext.current
    val glosses = remember(glossOf) { Glosses.forIcon(context, glossOf) }
    TooltipBox(
        positionProvider = TooltipDefaults.rememberTooltipPositionProvider(TooltipAnchorPosition.Above),
        tooltip = {
            RichTooltip(title = { Text(label) }) { GlossList(glosses) }
        },
        state = rememberTooltipState(isPersistent = true),
        enableUserInput = !glosses.isEmpty,
    ) {
        TileBody(label, onClick, content)
    }
}

/**
 * Glosas del icono: arriba la traducción del compuesto, si la tiene ("teléfono"); luego el texto
 * solo si es una palabra, o "**palabra** — glosa" por línea si son varias.
 */
@Composable
private fun GlossList(glosses: IconGlosses, modifier: Modifier = Modifier) {
    val words = glosses.words
    Column(modifier, verticalArrangement = Arrangement.spacedBy(4.dp)) {
        glosses.meaning?.let {
            Text(it, style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(bottom = 4.dp))
        }
        words.forEach { g ->
            Text(
                if (words.size == 1) AnnotatedString(g.text) else buildAnnotatedString {
                    withStyle(SpanStyle(fontWeight = FontWeight.Bold)) { append(g.word) }
                    append(" — ")
                    append(g.text)
                },
                style = MaterialTheme.typography.bodyMedium,
            )
        }
    }
}

@Composable
private fun TileBody(label: String, onClick: () -> Unit, content: @Composable () -> Unit) {
    Column(
        Modifier
            .clip(RoundedCornerShape(14.dp))
            .clickable(onClick = onClick)
            .padding(2.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        content()
        Text(
            label,
            style = MaterialTheme.typography.labelSmall,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.padding(top = 2.dp),
        )
    }
}
