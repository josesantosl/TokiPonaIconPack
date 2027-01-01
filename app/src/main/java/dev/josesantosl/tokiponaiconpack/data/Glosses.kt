package dev.josesantosl.tokiponaiconpack.data

import android.annotation.SuppressLint
import android.content.Context
import android.content.res.Configuration
import java.text.Normalizer
import java.util.Locale

/** Una palabra del icono con su glosa en el idioma de la app (de sona Linku, CC BY-SA 4.0). */
data class Gloss(val word: String, val text: String)

/**
 * Lo que significa un icono: [meaning] es la traducción del compuesto entero, si la tiene
 * ("ilo_toki" -> "teléfono"); [words], la glosa de cada palabra.
 */
data class IconGlosses(val meaning: String?, val words: List<Gloss>) {
    val isEmpty get() = meaning == null && words.isEmpty()
}

/** Glosas de res/values(-xx)/glosses.xml, mantenidas con tools/generate_glosses.py. */
object Glosses {

    @SuppressLint("DiscouragedApi") // los nombres vienen del pack; ver res/raw/keep.xml
    fun forIcon(context: Context, drawableName: String): IconGlosses {
        val res = context.resources
        fun gloss(key: String): String? =
            res.getIdentifier("gloss_$key", "string", context.packageName)
                .takeIf { it != 0 }?.let(res::getString)
        val words = wordsOf(drawableName)
        return IconGlosses(
            meaning = if (words.size > 1) gloss(words.joinToString("_")) else null,
            words = words.mapNotNull { w -> gloss(w)?.let { Gloss(w, it) } },
        )
    }

    /**
     * Índice para buscar iconos por su traducción: la del compuesto entero o, si el icono es
     * una sola palabra, su glosa. Los compuestos sin traducción propia no entran (si no,
     * buscar "ojo" devolvería todos los compuestos con *lukin*). Con [locale], en ese idioma.
     */
    @SuppressLint("DiscouragedApi")
    fun searchIndex(context: Context, names: Collection<String>, locale: Locale? = null): GlossIndex {
        val res = locale?.let {
            context.createConfigurationContext(
                Configuration(context.resources.configuration).apply { setLocale(it) },
            ).resources
        } ?: context.resources
        val cache = HashMap<String, String?>()
        fun gloss(key: String): String? = if (cache.containsKey(key)) cache[key] else
            res.getIdentifier("gloss_$key", "string", context.packageName)
                .takeIf { it != 0 }?.let(res::getString).also { cache[key] = it }
        return GlossIndex(
            names.mapNotNull { name ->
                gloss(wordsOf(name).joinToString("_"))?.let { name to GlossIndex.items(it) }
            }.toMap(),
        )
    }

    /** "ilo_toki" -> ilo, toki; quita el sufijo de variante ("kala_2", "meli2" -> kala, meli). */
    fun wordsOf(drawableName: String): List<String> {
        val base = drawableName.substringAfterLast('_', "")
            .takeIf { it.isNotEmpty() && it.all(Char::isDigit) }
            ?.let { drawableName.substringBeforeLast('_') }
            ?: drawableName
        // Las variantes de la fuente (meli2, mije2) tienen la glosa de su palabra.
        return base.split('_').filter { it.isNotEmpty() }.map { it.trimEnd(Char::isDigit).ifEmpty { it } }
    }
}

/**
 * Traducciones ya normalizadas por icono: cada acepción ("teléfono", "cámara fotográfica")
 * en minúsculas, sin tildes y con espacios simples, para buscar "cafe" y encontrar "café".
 */
class GlossIndex(private val items: Map<String, List<String>>) {

    /**
     * 0 = alguna acepción es justo la búsqueda; 1 = alguna palabra empieza por ella
     * ("tel" -> "teléfono"); null = no coincide. [query] tiene que venir de [fold].
     */
    fun rank(name: String, query: String): Int? {
        val list = items[name] ?: return null
        return when {
            query in list -> 0
            list.any { " $it".contains(" $query") } -> 1
            else -> null
        }
    }

    companion object {
        private val Marks = Regex("\\p{Mn}+")
        private val NonWord = Regex("[^\\p{L}\\p{N}]+")
        private val ItemSeparators = Regex("[,;/()]")

        fun fold(text: String): String =
            Normalizer.normalize(text.lowercase(), Normalizer.Form.NFD)
                .replace(Marks, "").replace(NonWord, " ").trim()

        fun items(gloss: String): List<String> =
            gloss.split(ItemSeparators).map(::fold).filter { it.isNotEmpty() }
    }
}
