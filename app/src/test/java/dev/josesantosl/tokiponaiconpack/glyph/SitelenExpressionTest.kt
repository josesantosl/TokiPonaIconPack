package dev.josesantosl.tokiponaiconpack.glyph

import dev.josesantosl.tokiponaiconpack.glyph.SitelenExpression.Parsed
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SitelenExpressionTest {

    // Lo mínimo de sitelen_layout.json: unas palabras y unos contenedores (los que tienen hueco).
    private val words = setOf(
        "ilo", "tenpo", "toki", "pona", "sitelen", "tawa", "lipu", "tomo", "jan", "poki",
        "mani", "sona", "lawa", "kalama", "esun", "sewi", "linluwi", "en",
    )
    private val nestHeads = setOf("toki", "sitelen", "lipu", "tomo", "jan", "poki", "mani", "sona")

    private fun p(expr: String) = SitelenExpression.parse(expr, words, nestHeads)
    private fun nested(a: String, b: String) = Parsed(listOf(a, b), nested = true)
    private fun stacked(a: String, b: String) = Parsed(listOf(a, b), nested = false)

    @Test fun singleWord() = assertEquals(Parsed(listOf("linluwi"), false), p("linluwi"))

    @Test fun nestedHeadsAreAutomatic() {
        assertEquals(nested("toki", "pona"), p("toki pona"))
        assertEquals(nested("sitelen", "tawa"), p("sitelen tawa"))
        assertEquals(nested("lipu", "tenpo"), p("Lipu  Tenpo"))
        assertEquals(nested("tomo", "tawa"), p("tomo tawa"))
        assertEquals(nested("jan", "pona"), p("jan pona"))
        assertEquals(nested("poki", "mani"), p("poki mani"))
        assertEquals(nested("sona", "pona"), p("sona pona"))
    }

    @Test fun wordsWithoutHollowStack() {
        assertEquals(stacked("pona", "kalama"), p("pona kalama"))
        assertEquals(stacked("esun", "ilo"), p("esun ilo"))
        assertEquals(stacked("lawa", "pona"), p("lawa pona"))
        assertEquals(stacked("ilo", "tenpo"), p("ilo tenpo"))
    }

    @Test fun explicitOperatorsWin() {
        assertEquals(stacked("toki", "pona"), p("toki-pona"))
        assertEquals(nested("poki", "sewi"), p("poki + sewi"))
        assertEquals(nested("pona", "kalama"), p("pona+kalama"))
    }

    @Test fun caretStillStacks() = assertEquals(stacked("toki", "pona"), p("toki^pona"))

    @Test fun packLabelsComeFromTheWords() {
        fun l(name: String) = SitelenExpression.labelOf(name, nestHeads)
        assertEquals("toki", l("toki"))
        // Un solo icono por par, en su forma automática: dentro si la primera tiene hueco.
        assertEquals("toki+pona", l("toki_pona"))
        assertEquals("lipu+tenpo", l("lipu_tenpo"))
        assertEquals("ilo-tenpo", l("ilo_tenpo"))
        assertEquals("ilo-en", l("ilo_en"))
        assertEquals("tomo+en", l("tomo_en"))
        // Variantes dibujadas: número al final.
        assertEquals("sona+ala (2)", l("sona_ala_2"))
        assertEquals("toki (2)", l("toki_2"))
    }

    @Test fun invalid() {
        assertNull(p(""))
        assertNull(p("ilo toki pona"))
        assertNull(p("toki!"))
        assertNull(p("toki kxyz"))
        assertNull(p("ilo-toki-pona"))
    }

    @Test fun fileName() = assertEquals("poki_sewi_1", SitelenExpression.fileName("poki+sewi:1"))
}
