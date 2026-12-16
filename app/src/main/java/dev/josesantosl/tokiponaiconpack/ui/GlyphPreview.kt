package dev.josesantosl.tokiponaiconpack.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.Paint
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.asComposePath
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import dev.josesantosl.tokiponaiconpack.glyph.GlyphRenderer
import kotlin.math.abs

/**
 * Dibuja la expresión con la fuente. [thin] adelgaza el trazo (unidades de fuente por lado);
 * [background] null = transparente.
 */
@Composable
fun GlyphPreview(
    renderer: GlyphRenderer,
    expr: String,
    foreground: Color,
    background: Color?,
    modifier: Modifier = Modifier,
    thin: Float = 0f,
) {
    Box(
        modifier
            .aspectRatio(1f)
            .then(if (background != null) Modifier.background(background) else Modifier)
    ) {
        Box(
            Modifier
                .fillMaxSize()
                // Capa propia con la opacidad del color: las piezas se solapan sin oscurecerse.
                .graphicsLayer {
                    compositingStrategy = CompositingStrategy.Offscreen
                    alpha = foreground.alpha
                }
                .drawWithCache {
                    val side = size.minDimension
                    val ink = foreground.copy(alpha = 1f)
                    val layerPaint = Paint()
                    val bounds = Rect(Offset.Zero, size)
                    // Cada pieza con su desplazamiento neto: borrar (>0, adelgazar) o pintar
                    // (<0, engordar una pieza reducida) un trazo sobre su contorno.
                    val parts = renderer.iconParts(expr, side).orEmpty().map { p ->
                        val net = renderer.netOffset(p, side, thin)
                        val edge = if (net == 0f) null else Stroke(
                            width = 2f * abs(net),
                            miter = if (net > 0f) GlyphRenderer.ERODE_MITER_LIMIT else GlyphRenderer.GROW_MITER_LIMIT,
                            join = StrokeJoin.Miter,
                            cap = StrokeCap.Butt,
                        )
                        Triple(p.path.asComposePath(), edge, net > 0f)
                    }
                    onDrawBehind {
                        // Una capa por pieza del compuesto: su borrado (BlendMode.Clear) solo
                        // afecta a ella, no a la otra pieza donde se cruzan.
                        for ((path, edge, erase) in parts) {
                            drawIntoCanvas { it.saveLayer(bounds, layerPaint) }
                            drawPath(path, ink)
                            edge?.let { s ->
                                if (erase) drawPath(path, Color.Black, style = s, blendMode = BlendMode.Clear)
                                else drawPath(path, ink, style = s)
                            }
                            drawIntoCanvas { it.restore() }
                        }
                    }
                }
        )
    }
}
