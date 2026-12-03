"""Hasta 2 categorías por evento: la principal y una segunda de otro chip (de la fuente o del título)."""

from agenda.dedupe import dedupe
from agenda.models import Event, second_category


def ev(title, category, source="x", category2=None, url=None):
    return Event(source=source, source_name=source, url=url or f"https://{source}.test/{title}", title=title,
                 dates=["2026-12-09"], start_time="18:00", venue="Casa Libros", category=category, category2=category2)


def test_segunda_categoria_sale_del_titulo():
    assert ev("Vino & Tinta", "Arte").categories == ["Arte", "Gastronomía"]
    assert ev("Social Brunch Party", "Música").categories == ["Música", "Gastronomía"]


def test_no_repite_el_mismo_chip():
    assert ev("Noche de danza y teatro", "Teatro").categories == ["Teatro"]  # Danza va en el chip de Teatro
    assert ev("Ciclo de cine", "Cultura").categories == ["Cultura"]


def test_el_teatro_musical_sigue_siendo_solo_teatro():
    assert second_category("Teatro musical: Annie", "Teatro") is None


def test_solo_el_titulo_cuenta_no_la_descripcion():
    e = ev("Recital de poesía", "Música")
    e.description = "Habrá degustación de vinos."
    assert e.categories == ["Música"]


def test_la_fuente_manda_sobre_lo_deducido():
    assert ev("Domingos de Bonyé", "Música", category2="Cultura").categories == ["Música", "Cultura"]


def test_to_public_publica_cats_y_conserva_cat():
    pub = ev("Vino & Tinta", "Arte").to_public()
    assert pub["cat"] == "Arte" and pub["cats"] == ["Arte", "Gastronomía"]


def test_al_unir_repetidos_se_conserva_la_segunda():
    a = ev("Concierto de jazz", "Música", source="teatro_nacional", url="https://a.test/1")
    b = ev("Concierto de jazz", "Música", source="jazz_en_dominicana", category2="Gastronomía", url="https://b.test/1")
    out = dedupe([a, b])
    assert len(out) == 1 and out[0].event.categories == ["Música", "Gastronomía"]


def test_series_curadas_usan_la_segunda_categoria():
    from datetime import date

    from agenda.sources import recurring
    serie = {"id": "s1", "title": "Domingos de prueba", "pattern": {"freq": "weekly", "weekday": "domingo"},
             "venue": "Un lugar", "category": ["Música", "Gastronomía"], "price": {"status": "free"},
             "sources": [{"name": "x", "url": "https://example.com/x"}], "confidence": "listado",
             "last_confirmed": "2026-10-06"}
    res = recurring.collect({"series": [serie]}, today=date(2026, 10, 6))
    assert res.events and all(e.categories == ["Música", "Gastronomía"] for e in res.events)
