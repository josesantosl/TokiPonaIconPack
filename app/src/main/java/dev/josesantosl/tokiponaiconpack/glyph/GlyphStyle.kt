package dev.josesantosl.tokiponaiconpack.glyph

import androidx.annotation.ColorInt
import dev.josesantosl.tokiponaiconpack.BuildConfig

/**
 * Estilo con el que se dibuja un glifo.
 *
 * @param thin cuánto se adelgaza el trazo, en unidades de fuente quitadas por cada lado
 *             (0 = grosor original de Fairfax HD, cuyo trazo mide [FONT_STROKE]).
 */
data class GlyphStyle(
    @param:ColorInt val foreground: Int,
    @param:ColorInt val background: Int?,
    val thin: Float = DEFAULT_THIN,
) {
    companion object {
        /** Grosor del trazo de Fairfax HD (unidades de fuente); FONT_STROKE en el script. */
        const val FONT_STROKE = 80f
        /** Mismo valor que THIN / THIN_LIGHT en tools/generate_icons.py, para que coincida con el pack. */
        val DEFAULT_THIN = if (BuildConfig.DARK_UI) 25f else 22f
        /** Lo más fino: deja un trazo de 16 unidades (un 20 %). */
        const val MAX_THIN = 32f
        /** Como los iconos del flavor: blanco sobre oscuro (dark) o pimeja sobre walo (light). */
        val Default = if (BuildConfig.DARK_UI) {
            GlyphStyle(foreground = 0xFFFFFFFF.toInt(), background = 0xFF1B1B1F.toInt())
        } else {
            GlyphStyle(foreground = 0xFF1B1B1F.toInt(), background = 0xFFF6F1E7.toInt())
        }
    }
}
