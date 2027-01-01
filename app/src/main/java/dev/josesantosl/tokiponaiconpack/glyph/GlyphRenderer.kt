package dev.josesantosl.tokiponaiconpack.glyph

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PorterDuff
import android.graphics.PorterDuffXfermode
import android.graphics.RectF
import androidx.core.content.res.ResourcesCompat
import dev.josesantosl.tokiponaiconpack.R
import kotlin.math.min

/**
 * Dibuja palabras de sitelen pona con la fuente Fairfax HD incluida en la app, componiendo
 * igual que tools/generate_icons.py:
 *
 *  - si la fuente trae el compuesto (palabra + U+F1996 escalar / U+F1995 apilar + palabra),
 *    se usa tal cual;
 *  - si no, la segunda palabra va en la caja que la fuente usa en ese contenedor (anidado) o
 *    las dos en las mitades de un apilado, escaladas sin deformar y con el trazo devuelto al
 *    grosor de la fuente ([SitelenLayout]).
 *
 * Las coordenadas internas son unidades de fuente (textSize = em) con la y hacia abajo.
 */
class GlyphRenderer(context: Context) {

    val layout = SitelenLayout.load(context)
    private val em = layout.em

    private val textPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = ResourcesCompat.getFont(context, R.font.fairfax_pona_hd)
        textSize = em
    }

    /** true si la expresión es una o dos palabras que la fuente conoce. */
    fun isValid(expr: String): Boolean = SitelenExpression.parse(expr, layout) != null

    /**
     * Piezas del glifo dentro de un cuadrado de [size]×[size], centrado y con la caja em
     * ocupando [safeRatio] del lado (misma escala para todos: el trazo tiene el mismo grosor).
     * Cada pieza se adelgaza (o engorda, [netOffset]) en su capa y luego se juntan: hacerlo
     * sobre el conjunto borraría el contorno de una pieza encima de la otra donde se cruzan,
     * igual que en tools/generate_icons.py. [Part.grow] va en px del lienzo.
     */
    fun iconParts(expr: String, size: Float, safeRatio: Float = DEFAULT_SAFE_RATIO): List<Part>? {
        val parts = fontParts(expr) ?: return null
        val bounds = RectF().also { Path().apply { parts.forEach { p -> addPath(p.path) } }.computeBounds(it, true) }
        if (bounds.isEmpty) return null
        val s = scale(size, safeRatio)
        val m = Matrix().apply {
            setScale(s, s)
            // Horizontal: centrado por la tinta. Vertical: centrado por la caja de los glifos.
            postTranslate(size / 2 - bounds.centerX() * s, size / 2 + layout.centerY * s)
        }
        return parts.map { p -> Part(Path(p.path).apply { transform(m) }, p.grow * s) }
    }

    /**
     * Desplazamiento neto del contorno de [part], en px del lienzo por lado: positivo = borrar
     * (adelgazar) un trazo del doble de ancho sobre el contorno; negativo = añadirlo (engordar
     * una pieza reducida). [thin] en unidades de fuente quitadas por lado.
     */
    fun netOffset(part: Part, size: Float, thin: Float, safeRatio: Float = DEFAULT_SAFE_RATIO): Float =
        thin * scale(size, safeRatio) - part.grow

    fun renderBitmap(
        expr: String,
        sizePx: Int,
        style: GlyphStyle,
        safeRatio: Float = DEFAULT_SAFE_RATIO,
    ): Bitmap? {
        val size = sizePx.toFloat()
        val parts = iconParts(expr, size, safeRatio) ?: return null
        val ink = style.foreground or 0xFF000000.toInt()
        val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = ink }
        return Bitmap.createBitmap(sizePx, sizePx, Bitmap.Config.ARGB_8888).also { bmp ->
            val canvas = Canvas(bmp)
            style.background?.let { canvas.drawColor(it) }
            // Capa del glifo con la opacidad del color: las piezas se solapan sin oscurecerse.
            val glyph = canvas.saveLayerAlpha(null, style.foreground ushr 24)
            for (p in parts) {
                // Una capa por pieza: su borrado solo afecta a ella, no al fondo ni a la otra.
                val layer = canvas.saveLayer(null, null)
                canvas.drawPath(p.path, fill)
                val net = netOffset(p, size, style.thin, safeRatio)
                if (net != 0f) canvas.drawPath(p.path, edgePaint(net).apply { color = ink })
                canvas.restoreToCount(layer)
            }
            canvas.restoreToCount(glyph)
        }
    }

    private fun scale(size: Float, safeRatio: Float) = size * safeRatio / em

    /**
     * Trazo sobre el contorno para un desplazamiento [net] ([netOffset]): borra si es positivo,
     * pinta si es negativo. Inglete ([ERODE_MITER_LIMIT]) al borrar, no redondo: en los ángulos
     * interiores (punta de waso, V de pali) la unión redonda deja un arco de tinta y la esquina
     * sale más gruesa que la línea.
     */
    private fun edgePaint(net: Float) = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 2f * kotlin.math.abs(net)
        strokeJoin = Paint.Join.MITER
        strokeMiter = if (net > 0f) ERODE_MITER_LIMIT else GROW_MITER_LIMIT
        strokeCap = Paint.Cap.BUTT
        if (net > 0f) xfermode = PorterDuffXfermode(PorterDuff.Mode.CLEAR)
    }

    // -- composición ---------------------------------------------------------------------

    /** Piezas del glifo o compuesto, sin juntar (un glifo que trae la fuente es una sola). */
    private fun fontParts(expr: String): List<Part>? {
        val parsed = SitelenExpression.parse(expr, layout) ?: return null
        val chars = parsed.tokens.map { String(Character.toChars(layout.words.getValue(it))) }
        if (chars.size == 1) return listOf(Part(textPath(chars[0])))

        val (a, bWord) = parsed.tokens
        // ¿La fuente trae el compuesto? Entonces es un solo glifo, con el avance de uno.
        val seq = chars[0] + (if (parsed.nested) SCALE else STACK) + chars[1]
        if (textPaint.measureText(seq) < textPaint.measureText(chars[0]) * 1.5f) return listOf(Part(textPath(seq)))

        // Pedir anidar en una palabra sin hueco: se apila (como en el pack).
        val box = if (parsed.nested) layout.nest[a] else null
        val head = layout.stackHead[a]
        return if (box != null) {
            listOf(Part(container(a, chars[0])), piece(bWord, chars[1], box))
        } else if (head != null) {
            listOf(Part(shortForm(chars[0], head)), piece(bWord, chars[1], head.top))
        } else {
            listOf(piece(a, chars[0], layout.stackBottom), piece(bWord, chars[1], layout.stackTop))
        }
    }

    /** Glifo(s) de [text] en la posición de la fuente (origen en la línea base, y hacia abajo). */
    private fun textPath(text: String) = Path().also { textPaint.getTextPath(text, 0, text.length, 0f, 0f, it) }

    /**
     * Glifo del contenedor [word] listo para anidar: con las partes que Fairfax desplaza en sus
     * compuestos ([SitelenLayout.nestMove]) ya desplazadas.
     */
    private fun container(word: String, char: String): Path {
        val p = textPath(char)
        layout.nestClear[word]?.let { c ->
            // Como en el pack: fuera la tinta que queda dentro del hueco (el círculo de sike).
            p.op(Path().apply {
                addRect(c.left - 1, -c.bottom - 1, c.right + 1, -c.top + 1, Path.Direction.CW)
            }, Path.Op.DIFFERENCE)
        }
        val move = layout.nestMove[word] ?: return p
        // La caja, con la y hacia abajo como el trazado del texto (y un margen de 1 unidad).
        val r = Path().apply {
            addRect(move.box.left - 1, -move.box.bottom - 1, move.box.right + 1, -move.box.top + 1,
                Path.Direction.CW)
        }
        val inside = Path().apply { op(p, r, Path.Op.INTERSECT) }
        inside.offset(move.dx, -move.dy)
        return Path().apply {
            op(p, r, Path.Op.DIFFERENCE)
            op(inside, Path.Op.UNION)
        }
    }

    /** Forma corta de la palabra de abajo, recortada del compuesto de Fairfax [SitelenLayout.StackHead.donor]. */
    private fun shortForm(char: String, head: SitelenLayout.StackHead): Path {
        val donor = String(Character.toChars(layout.words.getValue(head.donor)))
        val r = Path().apply {
            addRect(head.box.left - 1, -head.box.bottom - 1, head.box.right + 1, -head.box.top + 1,
                Path.Direction.CW)
        }
        return Path().apply { op(textPath(char + STACK + donor), r, Path.Op.INTERSECT) }
    }

    /**
     * Glifo suelto [word] escalado sin deformar dentro de [box] (unidades de fuente, y hacia arriba).
     * [Part.grow] es lo que hay que engordarlo por lado para devolver el trazo al grosor de la
     * fuente, como hace Fairfax en sus compuestos. No se engorda aquí: engordar y luego
     * adelgazar crea aristas minúsculas donde las líneas se tocan (la X de moli con su círculo)
     * y el inglete del adelgazado las convierte en cortes; se aplica un solo desplazamiento neto
     * ([netOffset]) al contorno de la fuente.
     */
    private fun piece(word: String, char: String, box: RectF): Part {
        val p = textPath(char)
        val g = RectF().also { p.computeBounds(it, true) }
        // La caja, con la y hacia abajo como el trazado del texto.
        val b = RectF(box.left, -box.bottom, box.right, -box.top)
        // Centro horizontal: el de la tinta, o el de la cabeza ([SitelenLayout.heads], lawa sin
        // la gorra), con la escala justa para que quepa entero centrado ahí.
        val ax = layout.heads[word] ?: g.centerX()
        val half = maxOf(ax - g.left, g.right - ax)
        val k = min(b.width() / (2 * half), b.height() / g.height())
        p.transform(Matrix().apply {
            setScale(k, k)
            postTranslate(b.centerX() - ax * k, b.centerY() - g.centerY() * k)
        })
        // El trazo escalado mide stroke·k. Negativo si se amplía (lili, pequeño, en la caja de
        // arriba): entonces [netOffset] adelgaza de más para volver al grosor de la fuente.
        return Part(p, layout.stroke * (1 - k) / 2)
    }

    /**
     * Pieza de un compuesto: [path] con el contorno de la fuente y [grow] lo que hay que
     * engordarla por lado (unidades de fuente al componer; px del lienzo en [iconParts]).
     */
    class Part(val path: Path, val grow: Float = 0f)

    companion object {
        /** Controles UCSUR para pedir a la fuente un compuesto apilado o escalado (anidado). */
        private const val STACK = "󱦕"   // U+F1995
        private const val SCALE = "󱦖"   // U+F1996
        /** Igual que MITER_LIMIT en tools/generate_icons.py: cubre ángulos de hasta ~11°. */
        const val ERODE_MITER_LIMIT = 10f
        /** Inglete al engordar las piezas reducidas (como Font.grown en tools/generate_icons.py). */
        const val GROW_MITER_LIMIT = 4f
        /** Igual que SAFE / VIEWPORT en tools/generate_icons.py. */
        const val DEFAULT_SAFE_RATIO = 0.78f
        /** Para iconos adaptativos (108dp con zona segura de 66dp). */
        const val ADAPTIVE_SAFE_RATIO = 0.52f
    }
}
