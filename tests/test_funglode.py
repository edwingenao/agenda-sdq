"""Funglode: muestras reales del 3 dic 2026 (API de la agenda y la página de un evento)."""

from datetime import date
from pathlib import Path

from agenda.dedupe import dedupe
from agenda.models import Event
from agenda.sources.funglode import api_links, in_santo_domingo, parse_page

S = Path(__file__).resolve().parent.parent / "samples"
TODAY = date(2026, 12, 3)
URL = "https://funglode.org/agenda/fuerza-visual-unidad-en-la-mirada/"


def _real():
    return (S / "funglode_fuerza_visual.html").read_text(encoding="utf-8")


def _page(tipo="Colectiva", fecha="18/12/2026", hora="7:00 p.m.", ubicacion="Galeria de arte de Funglode", title="Evento"):
    """Página mínima con los mismos widgets que la real."""
    def acf(name, label, value):
        return (f'<div data-settings="{{&quot;acf_field_list&quot;:&quot;{name}&quot;,&quot;acf_type&quot;:&quot;text&quot;}}">'
                f"<div><div><span>{label}</span>{value}</div></div></div>")
    return (f"<html><body><main>{acf('tipo_de_evento', 'Tipo de evento', tipo)}{acf('fecha_evento', 'Fecha', fecha)}"
            f"{acf('hora', 'Hora', hora)}{acf('ubicacion', 'Ubicación', ubicacion)}"
            f'<div data-widget_type="theme-post-title.default"><h3><a href="{URL}">{title}</a></h3></div>'
            f'<div data-widget_type="theme-post-content.default"><p>Texto.</p></div></main></body></html>')


def test_api_lists_links_and_titles():
    links = api_links((S / "funglode_agenda_api.json").read_text(encoding="utf-8"))
    assert links == [
        ("https://funglode.org/agenda/xix-festival-de-cine-global-santo-domingo/", "XIX Festival de Cine Global Santo Domingo"),
        (URL, "Fuerza visual: Unidad en la mirada"),
    ]


def test_real_page_reads_date_time_and_place():
    ev = parse_page(_real(), URL, TODAY)
    assert ev.title == "Fuerza visual: Unidad en la mirada"
    assert ev.dates == ["2026-12-18"] and ev.start_time == "19:00"
    assert ev.venue == "Galeria de arte de Funglode"
    assert ev.category == "Arte"
    assert (ev.is_free, ev.price_min) == (None, None)  # sin precio en el sitio: por confirmar, nunca gratis
    assert ev.needs_review is False  # lugar de Funglode: Santo Domingo
    assert ev.description.startswith("Fecha: jueves 5 de noviembre al 18 de diciembre")
    assert len(ev.description) <= 280


def test_real_page_ignores_other_events_below():
    # «Otros eventos» trae la tarjeta del Festival (28 ene 2027, tipo Festival): no debe mezclarse
    ev = parse_page(_real(), URL, TODAY)
    assert "2027-01-28" not in ev.dates and ev.category == "Arte"


def test_past_event_is_skipped():
    assert parse_page(_real(), URL, date(2026, 12, 19)) is None


def test_academic_types_are_skipped_quietly():
    logs = []
    for tipo in ("Conferencia", "Foro", "Seminario internacional", "Conversatorio"):
        assert parse_page(_page(tipo=tipo), URL, TODAY, log=logs.append) is None
    assert logs == []


def test_unknown_type_is_skipped_and_logged():
    logs = []
    assert parse_page(_page(tipo="Gala benéfica"), URL, TODAY, log=logs.append) is None
    assert logs and "Gala benéfica" in logs[0]


def test_festival_takes_category_from_title():
    ev = parse_page(_page(tipo="Festival", fecha="28/01/2027", ubicacion="Caribbean Cinemas Galería 360",
                          title="XIX Festival de Cine Global Santo Domingo"), URL, TODAY)
    assert ev.category == "Cine" and ev.dates == ["2027-01-28"]


def test_other_city_is_dropped_and_unknown_place_goes_to_review():
    assert parse_page(_page(ubicacion="Centro León, Santiago"), URL, TODAY) is None
    ev = parse_page(_page(ubicacion="Salón Las Américas"), URL, TODAY)
    assert ev is not None and ev.needs_review is True
    assert in_santo_domingo("Auditorio de Funglode") is True


def test_no_time_stays_empty():
    ev = parse_page(_page(hora=""), URL, TODAY)
    assert ev.start_time is None


def test_curated_series_keeps_the_festival_range():
    u = "https://funglode.org/agenda/xix-festival-de-cine-global-santo-domingo/"
    fg = Event(source="funglode", source_name="Funglode", url=u, title="XIX Festival de Cine Global Santo Domingo",
               dates=["2027-01-28"], start_time="19:00", venue="Caribbean Cinemas Galería 360", category="Cine")
    serie = Event(source="recurring", source_name="Series", url=u, title="XIX Festival de Cine Global Santo Domingo",
                  dates=["2027-01-28", "2027-02-03"], category="Cine")
    (m,) = dedupe([fg, serie])
    assert m.event.dates == ["2027-01-28", "2027-02-03"]
    assert m.event.venue == "Caribbean Cinemas Galería 360"
