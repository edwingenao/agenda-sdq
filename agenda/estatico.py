"""Contenido que los buscadores leen sin ejecutar JavaScript (Fase 1 de SEO, 26 nov 2026).

El sitio carga events.json con JavaScript; para un buscador, docs/index.html solo decía «Cargando la agenda…».
Aquí se escribe dentro de index.html, entre <!--lista--> y <!--/lista-->, la lista de eventos de hoy y los próximos
7 días, agrupada por día y con las mismas reglas que el sitio (hora y precio por confirmar, «Hasta» en los rangos).
El JavaScript reemplaza el contenido de #app al cargar, así que en el navegador no cambia nada.

También se regenera docs/sitemap.xml, con la portada y las páginas de la Fase 2 (agenda/paginas.py). Si el evento
tiene página propia (`url`), su título enlaza a ella.
"""

from __future__ import annotations

import html
import re
from datetime import date, timedelta
from pathlib import Path

SITIO = "https://agendasdq.com/"
DIAS_VENTANA = 7  # hoy y los 7 días siguientes
INICIO, FIN = "<!--lista-->", "<!--/lista-->"

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]  # date.weekday()


# Correo de contacto del sitio (Edwin, 4 dic 2026: «por ahora»). Va en el pie de todas las páginas y en /privacidad/;
# en la app está repetido en CONTACTO de docs/app.js.
CONTACTO = "edwingenao@gmail.com"


def pie_legal(anio: int | None = None) -> str:
    """Pie de todas las páginas: derechos, contacto, de dónde salen los datos y enlaces (igual que LEGAL en docs/app.js)."""
    anio = anio or date.today().year
    return (f'<p class="legal">© {anio} Agenda SDQ · Contacto: <a href="mailto:{CONTACTO}">{CONTACTO}</a><br>'
            "Los datos de cada evento vienen de su fuente (el lugar, el organizador o la boletería): confirma fecha, hora "
            "y precio ahí antes de ir.<br>"
            '<a href="/acerca/">Acerca de</a> · <a href="/privacidad/">Privacidad</a> · '
            '<a href="/publica/">Publica tu evento</a></p>')


def _e(texto) -> str:
    return html.escape(str(texto or ""), quote=True)


def nombre_dia(d: date) -> str:
    return f"{DIAS[d.weekday()].capitalize()} {d.day} de {MESES[d.month - 1]}"


def _pesos(n: int) -> str:
    return "RD$ " + f"{n:,}"


def texto_precio(ev: dict) -> str:
    """Igual que el sitio: gratis solo si la fuente lo dice (price == 0); vacío o dudoso = por confirmar."""
    p, pmax = ev.get("price"), ev.get("price_max")
    if p == 0:
        return "Gratis"
    if isinstance(p, int) and p > 0:
        if pmax and pmax != p:
            return f"{_pesos(p)} – {_pesos(pmax)}"
        return f"Desde {_pesos(p)}"
    return "Precio por confirmar"


def texto_hora(ev: dict) -> str:
    t = ev.get("time") or ""
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", t)
    if not m:
        return "Hora por confirmar"  # nunca se inventa una hora
    h, mi = int(m.group(1)), m.group(2)
    return f"{(h + 11) % 12 + 1}:{mi} {'AM' if h < 12 else 'PM'}"


def ocurrencias(eventos: list[dict], hoy: date, dias: int = DIAS_VENTANA) -> list[tuple[date, dict, str | None]]:
    """(día, evento, fecha de cierre) de cada evento entre hoy y hoy + `dias`, como los expande el sitio.

    Sesiones sueltas: una entrada por sesión. Rango sin sesiones: una sola vez (el día que empieza, o hoy si ya empezó)
    con «Hasta», porque la fuente no dice qué días hay función.
    """
    fin = hoy + timedelta(days=dias)
    out = []
    for ev in eventos:
        try:
            inicio = date.fromisoformat(ev["date"])
            cierre = date.fromisoformat(ev["end"]) if ev.get("end") else None
            sesiones = [date.fromisoformat(s) for s in ev.get("sessions") or []]
        except (KeyError, TypeError, ValueError):
            continue
        if sesiones:
            out += [(s, ev, None) for s in sesiones if hoy <= s <= fin]
        elif cierre and cierre > inicio:
            dia = hoy if inicio < hoy <= cierre else inicio
            if hoy <= dia <= fin:
                out.append((dia, ev, ev["end"]))
        elif hoy <= inicio <= fin:
            out.append((inicio, ev, None))
    # Primero los que tienen hora, como en el sitio.
    out.sort(key=lambda o: (o[0], 0 if o[1].get("time") else 1, o[1].get("time") or "", o[1].get("title") or ""))
    return out


def _articulo(dia: date, ev: dict, cierre: str | None) -> str:
    lugar = ev.get("venue") or "Lugar por confirmar"
    if ev.get("zone"):
        lugar += f", {ev['zone']}"
    cuando = f"{nombre_dia(dia)} · {texto_hora(ev)}"
    if cierre:
        c = date.fromisoformat(cierre)
        cuando += f" · Hasta el {c.day} de {MESES[c.month - 1]}"
    partes = [
        "<article>",
        (f'<h3><a href="{_e(ev["url"])}">{_e(ev.get("title"))}</a></h3>' if ev.get("url")
         else f"<h3>{_e(ev.get('title'))}</h3>"),
        f"<p>{_e(cuando)}</p>",
        f"<p>{_e(lugar)}</p>",
        f"<p>{_e(texto_precio(ev))}</p>",
    ]
    if ev.get("srcUrl"):
        partes.append(f'<p><a href="{_e(ev["srcUrl"])}" rel="noopener">Ver fuente original</a></p>')
    partes.append("</article>")
    return "".join(partes)


def bloque_dias(occ: list[tuple[date, dict, str | None]]) -> list[str]:
    """Las ocurrencias agrupadas por día: una <section> con su <h2> por día."""
    trozos, dia_actual = [], None
    for dia, ev, cierre in occ:
        if dia != dia_actual:
            if dia_actual is not None:
                trozos.append("</section>")
            trozos.append(f"<section><h2>{_e(nombre_dia(dia))}</h2>")
            dia_actual = dia
        trozos.append(_articulo(dia, ev, cierre))
    if dia_actual is not None:
        trozos.append("</section>")
    return trozos


def html_lista(eventos: list[dict], hoy: date) -> str:
    """Bloque HTML que va entre los marcadores. Todo texto de las fuentes sale escapado."""
    occ = ocurrencias(eventos, hoy)
    trozos = [
        '<div class="estatico">',
        "<h1>Qué hacer en Santo Domingo</h1>",
        "<p>Agenda cultural de Santo Domingo: música, teatro, arte y planes gratis en un solo lugar, "
        "con eventos tomados de teatros, museos, centros culturales y ticketeras, actualizada cada día.</p>",
    ]
    if not occ:
        trozos.append("<p>No encontramos eventos para los próximos 7 días. Vuelve mañana: la agenda se actualiza "
                      "cada día.</p>")
    trozos += bloque_dias(occ)
    trozos.append(f"<p>Actualizado el {hoy.day} de {MESES[hoy.month - 1]} de {hoy.year}. Los datos vienen de cada "
                  "fuente: confirma fecha, hora y precio en la fuente original antes de ir.</p>")
    trozos.append(pie_legal(hoy.year))
    trozos.append("</div>")
    return "\n".join(trozos)


def escribir_lista(index: Path, eventos: list[dict], hoy: date, log=None) -> bool:
    """Reemplaza lo que haya entre los marcadores. Idempotente; si faltan los marcadores, avisa y no toca el archivo."""
    texto = index.read_text(encoding="utf-8")
    i, j = texto.find(INICIO), texto.find(FIN)
    if i < 0 or j < i:
        if log:
            log(f"AVISO: {index} no tiene los marcadores {INICIO} y {FIN}; no se escribió la lista para buscadores")
        return False
    nuevo = texto[: i + len(INICIO)] + "\n" + html_lista(eventos, hoy) + "\n" + texto[j:]
    if nuevo != texto:
        index.write_text(nuevo, encoding="utf-8")
    return True


def escribir_sitemap(path: Path, hoy: date, urls: list[str] | None = None) -> None:
    """sitemap.xml con la portada y las URLs que se pasen (la Fase 2 agregará páginas por evento y por lugar)."""
    todas = [SITIO] + [u for u in (urls or []) if u != SITIO]
    filas = "".join(f"  <url><loc>{_e(u)}</loc><lastmod>{hoy.isoformat()}</lastmod></url>\n" for u in todas)
    path.write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + filas + "</urlset>\n",
                    encoding="utf-8")


def publicar(docs: Path, eventos: list[dict], hoy: date, log=None, urls: list[str] | None = None) -> None:
    """Escribe la lista en docs/index.html y regenera docs/sitemap.xml. Sin index.html (pruebas), no hace nada."""
    index = docs / "index.html"
    if not index.exists():
        return
    escribir_lista(index, eventos, hoy, log)
    escribir_sitemap(docs / "sitemap.xml", hoy, urls)
