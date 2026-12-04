"""«Publica tu evento»: la página /publica/ y el paso de envíos aprobados a series curadas (agenda/envios.py)."""

import csv
import json
from datetime import date

from agenda import envios, paginas
from agenda.sources.recurring import parse_series

from test_paginas import evento, exportar, leer, sitio

HOY = date(2026, 12, 3)


def test_publica_sin_formulario_queda_fuera_del_sitemap(tmp_path, monkeypatch):
    monkeypatch.setattr(paginas, "FORMULARIO_URL", "")
    sitio(tmp_path)
    exportar(tmp_path, evento())
    html = leer(tmp_path, "/publica/")
    assert "Publica tu evento" in html and "abre pronto" in html and "noindex" in html
    assert "/publica/" not in (tmp_path / "sitemap.xml").read_text()
    assert 'href="/publica/"' in leer(tmp_path, "/acerca/")  # pie y texto de las páginas generadas


def test_publica_con_formulario_enlaza_y_se_indexa(tmp_path, monkeypatch):
    monkeypatch.setattr(paginas, "FORMULARIO_URL", "https://forms.gle/abc123")
    sitio(tmp_path)
    exportar(tmp_path, evento())
    html = leer(tmp_path, "/publica/")
    assert 'href="https://forms.gle/abc123"' in html and "noindex" not in html
    assert "https://agendasdq.com/publica/" in (tmp_path / "sitemap.xml").read_text()


def test_formulario_url_es_de_google_forms():
    url = paginas.FORMULARIO_URL
    assert url == "" or url.startswith(("https://forms.gle/", "https://docs.google.com/forms/"))


def test_la_app_enlaza_publica():
    from pathlib import Path
    js = (Path(__file__).parent.parent / "docs" / "app.js").read_text(encoding="utf-8")
    assert js.count('href="/publica/"') == 2  # botón de la cabecera y pie legal (LEGAL)
    assert "${PUB}</header>" in js and js.count("${CAB}") >= 3


def fila(**kw):
    base = {
        "Marca temporal": "3/12/2026 21:14:05", "Título del evento": "Jazz en el patio", "Fecha": "12/12/2026",
        "Hora de inicio": "8:30:00 p. m.", "Otras fechas y horas": "", "Lugar": "Casa Quien", "Dirección o sector":
        "Ciudad Colonial", "Precio": "De pago", "Monto en RD$": "800 a 1,500", "Categoría": "Música, Literatura u otra cultura",
        "Enlace oficial": "https://www.instagram.com/p/xyz/", "Enlace al flyer": "", "Descripción breve": "Trío en vivo.",
        "¿Quién envía?": "Organizo el evento", "Correo de contacto": "alguien@example.com", "Estado": "Aprobado",
        "Notas de revisión": "",
    }
    base.update(kw)
    return base


def escribir_csv(tmp_path, *filas):
    ruta = tmp_path / "respuestas.csv"
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    return ruta


def test_envio_aprobado_da_una_serie_valida(tmp_path):
    ruta = escribir_csv(tmp_path, fila(), fila(**{"Título del evento": "Otra", "Estado": "Pendiente"}),
                        fila(**{"Título del evento": "Rechazada", "Estado": "Rechazado"}))
    bloques, errores = envios.aprobados(ruta, HOY)
    assert errores == [] and len(bloques) == 1
    b = bloques[0]
    assert b["id"] == "jazz-en-el-patio-2026-12-12" and b["active"] is False
    assert b["pattern"] == {"freq": "dates", "dates": ["2026-12-12"]}
    assert b["start_time"] == "20:30" and b["venue"] == "Casa Quien, Ciudad Colonial"
    assert b["price"] == {"status": "paid", "min": 800, "max": 1500}
    assert b["category"] == ["Música", "Cultura"] and b["confidence"] == "sin_verificar"
    assert "example.com" not in json.dumps(b)  # el correo de contacto nunca sale de la hoja
    serie = parse_series(dict(b, active=True))  # el validador de las series curadas lo acepta
    assert serie.title == "Jazz en el patio"


def test_reglas_honestas_de_hora_y_precio():
    assert envios.hora_24("") is None and envios.hora_24("tarde") is None
    assert envios.hora_24("20:30:00") == "20:30" and envios.hora_24("12:15 a. m.") == "00:15"
    assert envios.precio("Gratis", "") == {"status": "free"}
    assert envios.precio("De pago", "") == {"status": "unconfirmed"}
    assert envios.precio("Todavía no se sabe", "500") == {"status": "unconfirmed"}
    assert envios.fecha_iso("2026-12-05") == "2026-12-05" and envios.fecha_iso("31/2/2026") is None


def test_fila_sin_fecha_legible_es_error(tmp_path):
    ruta = escribir_csv(tmp_path, fila(Fecha="pronto"))
    bloques, errores = envios.aprobados(ruta, HOY)
    assert bloques == [] and "Fila 2" in errores[0]


def test_boton_publica_en_la_cabecera_de_las_paginas(tmp_path, monkeypatch):
    monkeypatch.setattr(paginas, "FORMULARIO_URL", "")
    sitio(tmp_path)
    exportar(tmp_path, evento())
    hoy = leer(tmp_path, "/hoy/")
    assert '<div class="cabeza">' in hoy and '<a class="publica" href="/publica/">' in hoy
    assert '<a class="publica" href="/publica/" aria-current="page">' in leer(tmp_path, "/publica/")


def test_pie_legal_y_privacidad_en_las_paginas(tmp_path):
    sitio(tmp_path)
    exportar(tmp_path, evento())
    for ruta in ("/hoy/", "/acerca/", "/publica/", "/evento/recital-de-piano-2026-12-05/"):
        html = leer(tmp_path, ruta)
        assert "© " in html and "Agenda SDQ · Contacto" in html and f"mailto:{paginas.CONTACTO}" in html
        assert 'href="/privacidad/"' in html
    priv = leer(tmp_path, "/privacidad/")
    assert "no se publica" in priv and "noindex" not in priv
    assert "https://agendasdq.com/privacidad/" in (tmp_path / "sitemap.xml").read_text()
    assert "Agenda SDQ · Contacto" in (tmp_path / "index.html").read_text()  # lista estática de la portada


def test_la_app_lleva_el_pie_legal_en_cada_pantalla():
    from pathlib import Path
    js = (Path(__file__).parent.parent / "docs" / "app.js").read_text(encoding="utf-8")
    assert f'const CONTACTO="{paginas.CONTACTO}"' in js  # mismo correo en la app y en las páginas
    assert js.count("${LEGAL}") == 6  # Hoy y Calendario y Guardados, en celular y en escritorio
