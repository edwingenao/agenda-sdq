"""Fase 1 de SEO: el HTML publicado trae la lista de eventos sin ejecutar JavaScript (agenda/estatico.py)."""

import json
import re
from datetime import date
from pathlib import Path

from agenda import estatico
from agenda.db import DB
from agenda.export import export_json
from agenda.models import Event

DOCS = Path(__file__).resolve().parent.parent / "docs"
HOY = date(2026, 12, 3)  # jueves


def ev(**kw):
    base = {"id": "x", "date": "2026-12-04", "end": None, "sessions": None, "title": "Concierto", "venue": "Teatro Nacional",
            "zone": "Plaza de la Cultura", "price": None, "price_max": None, "time": "", "srcUrl": "https://fuente.test/a"}
    base.update(kw)
    return base


def plantilla(tmp_path):
    index = tmp_path / "index.html"
    index.write_text('<html><body><div class="wrap" id="app"><!--lista-->\n<p>Cargando</p>\n<!--/lista--></div></body></html>',
                     encoding="utf-8")
    return index


def test_titulos_y_dias_agrupados():
    html = estatico.html_lista([ev(title="Uno"), ev(title="Dos", date="2026-12-05")], HOY)
    assert "<h1>Qué hacer en Santo Domingo</h1>" in html
    assert "<h2>Viernes 4 de diciembre</h2>" in html and "<h2>Sábado 5 de diciembre</h2>" in html
    assert html.count("<article>") == 2
    assert "<h3>Uno</h3>" in html and "Ver fuente original" in html
    assert "Actualizado el 3 de diciembre de 2026" in html


def test_hora_y_precio_por_confirmar():
    html = estatico.html_lista([ev()], HOY)
    assert "Hora por confirmar" in html and "Precio por confirmar" in html
    assert "Gratis" not in html  # nunca gratis sin que la fuente lo diga


def test_formatos_de_hora_y_precio():
    assert estatico.texto_hora(ev(time="20:30")) == "8:30 PM"
    assert estatico.texto_hora(ev(time="09:05")) == "9:05 AM"
    assert estatico.texto_precio(ev(price=0)) == "Gratis"
    assert estatico.texto_precio(ev(price=500)) == "Desde RD$ 500"
    assert estatico.texto_precio(ev(price=1500, price_max=3000)) == "RD$ 1,500 – RD$ 3,000"


def test_rango_sale_una_vez_con_hasta_y_sesiones_por_dia():
    occ = estatico.ocurrencias([ev(id="r", date="2026-11-20", end="2026-12-20"),
                                ev(id="s", date="2026-12-04", sessions=["2026-12-04", "2026-12-06", "2026-12-30"])], HOY)
    dias = [(o[0].isoformat(), o[1]["id"]) for o in occ]
    assert dias == [("2026-12-03", "r"), ("2026-12-04", "s"), ("2026-12-06", "s")]
    assert "Hasta el 20 de diciembre" in estatico.html_lista([ev(date="2026-11-20", end="2026-12-20")], HOY)


def test_fuera_de_la_ventana_no_sale_y_hay_texto_util():
    html = estatico.html_lista([ev(date="2026-12-20"), ev(date="2026-12-01")], HOY)
    assert "<article>" not in html
    assert "No encontramos eventos para los próximos 7 días" in html


def test_escapa_el_texto_de_las_fuentes():
    html = estatico.html_lista([ev(title='<script>alert("x")</script>', venue="Bar & Co", srcUrl='https://a.test/?q="x"')], HOY)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html and "Bar &amp; Co" in html and "&quot;x&quot;" in html


def test_idempotente(tmp_path):
    index = plantilla(tmp_path)
    eventos = [ev(title="Uno")]
    assert estatico.escribir_lista(index, eventos, HOY)
    una = index.read_text(encoding="utf-8")
    estatico.escribir_lista(index, eventos, HOY)
    assert index.read_text(encoding="utf-8") == una
    assert una.count("<!--lista-->") == 1 and "Cargando" not in una


def test_sin_marcadores_avisa_y_no_toca(tmp_path):
    index = tmp_path / "index.html"
    index.write_text("<html><body><div id='app'></div></body></html>", encoding="utf-8")
    avisos = []
    assert not estatico.escribir_lista(index, [ev()], HOY, avisos.append)
    assert index.read_text(encoding="utf-8") == "<html><body><div id='app'></div></body></html>"
    assert avisos and "marcadores" in avisos[0]


def test_sitemap(tmp_path):
    path = tmp_path / "sitemap.xml"
    estatico.escribir_sitemap(path, HOY, ["https://agendasdq.com/hoy/"])
    xml = path.read_text(encoding="utf-8")
    assert "<loc>https://agendasdq.com/</loc><lastmod>2026-12-03</lastmod>" in xml
    assert "<loc>https://agendasdq.com/hoy/</loc>" in xml


def test_export_escribe_lista_y_sitemap_junto_a_events_json(tmp_path):
    plantilla(tmp_path)
    (tmp_path / "CNAME").write_text("agendasdq.com\n", encoding="utf-8")
    db = DB(tmp_path / "a.db")
    db.upsert_event(Event(source="sic", source_name="SIC", url="https://s.test/1", title="Recital", dates=["2026-12-05"],
                          start_time="19:00", venue="Sala", is_free=True), "2026-12-03T10:00:00")
    export_json(db, tmp_path / "events.json", HOY, venues=None)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert '<h3><a href="/evento/recital-2026-12-05/">Recital</a></h3>' in html and "7:00 PM" in html and "Gratis" in html
    assert (tmp_path / "evento" / "recital-2026-12-05" / "index.html").exists()  # Fase 2: página propia
    assert "https://agendasdq.com/evento/recital-2026-12-05/" in (tmp_path / "sitemap.xml").read_text(encoding="utf-8")
    assert (tmp_path / "CNAME").read_text(encoding="utf-8") == "agendasdq.com\n"  # la exportación no toca el dominio


def test_index_publicado_tiene_marcadores_y_cabecera():
    html = (DOCS / "index.html").read_text(encoding="utf-8")
    head = html.split("</head>", 1)[0]
    assert html.count("<!--lista-->") == 1 and html.count("<!--/lista-->") == 1
    assert "<title>Agenda cultural de Santo Domingo: qué hacer hoy y eventos gratis · Agenda SDQ</title>" in head
    assert 'href="/favicon.svg"' in head and 'href="/apple-touch-icon.png"' in head  # absolutas: las páginas de la Fase 2 están en subcarpetas
    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', head, re.S).group(1))
    tipos = {n["@type"] for n in ld["@graph"]}
    assert tipos == {"WebSite", "Organization"}
    assert "SearchAction" not in json.dumps(ld)


def test_archivos_para_buscadores():
    assert "Sitemap: https://agendasdq.com/sitemap.xml" in (DOCS / "robots.txt").read_text(encoding="utf-8")
    assert "agenda" in (DOCS / "404.html").read_text(encoding="utf-8").lower()
    assert (DOCS / "favicon.svg").exists() and (DOCS / "apple-touch-icon.png").exists()
    with open(DOCS / "apple-touch-icon.png", "rb") as f:
        cab = f.read(24)
    assert int.from_bytes(cab[16:20], "big") == 180 and int.from_bytes(cab[20:24], "big") == 180
