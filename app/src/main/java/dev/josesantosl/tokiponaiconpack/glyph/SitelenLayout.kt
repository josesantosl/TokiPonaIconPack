package dev.josesantosl.tokiponaiconpack.glyph

import android.content.Context
import android.graphics.RectF
import org.json.JSONArray
import org.json.JSONObject

/**
 * Lo que tools/generate_icons.py aprende de Fairfax HD y deja en assets/sitelen_layout.json,
 * para que el editor componga exactamente como el icon pack.
 *
 * Las cajas están en unidades de fuente con la y hacia arriba, como en la fuente.
 */
class SitelenLayout(
    /** Unidades por em de la fuente. */
    val em: Float,
    /** Centro vertical de la caja de los glifos. */
    val centerY: Float,
    /** Grosor del trazo de la fuente. */
    val stroke: Float,
    /** Palabra -> código UCSUR. */
    val words: Map<String, Int>,
    /** Contenedor -> caja donde va la segunda palabra al anidar. */
    val nest: Map<String, RectF>,
    /** Palabras con hueco que solo anidan si se pide con '+'. */
    val neverNest: Set<String>,
    /**
     * Contenedor -> parte que Fairfax desplaza al anidar (los puntos de sitelen suben por encima
     * de la palabra de dentro): la tinta dentro de la caja se mueve (dx, dy).
     */
    val nestMove: Map<String, NestMove> = emptyMap(),
    /** Contenedor -> caja cuya tinta se quita al anidar (el círculo de dentro de sike). */
    val nestClear: Map<String, RectF> = emptyMap(),
    /** Cajas de un apilado: abajo la primera palabra, arriba la segunda. */
    val stackBottom: RectF,
    val stackTop: RectF,
    /**
     * Palabras que Fairfax acorta abajo de sus apilados (el ilo corto de ilo toki): la forma
     * corta se recorta de un compuesto de Fairfax y la segunda palabra va en [StackHead.top].
     */
    val stackHead: Map<String, StackHead> = emptyMap(),
    /**
     * Palabra -> centro horizontal de su cabeza (unidades de fuente): en los compuestos se centra
     * por ahí y no por toda la tinta (lawa: el óvalo, sin la gorra).
     */
    val heads: Map<String, Float> = emptyMap(),
) {
    /** Palabras que anidan automáticamente (las que tienen hueco). */
    val nestHeads: Set<String> get() = nest.keys - neverNest

    /** Caja (unidades de fuente, y hacia arriba) y desplazamiento de una parte del contenedor. */
    class NestMove(val box: RectF, val dx: Float, val dy: Float)

    /**
     * Forma corta: la tinta dentro de [box] del compuesto de Fairfax «palabra + apilar + [donor]».
     * [top]: caja de la segunda palabra. Unidades de fuente, y hacia arriba.
     */
    class StackHead(val donor: String, val box: RectF, val top: RectF)

    companion object {
        private const val ASSET = "sitelen_layout.json"

        fun load(context: Context): SitelenLayout {
            val json = JSONObject(context.assets.open(ASSET).bufferedReader().use { it.readText() })
            val words = json.getJSONObject("words").let { o ->
                o.keys().asSequence().associateWith { o.getString(it).toInt(16) }
            }
            val nest = json.getJSONObject("nest").let { o ->
                o.keys().asSequence().associateWith { box(o.getJSONArray(it)) }
            }
            val neverNest = json.optJSONArray("neverNest")
                ?.let { a -> (0 until a.length()).map { a.getString(it) }.toSet() }
                .orEmpty()
            val nestMove = json.optJSONObject("nestMove")?.let { o ->
                o.keys().asSequence().associateWith { w ->
                    val a = o.getJSONArray(w)
                    NestMove(box(a), a.getDouble(4).toFloat(), a.getDouble(5).toFloat())
                }
            }.orEmpty()
            val nestClear = json.optJSONObject("nestClear")?.let { o ->
                o.keys().asSequence().associateWith { box(o.getJSONArray(it)) }
            }.orEmpty()
            val stackHead = json.optJSONObject("stackHead")?.let { o ->
                o.keys().asSequence().associateWith { w ->
                    val a = o.getJSONArray(w)
                    StackHead(a.getString(0), box(a.getJSONArray(1)), box(a.getJSONArray(2)))
                }
            }.orEmpty()
            val heads = json.optJSONObject("heads")?.let { o ->
                o.keys().asSequence().associateWith { o.getDouble(it).toFloat() }
            }.orEmpty()
            val stack = json.getJSONArray("stack")
            return SitelenLayout(
                em = json.getDouble("em").toFloat(),
                centerY = json.getDouble("centerY").toFloat(),
                stroke = json.getDouble("stroke").toFloat(),
                words = words,
                nest = nest,
                neverNest = neverNest,
                nestMove = nestMove,
                nestClear = nestClear,
                stackBottom = box(stack.getJSONArray(0)),
                stackTop = box(stack.getJSONArray(1)),
                stackHead = stackHead,
                heads = heads,
            )
        }

        /** [x0, y0, x1, y1] (y hacia arriba) -> RectF(left, top, right, bottom) con la misma y. */
        private fun box(a: JSONArray) = RectF(
            a.getDouble(0).toFloat(), a.getDouble(1).toFloat(),
            a.getDouble(2).toFloat(), a.getDouble(3).toFloat(),
        )
    }
}
