package dev.josesantosl.tokiponaiconpack.glyph

/**
 * Lo que escribe el usuario, con las mismas reglas que tools/generate_icons.py y la notación
 * de los nombres de glifo de Fairfax:
 *
 *  - `toki`          una palabra
 *  - `ilo tenpo`     automático: anidado si la primera palabra tiene hueco
 *                    ([SitelenLayout.nestHeads]), si no apilado (la primera abajo)
 *  - `ilo-tenpo`     fuerza apilado (`ilo^tenpo`, la notación anterior, también vale)
 *  - `poki+sewi`     fuerza anidado (la segunda palabra pequeña dentro de la primera)
 */
object SitelenExpression {

    /** Expresión ya interpretada: una o dos palabras conocidas y si se pide anidar. */
    data class Parsed(val tokens: List<String>, val nested: Boolean)

    /** null si la expresión no es válida (vacía, más de dos palabras o palabras desconocidas). */
    fun parse(expr: String, layout: SitelenLayout): Parsed? =
        parse(expr, layout.words.keys, layout.nestHeads)

    /** Como [parse] con las palabras conocidas y las que anidan solas (sin Android: para tests). */
    fun parse(expr: String, words: Set<String>, nestHeads: Set<String>): Parsed? {
        val e = expr.trim().lowercase()
        if (e.isEmpty()) return null
        val nested: Boolean
        val tokens: List<String>
        when {
            '+' in e -> { nested = true; tokens = e.split('+') }
            '-' in e || '^' in e -> { nested = false; tokens = e.split('-', '^') }
            else -> {
                tokens = e.split(Regex("\\s+"))
                nested = tokens.size > 1 && tokens[0] in nestHeads
            }
        }
        val clean = tokens.map { it.trim() }
        if (clean.size !in 1..2 || clean.any { it !in words }) return null
        return Parsed(clean, nested)
    }

    /**
     * Etiqueta con la notación de Fairfax a partir del nombre del drawable del pack. En el pack
     * cada par está en su forma automática y el nombre son solo las palabras (`toki_pona`), así
     * que la forma sale de [nestHeads]: `toki_pona` → "toki+pona", `ilo_tenpo` → "ilo-tenpo".
     * Las variantes dibujadas (DRAWN_VARIANTS en tools/generate_icons.py) terminan en un número:
     * `sona_ala_2` → "sona+ala (2)".
     */
    fun labelOf(drawableName: String, nestHeads: Set<String>): String {
        val variant = drawableName.substringAfterLast('_', "").takeIf { it.isNotEmpty() && it.all(Char::isDigit) }
        if (variant != null) {
            return labelOf(drawableName.substringBeforeLast('_'), nestHeads) + " ($variant)"
        }
        val words = drawableName.split('_')
        if (words.size != 2) return words.joinToString(" ")
        return words[0] + (if (words[0] in nestHeads) "+" else "-") + words[1]
    }

    /** Nombre de archivo seguro: "toki pona" -> "toki_pona". */
    fun fileName(expr: String): String =
        expr.trim().lowercase().replace(Regex("[^a-z0-9]+"), "_").trim('_').ifEmpty { "sitelen" }
}
