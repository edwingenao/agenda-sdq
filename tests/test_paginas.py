"""Fase 2 de SEO: páginas propias por evento, serie, lista y lugar (agenda/paginas.py)."""

import json
import re
from datetime import date

import pytest

from agenda import paginas
from agenda.db import DB
from agenda.export import FrenoPublicacion, export_json
from agenda.models import Event
from agenda.venues import Venues, _parse

HOY = date(2026, 12, 3)  # jueves
AHORA = "2026-12-03T10:00:00"


def sitio(tmp_path):
    (tmp_path / "index.html").write_text(
        '<html><body><div class="wrap" id="app"><!--lista-->\n<!--/lista--></div></body></html>', encoding="utf-8")
    return tmp_path


def evento(**kw):
    base = dict(source="sic", source_name="SIC", url="https://s.test/1", title="Recital de piano", dates=["2026-12-05"],
                start_time="19:00", venue="Sala Uno", is_free=True)
    base.update(kw)
    return Event(**base)


def exportar(tmp_path, *eventos, hoy=HOY, venues=None):
    db = DB(tmp_path / "a.db")
    db.conn.execute("DELETE FROM events")
    for e in eventos:
        db.upsert_event(e, AHORA)
    export_json(db, tmp_path / "events.json", hoy, venues=venues, descartados=set())
    return json.loads((tmp_path / "events.json").read_text(encoding="utf-8"))


def leer(tmp_path, ruta):
    return (tmp_path / ruta.strip("/") / "index.html").read_text(encoding="utf-8")


def jsonld(html):
    return json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))["@graph"]


def test_slugify():
    assert paginas.slugify("Música en la Zona: ¡Año Nuevo!") == "musica-en-la-zona-ano-nuevo"
    assert paginas.slugify("") == "evento"
    largo = paginas.slugify("palabra " * 20)
    assert len(largo) <= 60 and not largo.endswith("-")


def test_url_titulo_mas_fecha_y_pagina_con_datos(tmp_path):
    sitio(tmp_path)
    data = exportar(tmp_path, evento())
    assert data["events"][0]["url"] == "/evento/recital-de-piano-2026-12-05/"
    html = leer(tmp_path, "/evento/recital-de-piano-2026-12-05/")
    assert '<link rel="canonical" href="https://agendasdq.com/evento/recital-de-piano-2026-12-05/">' in html
    assert 'data-ruta="evento"' in html and "noindex" not in html
    assert '<script src="/app.js"></script>' in html
    ld = jsonld(html)[0]
    assert ld["@type"] == "Event" and ld["startDate"] == "2026-12-05T19:00:00-04:00"
    assert ld["isAccessibleForFree"] is True and ld["offers"]["price"] == 0
    assert "https://agendasdq.com/evento/recital-de-piano-2026-12-05/" in (tmp_path / "sitemap.xml").read_text()


def test_el_slug_no_cambia_si_la_fuente_corrige_el_titulo(tmp_path):
    sitio(tmp_path)
    exportar(tmp_path, evento())
    data = exportar(tmp_path, evento(title="Recital de piano (nueva fecha de venta)"))
    assert data["events"][0]["url"] == "/evento/recital-de-piano-2026-12-05/"


def test_el_slug_sigue_cuando_otra_fuente_mas_confiable_lo_publica(tmp_path):
    sitio(tmp_path)
    tix = evento(source="tix", source_name="TIX", url="https://tix.test/9")
    exportar(tmp_path, tix)
    # Ahora también lo publica la sala (gana en SOURCE_PRIORITY): el evento unido cambia de id, no de página.
    sala = evento(source="teatro_nacional", source_name="Teatro Nacional", url="https://tn.test/r", title="Recital de Piano")
    data = exportar(tmp_path, tix, sala)
    assert len(data["events"]) == 1
    assert data["events"][0]["url"] == "/evento/recital-de-piano-2026-12-05/"


def test_dos_eventos_con_el_mismo_titulo_y_fecha_no_chocan(tmp_path):
    sitio(tmp_path)
    data = exportar(tmp_path, evento(), evento(url="https://s.test/2", venue="Otra sala lejos"))
    assert sorted(e["url"] for e in data["events"]) == ["/evento/recital-de-piano-2026-12-05-2/",
                                                       "/evento/recital-de-piano-2026-12-05/"]


def test_sin_hora_ni_precio_no_se_inventan(tmp_path):
    sitio(tmp_path)
    exportar(tmp_path, evento(start_time=None, is_free=None))
    ld = jsonld(leer(tmp_path, "/evento/recital-de-piano-2026-12-05/"))[0]
    assert ld["startDate"] == "2026-12-05"
    assert "offers" not in ld and "isAccessibleForFree" not in ld


def test_precio_con_rango(tmp_path):
    sitio(tmp_path)
    exportar(tmp_path, evento(is_free=False, price_min=500, price_max=1500))
    ld = jsonld(leer(tmp_path, "/evento/recital-de-piano-2026-12-05/"))[0]
    assert ld["offers"] == {"@type": "AggregateOffer", "lowPrice": 500, "highPrice": 1500, "priceCurrency": "DOP",
                            "url": "https://s.test/1"}
    assert "isAccessibleForFree" not in ld


def test_un_evento_por_funcion_en_los_datos_estructurados(tmp_path):
    sitio(tmp_path)
    exportar(tmp_path, evento(dates=["2026-12-05", "2026-12-06", "2026-12-07"]))
    ld = jsonld(leer(tmp_path, "/evento/recital-de-piano-2026-12-05/"))
    assert [x["startDate"][:10] for x in ld] == ["2026-12-05", "2026-12-06", "2026-12-07"]


def test_evento_pasado_queda_con_aviso_y_noindex(tmp_path):
    sitio(tmp_path)
    exportar(tmp_path, evento())
    exportar(tmp_path, hoy=date(2026, 12, 10))
    html = leer(tmp_path, "/evento/recital-de-piano-2026-12-05/")
    assert "Este evento ya pasó." in html and '<meta name="robots" content="noindex">' in html
    assert 'data-ruta="estatica"' in html
    assert "/evento/" not in (tmp_path / "sitemap.xml").read_text()


def test_evento_que_desaparece_antes_de_su_fecha(tmp_path):
    sitio(tmp_path)
    exportar(tmp_path, evento())
    exportar(tmp_path)  # la fuente lo quitó, pero su fecha no ha pasado
    html = leer(tmp_path, "/evento/recital-de-piano-2026-12-05/")
    assert "ya no aparece en la agenda" in html and "noindex" in html


def test_se_borra_un_anio_despues(tmp_path):
    sitio(tmp_path)
    exportar(tmp_path, evento())
    exportar(tmp_path, hoy=date(2028, 1, 1))
    assert not (tmp_path / "evento" / "recital-de-piano-2026-12-05").exists()
    assert json.loads((tmp_path / "paginas.json").read_text())["eventos"] == {}


def serie(fecha, **kw):
    return evento(source="recurring", source_name="Serie", url=f"https://bonye.test/#bonye-domingos-{fecha}",
                  title="Domingos de Bonyé", dates=[fecha], start_time="18:00", **kw)


def test_serie_semanal_tiene_una_sola_pagina(tmp_path):
    sitio(tmp_path)
    data = exportar(tmp_path, serie("2026-12-06"), serie("2026-12-13"))
    assert {e["url"] for e in data["events"]} == {"/serie/domingos-de-bonye/"}
    html = leer(tmp_path, "/serie/domingos-de-bonye/")
    assert "Domingo 6 de diciembre" in html and "Domingo 13 de diciembre" in html
    assert len(jsonld(html)) == 2
    assert not (tmp_path / "evento").exists() or not any((tmp_path / "evento").iterdir())


def test_paginas_de_lista(tmp_path):
    sitio(tmp_path)
    exportar(tmp_path, evento(dates=["2026-12-03"]), evento(url="https://s.test/2", title="Obra", category="Teatro",
                                                           dates=["2026-12-05"], is_free=None))
    hoy, finde = leer(tmp_path, "/hoy/"), leer(tmp_path, "/fin-de-semana/")
    assert "Recital de piano" in hoy and "Obra" not in hoy and 'data-ruta="hoy"' in hoy
    assert "Obra" in finde and "Recital" not in finde  # el finde de un jueves es vie 4 a dom 6
    gratis = leer(tmp_path, "/gratis/")
    assert "Recital de piano" in gratis and "Obra" not in gratis
    teatro = leer(tmp_path, "/teatro-y-danza/")
    assert "Obra" in teatro and 'data-ruta="cat" data-id="teatro"' in teatro
    assert "Acerca de Agenda SDQ" in leer(tmp_path, "/acerca/")


def test_ventana_del_fin_de_semana():
    assert paginas.ventana_finde(date(2026, 12, 3)) == (date(2026, 12, 4), date(2026, 12, 6))
    assert paginas.ventana_finde(date(2026, 12, 5)) == (date(2026, 12, 5), date(2026, 12, 6))
    assert paginas.ventana_finde(date(2026, 12, 6)) == (date(2026, 12, 6), date(2026, 12, 6))


def test_paginas_de_lugares(tmp_path):
    sitio(tmp_path)
    book = Venues([_parse({"id": "sala-uno", "name": "Sala Uno", "aliases": ["Sala Uno"], "zone": "Gazcue"}),
                   _parse({"id": "sala-dos", "name": "Sala Dos", "aliases": ["Sala Dos"]})])
    exportar(tmp_path, evento(), venues=book)
    uno, dos = leer(tmp_path, "/lugares/sala-uno/"), leer(tmp_path, "/lugares/sala-dos/")
    assert "Recital de piano" in uno and "noindex" not in uno
    assert "noindex" in dos
    mapa = (tmp_path / "sitemap.xml").read_text()
    assert "/lugares/sala-uno/" in mapa and "/lugares/sala-dos/" not in mapa
    assert '/lugares/sala-uno/' in leer(tmp_path, "/evento/recital-de-piano-2026-12-05/")


def test_texto_de_las_fuentes_sale_escapado(tmp_path):
    sitio(tmp_path)
    exportar(tmp_path, evento(title='Bar </script><script>alert(1)</script> & Co'))
    data = json.loads((tmp_path / "events.json").read_text())
    html = leer(tmp_path, data["events"][0]["url"])
    assert "<script>alert(1)" not in html


def test_freno_no_publica_si_la_corrida_trae_mucho_menos(tmp_path, monkeypatch):
    sitio(tmp_path)
    muchos = [evento(url=f"https://s.test/{i}", title=f"Evento {i}") for i in range(30)]
    exportar(tmp_path, *muchos)
    with pytest.raises(FrenoPublicacion):
        exportar(tmp_path, *muchos[:5])
    assert json.loads((tmp_path / "events.json").read_text())["count"] == 30  # lo publicado sigue igual
    monkeypatch.setenv("AGENDA_FORZAR_PUBLICACION", "1")
    assert exportar(tmp_path, *muchos[:5])["count"] == 5


def test_sin_index_html_no_genera_paginas(tmp_path):
    data = exportar(tmp_path, evento())
    assert "url" not in data["events"][0]
    assert not (tmp_path / "paginas.json").exists()


def test_exportar_dos_veces_no_cambia_nada(tmp_path):
    sitio(tmp_path)
    exportar(tmp_path, evento(), serie("2026-12-06"), serie("2026-12-13"))
    antes = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file() and p.suffix != ".db" and p.name != "events.json"}
    exportar(tmp_path, evento(), serie("2026-12-06"), serie("2026-12-13"))
    despues = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file() and p.suffix != ".db" and p.name != "events.json"}
    assert antes == despues
