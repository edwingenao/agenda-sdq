"""Revista Mercado con dos notas reales (13 y 20 nov 2026, recortadas a sus datos) y respuestas del modelo escritas a mano.

Las pruebas no llaman a la API: la extracción se sustituye por una función falsa. Lo que se prueba es qué notas se leen
y lo que el adaptador hace con la respuesta: contrastarla con la nota y aplicar las reglas del producto.
"""

import json
import sys
import types
from datetime import date
from pathlib import Path

import httpx
import pytest

from agenda import llm
from agenda.db import DB
from agenda.dedupe import SOURCE_PRIORITY, dedupe
from agenda.http import Fetcher
from agenda.models import Event
from agenda.sources import SOURCES
from agenda.sources.revista_mercado import (
    RevistaMercado, _time_in_text, agenda_notes, article, build_events, event_blocks, is_agenda_title)

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
POSTS = json.loads((SAMPLES / "revistamercado_posts.json").read_text(encoding="utf-8"))
PLANES = (SAMPLES / "revistamercado_planes_20nov.html").read_text(encoding="utf-8")
TEATRO = (SAMPLES / "revistamercado_teatro_nacional_13nov.html").read_text(encoding="utf-8")
BASE = "https://revistamercado.do/lifestyle/experiencias/"
PLANES_URL = BASE + ("los-planes-magicos-que-podras-disfrutar-en-santo-domingo-este-fin-de-semana-conciertos-y-teatro/")
TEATRO_URL = BASE + ("teatro-nacional-en-noviembre-y-diciembre-los-espectaculos-que-vienen-y-cuanto-cuestan-las-boletas/")
NOW = "2026-11-20T12:00:00+00:00"


def item(title, dates, city="Santo Domingo", **kw):
    return {"title": title, "city": city, "venue": "", "dates": dates, "start_time": "", "category": "Cultura",
            "is_free": None, "price_min": None, "price_max": None, "description": "", **kw}


# Lo que el modelo podría devolver para cada nota, con trampas a propósito.
PLANES_OUT = [
    item("Merengue de Oro Fest", ["2026-11-21", "2026-11-22"], category="Música", is_free=False, price_min=1200),
    item("Pochy Familia e Hildemaro", ["2026-11-21"], start_time="21:00", venue="Hard Rock Cafe Santo Domingo",
         is_free=True, price_min=1200),  # ni gratis ni RD$1,200: el precio es del Merengue de Oro
    item("Aaron 21: Alma Rosa", ["2026-11-21"], start_time="19:00"),  # la nota dice 8:00
    item("Las Juanas", ["2026-11-21"], start_time="20:30", venue="Sala Ravelo, Teatro Nacional", category="Teatro"),
    item("La Persona Deprimida", ["2026-11-21", "2026-11-22"], venue="Casa de Teatro", category="Teatro",
         is_free=False, price_min=1200),
    item("Nena’s Show", ["2026-11-20", "2026-11-21"], start_time="19:30", price_min=2100, is_free=False),
    item("Concierto inventado por el modelo", ["2026-11-21"]),
    item("Merengue de Oro Fest", ["2026-11-21"], city="Punta Cana"),
]
TEATRO_OUT = [
    item("La Ciguapa", ["2026-11-13", "2026-11-15"], category="Danza", price_min=2500, price_max=3000),
    item("Todo Hollywood Vol. 2", ["2026-11-28"], start_time="20:30", price_min=2000, price_max=5000),
    item("Natalia Jiménez", ["2026-11-29"], price_min=5500, price_max=12000),
    item("Sinfónico Encuentro de Talento", ["2026-11-18"], price_min=500),
    item("Brito", ["2026-12-04", "2026-12-06"], venue="Sala Ravelo, Teatro Nacional", category="Teatro", price_min=1500),
    item("Vicente García Sinfónico", ["2026-12-18", "2026-12-19"], venue="Sala Carlos Piantini, Teatro Nacional",
         category="Música", price_min=3405, price_max=6760),
    item("Recital de Navidad de Allegro", ["2026-12-06"], venue="Sala Aida Bonnelly de Díaz, Teatro Nacional",
         category="Música", price_min=1050),
    item("Recital de Fin de Año", ["2026-12-19"], venue="Sala Aida Bonnelly de Díaz, Teatro Nacional",
         category="Música", price_min=2000, price_max=2500),
]


def built(out, html, url, today):
    text, headline, _ = article(html)
    return {e.title: e for e in build_events(out, url, text, today, headline)}


def planes(today=date(2026, 11, 20)):
    return built(PLANES_OUT, PLANES, PLANES_URL, today)


def teatro(today=date(2026, 11, 13)):
    return built(TEATRO_OUT, TEATRO, TEATRO_URL, today)


# --- qué notas se leen ---


def test_only_agenda_notes_are_kept_from_the_real_category():
    titles = [t for t, _ in agenda_notes(POSTS)]
    assert [t[:38] for t in titles] == [
        "Los planes mágicos que podrás disfruta",
        "Teatro Nacional en noviembre y diciemb",
        "Alejandro Sanz en Santo Domingo este s",
        "Del ballet a las bandas sonoras, los e",
        "¿Cuándo son los conciertos de bandas s",
        "Exposiciones de arte gratis en Santo D",
    ]


@pytest.mark.parametrize("title, ok", [
    ("Conciertos en República Dominicana este fin de semana", True),
    ("Qué hacer en Santo Domingo y Punta Cana", True),
    ("Conciertos en Punta Cana: fechas y boletas", False),  # solo otra ciudad
    ("¿Qué ver en el cine en RD? Estrenos, películas y horarios de cartelera", False),
    ("Los estrenos de Netflix para este fin de semana", False),
    ("Grammy 2027: Raye y Rosalía lideran las nominaciones", False),
])
def test_title_filter(title, ok):
    assert is_agenda_title(title) is ok


def test_article_reads_the_json_ld():
    text, headline, published = article(PLANES)
    assert headline.startswith("Los planes mágicos") and published == date(2026, 11, 20)
    assert "Merengue de Oro Fest" in text and "Te puede interesar" not in text
    assert article("<html><body>sin datos</body></html>") == ("", "", None)


def test_contact_data_is_not_sent_to_the_api():
    body = "Reservas: ana@example.com o (809) 555-0100. Entrada RD$500."
    html = f'<script type="application/ld+json">{json.dumps({"@type": "NewsArticle", "articleBody": body})}</script>'
    text = article(html)[0]
    assert "@" not in text and "555" not in text and "RD$500" in text


# --- reglas sobre lo que propone el modelo ---


def test_only_santo_domingo_and_only_what_the_note_says():
    evs = planes()
    assert len(evs) == 6 and "Concierto inventado por el modelo" not in evs
    for e in evs.values():
        assert e.needs_review and e.source == "revista_mercado" and e.url.startswith(PLANES_URL + "#")
    assert built([item("Las Juanas", ["2026-11-21"], city="Santiago"), item("Las Juanas", ["2026-11-21"], city="")],
                 PLANES, PLANES_URL, date(2026, 11, 20)) == {}


def test_price_must_be_in_the_events_own_block():
    evs = planes()
    assert (evs["Merengue de Oro Fest"].is_free, evs["Merengue de Oro Fest"].price_min) == (False, 1200)
    assert (evs["Pochy Familia e Hildemaro"].is_free, evs["Pochy Familia e Hildemaro"].price_min) == (None, None)
    assert evs["La Persona Deprimida"].price_min == 1200 and evs["Nena’s Show"].price_min == 2100


def test_prices_of_the_theatre_season():
    prices = {t: (e.price_min, e.price_max) for t, e in teatro().items()}
    assert prices == {
        "La Ciguapa": (2500, 3000), "Todo Hollywood Vol. 2": (2000, 5000), "Natalia Jiménez": (5500, 12000),
        "Sinfónico Encuentro de Talento": (500, None), "Brito": (1500, None),
        "Vicente García Sinfónico": (3405, 6760), "Recital de Navidad de Allegro": (1050, None),
        "Recital de Fin de Año": (2000, 2500),
    }


def test_foreign_currency_is_not_a_price_in_pesos():
    evs = build_events([item("Gala X", ["2026-11-21"], price_min=50)], PLANES_URL, "Gala X\nLa entrada cuesta US$50.",
                       date(2026, 11, 20))
    assert evs[0].price_min is None and evs[0].is_free is None


def test_free_only_if_the_block_says_so():
    text = "Muestra Azul en la galería\nEntrada: Gratuita\nMuestra Roja en el museo\nAbre a las 9:00 a. m."
    out = [item("Muestra Azul", ["2026-11-21"], is_free=True), item("Muestra Roja", ["2026-11-21"], is_free=True)]
    azul, roja = build_events(out, PLANES_URL, text, date(2026, 11, 20))
    assert (azul.is_free, azul.price_min) == (True, 0)
    assert (roja.is_free, roja.price_min) == (None, None)


def test_time_is_kept_only_if_the_block_gives_it():
    evs = planes()
    assert evs["Pochy Familia e Hildemaro"].start_time == "21:00" and evs["Las Juanas"].start_time == "20:30"
    assert evs["Aaron 21: Alma Rosa"].start_time is None
    assert _time_in_text("20:00", "a las 8 de la noche") and _time_in_text("20:00", "8 p. m.")
    assert not _time_in_text("20:00", "18:00") and not _time_in_text("20:00", "del 8 al 10")


def test_past_events_are_dropped_and_running_ones_keep_their_dates():
    evs = teatro(today=date(2026, 12, 5))
    assert set(evs) == {"Brito", "Vicente García Sinfónico", "Recital de Navidad de Allegro", "Recital de Fin de Año"}
    assert evs["Brito"].dates == ["2026-12-04", "2026-12-06"]
    assert planes(today=date(2026, 12, 3)) == {}


def test_single_event_note_uses_the_whole_text():
    text = "El cantante llega el sábado.\n¿A qué hora es?\nA las 9:00 p. m.\n¿Cuánto cuestan las boletas?\nVIP – RD$7,500"
    assert "7,500" in event_blocks(["Alejandro Sanz"], text, "Alejandro Sanz en Santo Domingo")["Alejandro Sanz"]


def test_bad_model_output_is_ignored():
    assert build_events([None, "texto", {"title": ""}, item("Las Juanas", ["el sábado"])], PLANES_URL,
                        article(PLANES)[0], date(2026, 11, 20)) == []


def test_merges_with_the_theatres_own_listing():
    """Los mismos eventos, como los publica el Teatro Nacional (docs/events.json del 3 dic), no se repiten."""
    def tn(title, dates, venue):
        return Event(source="teatro_nacional", source_name="Teatro Nacional", url="https://tn/" + title, title=title,
                     dates=dates, venue=venue)
    official = [
        tn("Brito", ["2026-12-04", "2026-12-06"], "Sala José de Jesus Ravelo, Teatro Nacional"),
        tn("Recital de Navidad", ["2026-12-06"], "Sala Aida Bonnelly de Díaz, Teatro Nacional"),
        tn("Vicente García Sinfónico", ["2026-12-18", "2026-12-19"], "Sala Carlos Piantini, Teatro Nacional"),
        tn("Recital de Fin de Año", ["2026-12-19"], "Sala Aida Bonnelly de Díaz, Teatro Nacional"),
    ]
    merged = dedupe(official + list(teatro(today=date(2026, 12, 3)).values()))
    assert len(merged) == 4 and all(m.event.source == "teatro_nacional" for m in merged)


# --- la fuente completa ---


def _source(db, pages, logs, extract, today=date(2026, 11, 20)):
    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\n")
        if req.url.path == "/wp-json/wp/v2/posts":
            assert req.url.params["categories"] == "40" and req.url.params["after"] == "2026-10-30T00:00:00"
            return httpx.Response(200, json=pages["posts"])
        body = pages.get(str(req.url))
        return httpx.Response(200, text=body) if body is not None else httpx.Response(404)

    fetcher = Fetcher(transport=httpx.MockTransport(handler), sleep=lambda s: None, clock=lambda: 0.0)
    src = RevistaMercado(fetcher, db, today, NOW, log=logs.append)
    src.extract = extract
    return src


def _post(title, link):
    return {"id": 1, "date": "2026-11-20T16:00:00", "link": link, "title": {"rendered": title}}


TWO = [_post("Los planes de este fin de semana", PLANES_URL), _post("Teatro Nacional en noviembre", TEATRO_URL)]


def fake_extract(text, url, today, title="", published=None):
    return PLANES_OUT if url == PLANES_URL else TEATRO_OUT


def test_run_without_the_key_publishes_nothing_and_says_why(monkeypatch):
    monkeypatch.setenv("AGENDA_LLM", "1")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    logs = []
    assert _source(DB(":memory:"), {}, logs, fake_extract).run() == []
    assert any("desactivada" in line for line in logs)


def test_run_without_useful_notes_does_not_fail(monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: True)
    logs = []
    pages = {"posts": [_post("Aqua Splash es el color Pantone de 2027", BASE + "pantone/")]}
    assert _source(DB(":memory:"), pages, logs, fake_extract).run() == []
    assert any("ninguna nota de agenda" in line for line in logs)


def test_run_does_not_pay_twice_even_if_the_sidebar_changes(monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: True)
    calls, logs, db = [], [], DB(":memory:")

    def extract(text, url, today, title="", published=None):
        calls.append((url, published))
        return fake_extract(text, url, today)

    pages = {"posts": TWO, PLANES_URL: PLANES, TEATRO_URL: TEATRO}
    assert len(_source(db, pages, logs, extract).run()) == 6 + 6  # La Ciguapa (hasta el 15) y el Encuentro de Talento (18) ya pasaron
    assert calls == [(PLANES_URL, date(2026, 11, 20)), (TEATRO_URL, date(2026, 11, 13))]
    pages[PLANES_URL] = PLANES.replace("<body>", "<body>Otra noticia del día")
    assert _source(db, pages, logs, extract).run() == [] and len(calls) == 2


def test_one_failing_note_does_not_lose_the_others(monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: True)
    logs = []
    pages = {"posts": TWO, PLANES_URL: PLANES}  # la segunda nota da 404
    assert len(_source(DB(":memory:"), pages, logs, fake_extract).run()) == 6
    with pytest.raises(httpx.HTTPStatusError):  # si fallan todas, la corrida debe enterarse
        _source(DB(":memory:"), {"posts": TWO}, logs, fake_extract).run()


def test_unusable_extraction_is_retried_next_time(monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: True)
    db, logs, pages = DB(":memory:"), [], {"posts": TWO[:1], PLANES_URL: PLANES}
    assert _source(db, pages, logs, lambda *a, **k: None).run() == []
    assert len(_source(db, pages, logs, fake_extract).run()) == 6


def test_registered_just_before_recurring():
    assert SOURCES["revista_mercado"] is RevistaMercado
    assert SOURCE_PRIORITY.index("revista_mercado") == SOURCE_PRIORITY.index("recurring") - 1


# --- llm.extract_events con un cliente de Anthropic falso (sin red) ---


def _fake_anthropic(monkeypatch, text, stop_reason="end_turn"):
    sent = {}

    def create(**kwargs):
        sent.update(kwargs)
        return types.SimpleNamespace(stop_reason=stop_reason, content=[types.SimpleNamespace(type="text", text=text)])

    client = types.SimpleNamespace(messages=types.SimpleNamespace(create=create))
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=lambda: client))
    monkeypatch.setenv("AGENDA_LLM", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-de-prueba")
    return sent


def test_extract_events_asks_for_structured_output_and_gives_the_publication_date(monkeypatch):
    sent = _fake_anthropic(monkeypatch, '{"events": [{"title": "X"}]}')
    assert llm.extract_events("texto", PLANES_URL, date(2026, 12, 3), "Planes", date(2026, 11, 20)) == [{"title": "X"}]
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert "publicada el 2026-11-20 (Planes)" in sent["messages"][0]["content"]


def test_extract_events_rejects_truncated_answers(monkeypatch):
    _fake_anthropic(monkeypatch, '{"events": [', stop_reason="max_tokens")
    assert llm.extract_events("texto", PLANES_URL, date(2026, 11, 20)) is None
