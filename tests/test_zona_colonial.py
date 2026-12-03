from datetime import date

from agenda.dedupe import dedupe
from agenda.models import Event
from agenda.sources.zona_colonial import clean_venue, parse_listing

TODAY = date(2026, 11, 24)


def card(title, month, day, price, venue=None, time="20:00", slug=None, day_end=None):
    """Tarjeta como la de zonacolonial.do/actividades (24 nov 2026): mes y día en líneas aparte."""
    slug = slug or title.lower().replace(" ", "-")
    when = f"{day}-{day_end}" if day_end else f"{day}"
    iso = f"2026-{11:02d}-{day:02d}"
    lugar = f"<p>{venue}</p>" if venue else ""
    return f"""<div class="ehm-event-card" data-date="{iso}">
      <a href="https://zonacolonial.do/actividad/{slug}/"><img src="x.jpg"></a>
      <div><span>{month}</span><span>{when}</span></div>
      <h3><a href="https://zonacolonial.do/actividad/{slug}/">{title}</a></h3>
      <div><span>PRECIO</span><span>{price}</span></div>
      {lugar}
      <button data-date="{iso}" data-title="{title}" data-time="{time}">Agendar</button>
      <a href="https://maps.example/x">Ver Mapa</a>
    </div>"""


def listing(*cards):
    return "<html><body><main>" + "".join(cards) + "</main></body></html>"


def parse(*cards):
    return parse_listing(listing(*cards), "https://zonacolonial.do/actividades/", TODAY)


def test_unknown_venue_is_read_not_the_month_label():
    ev = parse(card("HERMINIA EN LA GRUTA", "NOV", 25, "$200",
                    "Sala de teatro La Gruta (La Gruta de Anacaona Teatro, Zona Colonial, Santo Domingo) • Zona Colonial, Santo Domingo"))[0]
    assert ev.venue == "Sala de teatro La Gruta"
    assert ev.start_time == "20:00" and ev.price_min == 200


def test_card_without_venue_leaves_it_empty():
    ev = parse(card("Descubre Santo Domingo Subterraneo", "NOV", 27, "$1300", None, "09:30"))[0]
    assert ev.venue == ""  # nunca "NOV" ni "PRECIO"


def test_day_range_is_published_once_with_end_date():
    ev = parse(card("III Congreso para la Reunificación de la Hispanidad", "NOV", 25, "$", "Biblioteca Nacional", day_end=28))[0]
    assert ev.dates == ["2026-11-25", "2026-11-28"]


def test_clean_venue_keeps_street_addresses_whole():
    assert clean_venue("Calle Arzobispo Meriño #110, Zona Colonial, Santo Domingo. • Zona Colonial, Santo Domingo").startswith("Calle Arzobispo")
    assert clean_venue("Museo del Ámbar, Ciudad Colonial, Santo Domingo • Zona Colonial, Santo Domingo").startswith("Museo del Ámbar")


def _zc(title, venue, price=1300, time="09:30"):
    return Event(source="zona_colonial", source_name="Zona Colonial", url=f"https://zonacolonial.do/{title}", title=title,
                 dates=["2026-11-27"], start_time=time, venue=venue, price_min=price, price_max=price)


def test_same_tour_with_two_names_is_merged_when_one_card_has_no_venue():
    out = dedupe([_zc("Descubre Santo Domingo Subterraneo", ""),
                  _zc("ALCANTARILLA DE LAS ATARAZANAS REALES", "Museo del Ámbar, Ciudad Colonial, Santo Domingo")])
    assert len(out) == 1


def test_different_paid_events_same_time_with_known_venues_stay_separate():
    a = _zc("Concierto A", "Casa de Teatro", 1000, "20:00")
    b = _zc("Obra B", "Museo del Ámbar", 1000, "20:00")
    assert len(dedupe([a, b])) == 2
    c = _zc("Taller C", "", 1000, "10:00")
    assert len(dedupe([a, c])) == 2  # otra hora
    d = _zc("Cine D", "", 0, "20:00")
    e = _zc("Charla E", "", 0, "20:00")
    assert len(dedupe([d, e])) == 2  # gratis sin lugar: no basta


def test_listed_total_reads_the_count_the_page_announces():
    from agenda.sources.zona_colonial import listed_total

    assert listed_total('<span class="font-bold" id="ehm-active-count">31</span> eventos') == 31
    assert listed_total("<html></html>") is None


def test_site_category_gastronomia_wins_over_title_words():
    html = card("Beaujolais Nouveau 2026", "NOV", 26, "$1000", "Patio de la Alianza Francesa").replace(
        'class="ehm-event-card"', 'class="ehm-event-card" data-categories="gastronomia"')
    assert parse(html)[0].category == "Gastronomía"


# --- Muestra real del 3 dic 2026: la insignia pasó a "3 Dic" y la fecha se lee de data-date ---

from pathlib import Path

SAMPLE_DIC = Path(__file__).resolve().parent.parent / "samples" / "zonacolonial_actividades.html"


def _dic():
    from agenda.sources.zona_colonial import LIST_URL

    return {e.title: e for e in parse_listing(SAMPLE_DIC.read_text(encoding="utf-8"), LIST_URL, date(2026, 12, 3))}


def test_real_dic_2026_reads_all_20_cards():
    evs = _dic()
    assert len(evs) == 20  # antes de este cambio: 0
    assert all(e.dates[0] in ("2026-12-03", "2026-12-04", "2026-12-05") for e in evs.values())


def test_real_dic_2026_time_price_and_venue():
    evs = _dic()
    trova = evs["NUEVA TROVA CON PP BERNAL: DESDE CUBA"]
    assert (trova.dates, trova.start_time, trova.is_free, trova.price_min) == (["2026-12-03"], "22:00", False, 1000)
    assert trova.venue == "Casa de Teatro" and trova.zone == "Ciudad Colonial"
    assert trova.category == "Música"
    desde = evs["SHALIM Y DOS/VEINTISÉIS: TRIBUTO A MANÁ"]
    assert (desde.is_free, desde.price_min) == (False, 500)  # "Desde $500"
    custodia = evs["CONFERENCIA: «LA CUSTODIA: ARTE Y DEVOCIÓN»"]
    assert custodia.is_free is True and custodia.venue == "Museo de la Catedral" and custodia.start_time == "19:30"
    # "• Santo Domingo" también se quita del lugar, y el paréntesis con la dirección
    assert evs["Bodas de Sangre en Casa de Teatro · 3 de diciembre"].venue == "Casa de Teatro"
    assert evs["Noches de Arte y Tradición (Edición Navidad) — En el marco de la Noche Larga de Museos"].venue == "Academia de Ciencias"


def test_real_dic_2026_no_time_and_no_amount_stay_unknown():
    evs = _dic()
    expo = evs["EXPOSICIÓN: «ARQUEOLOGÍA DEL CONECTAR» DE CARMEN TALAVERA · 3 DE DICIEMBRE"]
    assert expo.start_time is None  # data-time vacío: nunca se inventa
    turi = evs["TURIZONEANDO 2026 EN LA CIUDAD COLONIAL"]
    assert (turi.is_free, turi.price_min) == (None, None)  # "Precio $" sin monto (data-price="0"): por confirmar


def test_real_dic_2026_zone_only_when_the_place_says_colonial():
    evs = _dic()
    violin = evs["Un Violín en Navidad con Pedro Ubiera"]  # Casa de España, Autopista 30 de Mayo
    assert violin.zone == ""
    assert evs["CONSUMIENDO RAP CON BANDA VOL. 2"].zone == "Ciudad Colonial"


def test_real_dic_2026_announced_total_is_more_than_the_cards():
    from agenda.sources.zona_colonial import listed_total

    assert listed_total(SAMPLE_DIC.read_text(encoding="utf-8")) == 72


def test_card_with_end_date_attribute_is_a_range():
    html = """<div class="ehm-event-card" data-date="2026-12-10" data-date-end="2026-12-13">
      <a href="https://zonacolonial.do/actividad/feria/"><h3>Feria del libro infantil</h3></a>
      <span>Entrada</span><span>Gratis</span>
      <button class="ehm-add-cal" data-title="Feria del libro infantil" data-date="2026-12-10" data-time=""
        data-location="Plaza de España • Zona Colonial, Santo Domingo">Agendar</button></div>"""
    ev = parse_listing(html, "https://zonacolonial.do/actividades/", date(2026, 12, 11))[0]
    assert ev.dates == ["2026-12-10", "2026-12-13"]  # sigue vigente aunque empezó ayer
    assert ev.venue == "Plaza de España" and ev.start_time is None
