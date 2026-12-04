"""Páginas propias para buscadores y para compartir (Fase 2 de SEO, dic 2026).

Cada exportación escribe en docs/:

- /evento/<título>-<aaaa-mm-dd>/  una página por evento ya unido (todas sus funciones), con datos estructurados `Event`.
- /serie/<título>/                una por serie curada que se repite (Domingos de Bonyé), con sus próximas fechas.
- /hoy/, /fin-de-semana/, /gratis/ y una por chip (/musica/, /teatro-y-danza/, /arte/, /gastronomia/, /cultura/).
- /lugares/<id>/                  una por lugar de agenda/venues.json.
- /acerca/                        qué es la agenda, de dónde salen los datos y sus reglas.
- /privacidad/                    qué datos se usan (sin rastreo; el correo del formulario no se publica).
- /publica/                       «Publica tu evento»: el criterio de la agenda y el enlace al formulario (FORMULARIO_URL).

Las URLs, una vez publicadas, no cambian (decisión de Edwin, 3 dic 2026: «título + fecha»). El slug se calcula la
primera vez que aparece el evento y se guarda en docs/paginas.json junto con las claves (`id`) de todas las fuentes que
lo publican: si la fuente corrige el título o el evento se une con otra fuente, se busca por cualquiera de esas claves y
se reusa el mismo slug. Un evento con varias funciones usa la fecha de la primera.

Un evento que ya pasó conserva su página con «Este evento ya pasó», `noindex` y fuera del sitemap. Uno que todavía no
pasó pero ya no sale en la agenda (cancelado, o la fuente lo quitó) dice eso mismo. Las entradas se borran (y su
página) un año después de su última fecha.

Todas las páginas cargan /app.css y /app.js. En las de lista y en la de un evento vigente, la app toma el control en ese
mismo estado (`data-ruta` en #app); en las demás, el HTML se queda como está.
"""

from __future__ import annotations

import json
import re
import shutil
import unicodedata
from datetime import date, timedelta
from hashlib import sha1
from pathlib import Path

from agenda import estatico
from agenda.estatico import CONTACTO, MESES, SITIO, _e, nombre_dia, pie_legal, texto_hora, texto_precio

REGISTRO = "paginas.json"
DIAS_LISTA = 60  # ventana de las páginas de gratis y de cada chip
DIAS_RETENCION = 365  # una entrada se borra un año después de su última fecha
MAX_FUNCIONES_LD = 20  # funciones por página en los datos estructurados

# Formulario «Publica tu evento» (Google Forms, dic 2026). Las respuestas llegan a una hoja de Google que se revisa a mano
# antes de publicar nada (ver «Eventos enviados por el público» en AgendaSDQ.md). Mientras esté vacío, /publica/ explica
# el criterio, dice que el formulario abre pronto y queda `noindex` y fuera del sitemap.
FORMULARIO_URL = "https://docs.google.com/forms/d/e/1FAIpQLSdr4AlP9rekFvNszY_p3dwlz4si5b6vPjMs9cgsAHFTtv9CKw/viewform"

# Categoría del scraper -> chip del sitio (igual que MAPCAT en docs/app.js). Clave del chip en la app, URL, nombre.
CHIPS = {
    "musica": ("musica", "Música"),
    "teatro": ("teatro-y-danza", "Teatro y danza"),
    "arte": ("arte", "Arte"),
    "gastronomia": ("gastronomia", "Gastronomía"),
    "cultura": ("cultura", "Cultura"),
}
CHIP_DE = {"Música": "musica", "Gastronomía": "gastronomia", "Teatro": "teatro", "Danza": "teatro", "Arte": "arte",
           "Cine": "cultura", "Literatura": "cultura", "Cultura": "cultura"}

_SERIE = re.compile(r"#(.+)-(\d{4}-\d{2}-\d{2})$")  # url de una ocurrencia de serie curada (no los rangos)
_GUARDAR = ("id", "date", "end", "sessions", "title", "venue", "zone", "address", "venueId", "cat", "cats", "price",
            "price_max", "time", "description", "ticketUrl", "srcName", "srcUrl", "sources")


# ---------------------------------------------------------------- slugs ---

def slugify(texto: str, largo: int = 60) -> str:
    """Minúsculas, sin acentos, palabras separadas por guiones; corta en una palabra entera."""
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    if len(t) > largo:
        t = t[:largo].rsplit("-", 1)[0]
    return t or "evento"


def clave_fuente(source: str, url: str) -> str:
    """La misma clave que Event.key: así se reconoce la publicación de cada fuente."""
    return sha1(f"{source}|{url}".encode()).hexdigest()[:16]


def id_serie(ev: dict) -> str | None:
    if ev.get("source") != "recurring":
        return None
    m = _SERIE.search(ev.get("srcUrl") or "")
    return m.group(1) if m else None


def chips(ev: dict) -> list[str]:
    out = []
    for c in [ev.get("cat")] + list(ev.get("cats") or []):
        k = CHIP_DE.get(c or "", "cultura")
        if k not in out:
            out.append(k)
    return out[:2]


# ------------------------------------------------------------- registro ---

class Registro:
    """docs/paginas.json: slug -> datos de la última vez que se vio, y de qué claves de fuente viene."""

    def __init__(self, path: Path):
        self.path = Path(path)
        data = {}
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8"))
        self.eventos: dict[str, dict] = data.get("eventos", {})
        self.series: dict[str, dict] = data.get("series", {})
        self._por_id = {i: slug for slug, e in self.eventos.items() for i in e.get("ids", [])}
        self._por_serie = {s["sid"]: slug for slug, s in self.series.items()}

    def guardar(self) -> None:
        data = {
            "_comentario": "Lo escribe agenda/paginas.py: el slug de cada página ya publicada y de qué fuentes viene. "
                           "No editar a mano: cambiar un slug rompe una URL ya indexada.",
            "eventos": dict(sorted(self.eventos.items())),
            "series": dict(sorted(self.series.items())),
        }
        texto = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
        if not self.path.exists() or self.path.read_text(encoding="utf-8") != texto:
            self.path.write_text(texto, encoding="utf-8")

    def _nuevo(self, base: str, usados: set[str]) -> str:
        slug, n = base, 2
        while slug in self.eventos or slug in self.series or slug in usados:
            slug, n = f"{base}-{n}", n + 1
        return slug

    def slug_evento(self, ev: dict, ids: list[str], usados: set[str]) -> str:
        slug = next((self._por_id[i] for i in ids if i in self._por_id and self._por_id[i] not in usados), None)
        if slug is None:
            slug = self._nuevo(f"{slugify(ev.get('title'))}-{ev.get('date')}", usados)
        entrada = self.eventos.setdefault(slug, {"ids": []})
        entrada["ids"] = sorted(set(entrada["ids"]) | set(ids))
        for i in ids:
            self._por_id[i] = slug
        return slug

    def slug_serie(self, sid: str, titulo: str) -> str:
        slug = self._por_serie.get(sid)
        if slug is None:
            slug = self._nuevo(slugify(titulo), set())
            self.series[slug] = {"sid": sid}
            self._por_serie[sid] = slug
        return slug

    def podar(self, hoy: date) -> list[str]:
        """Quita lo que terminó hace más de un año. Devuelve las rutas que ya no existen."""
        limite = (hoy - timedelta(days=DIAS_RETENCION)).isoformat()
        fuera = []
        for slug, e in list(self.eventos.items()):
            d = e.get("datos") or {}
            fin = d.get("end") or (d.get("sessions") or [None])[-1] or d.get("date")
            if fin and fin < limite:
                del self.eventos[slug]
                fuera.append(f"evento/{slug}")
        for slug, s in list(self.series.items()):
            if s.get("ultima") and s["ultima"] < limite:
                del self.series[slug]
                fuera.append(f"serie/{slug}")
        return fuera


def asignar(eventos: list[dict], ids: list[list[str]], registro: Registro) -> None:
    """Pone `url` en cada evento publicado (en el sitio y en events.json) y actualiza el registro.

    Las ocurrencias de una serie curada que se repite van a la página de la serie; lo demás, a la suya propia.
    """
    por_serie: dict[str, int] = {}
    for ev in eventos:
        sid = id_serie(ev)
        if sid:
            por_serie[sid] = por_serie.get(sid, 0) + 1
    usados: set[str] = set()
    for ev, claves in zip(eventos, ids):
        sid = id_serie(ev)
        if sid and (por_serie[sid] > 1 or sid in registro._por_serie):
            ev["url"] = f"/serie/{registro.slug_serie(sid, ev.get('title'))}/"
            continue
        slug = registro.slug_evento(ev, claves, usados)
        usados.add(slug)
        ev["url"] = f"/evento/{slug}/"


# ------------------------------------------------------------- plantilla ---

LOGO = ('<svg class="logo" width="30" height="30" viewBox="0 0 30 30" aria-hidden="true"><circle cx="30" cy="30" r="24" '
        'fill="#0B7A75"/><circle cx="30" cy="30" r="17" fill="#D43F2A"/><circle cx="30" cy="30" r="10" fill="#FFB62E"/></svg>')

NAV = [("/hoy/", "Hoy"), ("/fin-de-semana/", "Este finde"), ("/gratis/", "Gratis")] + [
    (f"/{url}/", nombre) for url, nombre in CHIPS.values()]


def _abs(ruta: str) -> str:
    return SITIO + ruta.lstrip("/")


def _ld(datos) -> str:
    # Un < dentro de un <script> podría cerrarlo: se escribe como \u003c (JSON válido igual).
    return json.dumps(datos, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def plantilla(ruta: str, titulo: str, descripcion: str, cuerpo: str, *, data_ruta: str = "estatica", data_id: str = "",
              noindex: bool = False, imagen: str = "og.png", jsonld: list | None = None, og_tipo: str = "website") -> str:
    url = _abs(ruta)
    img = SITIO + imagen
    cabeza = [
        "<!doctype html>", '<html lang="es">', "<head>", '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">',
        f"<title>{_e(titulo)}</title>",
        f'<meta name="description" content="{_e(descripcion)}">',
        '<meta name="theme-color" content="#10222E">',
    ]
    if noindex:
        cabeza.append('<meta name="robots" content="noindex">')
    cabeza += [
        f'<link rel="canonical" href="{_e(url)}">',
        f'<meta property="og:type" content="{og_tipo}">',
        '<meta property="og:locale" content="es_DO">',
        '<meta property="og:site_name" content="Agenda SDQ">',
        f'<meta property="og:title" content="{_e(titulo)}">',
        f'<meta property="og:description" content="{_e(descripcion)}">',
        f'<meta property="og:url" content="{_e(url)}">',
        f'<meta property="og:image" content="{_e(img)}">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        '<meta name="twitter:card" content="summary_large_image">',
        '<link rel="icon" href="/favicon.svg" type="image/svg+xml">',
        '<link rel="apple-touch-icon" href="/apple-touch-icon.png">',
    ]
    if jsonld:
        cabeza.append(f'<script type="application/ld+json">{_ld({"@context": "https://schema.org", "@graph": jsonld})}'
                      "</script>")
    cabeza += [
        '<link rel="preconnect" href="https://fonts.googleapis.com">',
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:wght@500;700;800'
        '&family=DM+Sans:wght@400;500;700&display=swap">',
        '<link rel="stylesheet" href="/app.css">', "</head>", "<body>",
    ]
    attrs = f' data-ruta="{_e(data_ruta)}"' + (f' data-id="{_e(data_id)}"' if data_id else "")
    actual = ' aria-current="page"'
    nav = "".join(f'<a href="{r}"{actual if r == ruta else ""}>{_e(t)}</a>' for r, t in NAV)
    pie = pie_legal()
    cuerpo_html = (f'<div class="wrap" id="app"{attrs}><div class="estatico pagina">'
                   f'<div class="cabeza"><a class="top" href="/" aria-label="Ir a la agenda">{LOGO}<b>Agenda SDQ</b></a>'
                   f'<a class="publica" href="/publica/"{actual if ruta == "/publica/" else ""}>Publica tu evento</a></div>'
                   f'<nav class="pg-nav" aria-label="Secciones">{nav}</nav>\n{cuerpo}\n{pie}</div></div>')
    return "\n".join(cabeza) + "\n" + cuerpo_html + '\n<script src="/app.js"></script>\n</body>\n</html>\n'


# --------------------------------------------------------------- eventos ---

def _fechas(ev: dict) -> list[str]:
    if ev.get("sessions"):
        return list(ev["sessions"])
    return [ev["date"]]


def texto_cuando(ev: dict) -> list[str]:
    """Una línea por función; un rango sin sesiones sale como «Del … al …»."""
    hora = texto_hora(ev)
    if not ev.get("sessions") and ev.get("end") and ev["end"] > ev["date"]:
        a, b = date.fromisoformat(ev["date"]), date.fromisoformat(ev["end"])
        desde = nombre_dia(a).lower() if (a.year, a.month) != (b.year, b.month) else f"{nombre_dia(a).split()[0].lower()} {a.day}"
        if a.year != b.year:
            desde += f" de {a.year}"
        return [f"Del {desde} al {nombre_dia(b).lower()} de {b.year} · {hora}"]
    return [f"{nombre_dia(date.fromisoformat(f))} de {f[:4]} · {hora}" for f in _fechas(ev)]


def _inicio_ld(dia: str, hora: str) -> str:
    if re.fullmatch(r"\d{1,2}:\d{2}", hora or ""):
        h, m = hora.split(":")
        return f"{dia}T{int(h):02d}:{m}:00-04:00"  # Santo Domingo, UTC-4 todo el año
    return dia  # sin hora: solo la fecha, nunca una hora inventada


def jsonld_evento(ev: dict, ruta: str, lugar=None) -> list[dict]:
    """Un `Event` por función (hasta MAX_FUNCIONES_LD). Precio solo si se conoce; gratis solo si la fuente lo dice."""
    direccion = {"@type": "PostalAddress", "addressLocality": "Santo Domingo", "addressCountry": "DO"}
    if ev.get("address"):
        direccion["streetAddress"] = ev["address"]
    place = {"@type": "Place", "name": ev.get("venue") or "Santo Domingo", "address": direccion}
    if lugar is not None and lugar.has_coords and lugar.precision == "edificio":  # una zona aproximada no es el lugar
        place["geo"] = {"@type": "GeoCoordinates", "latitude": lugar.lat, "longitude": lugar.lng}
    base = {
        "@type": "Event",
        "name": ev.get("title"),
        "url": _abs(ruta),
        "eventStatus": "https://schema.org/EventScheduled",
        "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
        "location": place,
        "image": [SITIO + imagen_de(ev)],
    }
    if ev.get("description"):
        base["description"] = ev["description"]
    precio = ev.get("price")
    if precio == 0:
        base["isAccessibleForFree"] = True
        base["offers"] = {"@type": "Offer", "price": 0, "priceCurrency": "DOP", "url": ev.get("srcUrl")}
    elif isinstance(precio, int) and precio > 0:
        oferta = {"@type": "Offer", "price": precio, "priceCurrency": "DOP", "url": ev.get("ticketUrl") or ev.get("srcUrl")}
        if ev.get("price_max") and ev["price_max"] != precio:
            oferta = {"@type": "AggregateOffer", "lowPrice": precio, "highPrice": ev["price_max"], "priceCurrency": "DOP",
                      "url": oferta["url"]}
        base["offers"] = oferta
    out = []
    if not ev.get("sessions") and ev.get("end") and ev["end"] > ev["date"]:
        out.append({**base, "startDate": _inicio_ld(ev["date"], ev.get("time")), "endDate": ev["end"]})
    else:
        for f in _fechas(ev)[:MAX_FUNCIONES_LD]:
            out.append({**base, "startDate": _inicio_ld(f, ev.get("time"))})
    return out


def imagen_de(ev: dict) -> str:
    return f"og/{chips(ev)[0]}.png"


def _etiqueta(ev: dict) -> str:
    return " · ".join(CHIPS[c][1] for c in chips(ev))


def _fila(titulo: str, contenido: str) -> str:
    return f'<div class="fila"><div><small>{_e(titulo)}</small>{contenido}</div></div>'


def _url_mapa(ev: dict) -> str | None:
    from urllib.parse import quote
    n = ev.get("venue")
    if not n:
        return None
    q = ", ".join(x for x in [n, ev.get("address") or ev.get("zone"), "Santo Domingo, República Dominicana"] if x)
    return "https://www.google.com/maps/search/?api=1&query=" + quote(q)


def cuerpo_evento(ev: dict, aviso: str = "") -> str:
    c = chips(ev)[0]
    partes = [f'<span class="cat {c}">{_e(_etiqueta(ev))}</span>', f"<h1>{_e(ev.get('title'))}</h1>"]
    if aviso:
        partes.append(f'<p class="aviso">{_e(aviso)}</p>')
    partes.append(f"<p>{_e(texto_precio(ev))}</p>")
    filas = [_fila("Cuándo", "".join(f"<strong>{_e(x)}</strong>" for x in texto_cuando(ev)))]
    donde = f"<strong>{_e(ev.get('venue') or 'Lugar por confirmar')}</strong>"
    extra = ", ".join(x for x in [ev.get("address"), ev.get("zone")] if x)
    if extra:
        donde += f"<div>{_e(extra)}</div>"
    if ev.get("venueId"):
        donde += f'<a href="/lugares/{_e(ev["venueId"])}/">Más eventos en este lugar</a> · '
    if _url_mapa(ev):
        donde += f'<a href="{_e(_url_mapa(ev))}" rel="noopener">Ver en Google Maps</a>'
    filas.append(_fila("Dónde", donde))
    partes.append('<div class="filas">' + "".join(filas) + "</div>")
    if not ev.get("time"):
        partes.append('<p class="aviso">La fuente no publica la hora. Revísala en la página original antes de ir.</p>')
    if ev.get("description"):
        partes.append(f'<p class="desc">{_e(ev["description"])}</p>')
    acciones = []
    if ev.get("ticketUrl"):
        acciones.append(f'<a class="p" href="{_e(ev["ticketUrl"])}" rel="noopener">Comprar boletos</a>')
    if ev.get("srcUrl"):
        acciones.append(f'<a class="{"" if acciones else "p"}" href="{_e(ev["srcUrl"])}" rel="noopener">Ver fuente original</a>')
    if acciones:
        partes.append('<div class="acciones">' + "".join(acciones) + "</div>")
    otras = [s for s in ev.get("sources") or [] if s.get("srcUrl") and s.get("srcUrl") != ev.get("srcUrl")]
    if otras:
        enlaces = ", ".join(f'<a href="{_e(s["srcUrl"])}" rel="noopener">{_e(s.get("srcName"))}</a>' for s in otras)
        partes.append(f'<p class="tambien">También publicado en {enlaces}.</p>')
    partes.append('<p><a href="/">Ver toda la agenda</a></p>')
    return "<article>" + "".join(partes) + "</article>"


def _resumen(ev: dict) -> str:
    cuando = texto_cuando(ev)
    lugar = ev.get("venue") or "Santo Domingo"
    mas = f" (y {len(cuando) - 1} fecha{'s' if len(cuando) > 2 else ''} más)" if len(cuando) > 1 else ""
    return f"{cuando[0]}{mas} · {lugar} · {texto_precio(ev)}"


def pagina_evento(ev: dict, ruta: str, hoy: date, vigente: bool, lugar=None) -> str:
    fin = ev.get("end") or (ev.get("sessions") or [ev["date"]])[-1]
    if vigente:
        return plantilla(ruta, f"{ev.get('title')} · Agenda SDQ", _resumen(ev), cuerpo_evento(ev), data_ruta="evento",
                         data_id=ev.get("id", ""), imagen=imagen_de(ev), jsonld=jsonld_evento(ev, ruta, lugar))
    aviso = ("Este evento ya pasó." if fin < hoy.isoformat()
             else "Este evento ya no aparece en la agenda: puede que se haya cancelado o cambiado. Revisa la fuente original.")
    return plantilla(ruta, f"{ev.get('title')} · Agenda SDQ", _resumen(ev), cuerpo_evento(ev, aviso), noindex=True,
                     imagen=imagen_de(ev))


def pagina_serie(ocurrencias: list[dict], datos: dict, ruta: str) -> str:
    ev = ocurrencias[0] if ocurrencias else datos
    c = chips(ev)[0]
    partes = [f'<span class="cat {c}">{_e(_etiqueta(ev))}</span>', f"<h1>{_e(ev.get('title'))}</h1>"]
    if not ocurrencias:
        partes.append('<p class="aviso">Esta serie no tiene fechas próximas en la agenda.</p>')
    partes.append(f"<p>{_e(texto_precio(ev))}</p>")
    donde = f"<strong>{_e(ev.get('venue') or 'Lugar por confirmar')}</strong>"
    if ev.get("venueId"):
        donde += f'<a href="/lugares/{_e(ev["venueId"])}/">Más eventos en este lugar</a>'
    filas = [_fila("Dónde", donde)]
    if ocurrencias:
        filas.insert(0, _fila("Próximas fechas", "".join(
            f"<strong>{_e(nombre_dia(date.fromisoformat(o['date'])))} · {_e(texto_hora(o))}</strong>" for o in ocurrencias)))
    partes.append('<div class="filas">' + "".join(filas) + "</div>")
    if ev.get("description"):
        partes.append(f'<p class="desc">{_e(ev["description"])}</p>')
    if ev.get("srcUrl"):
        partes.append(f'<div class="acciones"><a class="p" href="{_e(ev["srcUrl"].split("#")[0])}" rel="noopener">'
                      "Ver fuente original</a></div>")
    partes.append('<p><a href="/">Ver toda la agenda</a></p>')
    ld = [x for o in ocurrencias[:10] for x in jsonld_evento(o, ruta)]
    desc = (f"{ev.get('title')} en {ev.get('venue') or 'Santo Domingo'}. Próxima fecha: "
            f"{nombre_dia(date.fromisoformat(ocurrencias[0]['date'])).lower()}." if ocurrencias
            else f"{ev.get('title')}: sin fechas próximas en la agenda.")
    return plantilla(ruta, f"{ev.get('title')} · Agenda SDQ", desc, "<article>" + "".join(partes) + "</article>",
                     noindex=not ocurrencias, imagen=imagen_de(ev), jsonld=ld or None)


# --------------------------------------------------------------- listas ---

def ventana_finde(hoy: date) -> tuple[date, date]:
    """Igual que el sitio: de viernes a domingo; si ya es sábado o domingo, desde hoy."""
    wd = hoy.weekday()  # lunes 0 ... domingo 6
    if wd == 6:
        return hoy, hoy
    if wd == 5:
        return hoy, hoy + timedelta(days=1)
    vie = hoy + timedelta(days=(4 - wd) % 7)
    return vie, vie + timedelta(days=2)


def pagina_lista(ruta: str, h1: str, intro: str, occ, *, titulo: str, descripcion: str, data_ruta: str,
                 data_id: str = "", vacio: str) -> str:
    cuerpo = [f"<h1>{_e(h1)}</h1>", f"<p>{_e(intro)}</p>"]
    cuerpo += estatico.bloque_dias(occ) if occ else [f"<p>{_e(vacio)}</p>"]
    return plantilla(ruta, titulo, descripcion, "\n".join(cuerpo), data_ruta=data_ruta, data_id=data_id)


def _fecha_larga(d: date) -> str:
    return f"{d.day} de {MESES[d.month - 1]}"


def paginas_lista(eventos: list[dict], hoy: date) -> dict[str, str]:
    out = {}
    occ = estatico.ocurrencias(eventos, hoy, 0)
    out["hoy"] = pagina_lista(
        "/hoy/", "Qué hacer hoy en Santo Domingo", f"{nombre_dia(hoy)}: conciertos, teatro, arte y planes gratis.", occ,
        titulo="Qué hacer hoy en Santo Domingo · Agenda SDQ",
        descripcion="Eventos culturales de hoy en Santo Domingo: música, teatro, arte y planes gratis.", data_ruta="hoy",
        vacio="Hoy no hay eventos en la agenda. Mira lo que viene este fin de semana.")
    a, b = ventana_finde(hoy)
    occ = estatico.ocurrencias(eventos, a, (b - a).days)
    out["fin-de-semana"] = pagina_lista(
        "/fin-de-semana/", "Qué hacer este fin de semana en Santo Domingo",
        f"Del {_fecha_larga(a)} al {_fecha_larga(b)}." if a != b else f"{nombre_dia(a)}.", occ,
        titulo="Qué hacer este fin de semana en Santo Domingo · Agenda SDQ",
        descripcion="Planes para el fin de semana en Santo Domingo: música, teatro, arte y eventos gratis.",
        data_ruta="finde", vacio="No hay eventos en la agenda para este fin de semana.")
    todos = estatico.ocurrencias(eventos, hoy, DIAS_LISTA)
    gratis = [o for o in todos if o[1].get("price") == 0]
    out["gratis"] = pagina_lista(
        "/gratis/", "Eventos gratis en Santo Domingo",
        "Solo los que la fuente anuncia como gratis o de entrada libre.", gratis,
        titulo="Eventos gratis en Santo Domingo · Agenda SDQ",
        descripcion="Conciertos, exposiciones, cine y talleres gratis en Santo Domingo, actualizados cada día.",
        data_ruta="gratis", vacio="Ahora mismo no hay eventos gratis confirmados en la agenda.")
    for clave, (url, nombre) in CHIPS.items():
        sel = [o for o in todos if clave in chips(o[1])]
        out[url] = pagina_lista(
            f"/{url}/", f"{nombre} en Santo Domingo", f"Próximos eventos de {nombre.lower()} en Santo Domingo.", sel,
            titulo=f"{nombre} en Santo Domingo: próximos eventos · Agenda SDQ",
            descripcion=f"Agenda de {nombre.lower()} en Santo Domingo: fechas, horas, lugares y precios, actualizada cada día.",
            data_ruta="cat", data_id=clave, vacio=f"No hay eventos de {nombre.lower()} en la agenda por ahora.")
    return out


def pagina_lugar(lugar, eventos: list[dict], hoy: date) -> tuple[str, bool]:
    occ = estatico.ocurrencias([e for e in eventos if e.get("venueId") == lugar.id], hoy, DIAS_LISTA)
    ruta = f"/lugares/{lugar.id}/"
    cuerpo = [f"<h1>{_e(lugar.name)}</h1>"]
    sub = ", ".join(x for x in [lugar.address, lugar.zone, "Santo Domingo"] if x)
    cuerpo.append(f"<p>{_e(sub)}</p>")
    cuerpo += estatico.bloque_dias(occ) if occ else ["<p>No hay eventos próximos en este lugar en la agenda.</p>"]
    desc = (f"Próximos eventos en {lugar.name}, Santo Domingo: fechas, horas y precios." if occ
            else f"{lugar.name}, Santo Domingo: sin eventos próximos en la agenda.")
    return plantilla(ruta, f"{lugar.name}: próximos eventos · Agenda SDQ", desc, "\n".join(cuerpo),
                     noindex=not occ), bool(occ)


def pagina_acerca(eventos: list[dict]) -> str:
    fuentes = sorted({s.get("srcName") for e in eventos for s in (e.get("sources") or [{"srcName": e.get("srcName")}])
                      if s.get("srcName")})
    cuerpo = "\n".join([
        "<h1>Acerca de Agenda SDQ</h1>",
        "<p>Agenda SDQ reúne en un solo lugar la agenda cultural de Santo Domingo: música, teatro y danza, arte, "
        "gastronomía y planes gratis. Se actualiza cada mañana leyendo los sitios de teatros, museos, centros "
        "culturales y ticketeras.</p>",
        "<h2>Reglas</h2>",
        "<ul><li>Solo eventos en Santo Domingo.</li>"
        "<li>Nunca se inventa una hora: si la fuente no la da, dice «Hora por confirmar».</li>"
        "<li>Gratis solo si la fuente lo dice; si no hay precio claro, dice «Precio por confirmar».</li>"
        "<li>Cada evento enlaza a su fuente original. Confirma ahí antes de ir.</li></ul>",
        "<h2>Fuentes de hoy</h2>",
        f"<p>{_e(', '.join(fuentes)) or 'Ninguna'}.</p>",
        "<p>Es un proyecto personal, sin relación con los organizadores ni con las fuentes.</p>",
        '<p>¿Organizas un evento en Santo Domingo? <a href="/publica/">Publica tu evento</a>.</p>',
    ])
    return plantilla("/acerca/", "Acerca de Agenda SDQ", "Qué es Agenda SDQ, de dónde salen los eventos y sus reglas.",
                     cuerpo)


def pagina_publica(formulario: str = "") -> tuple[str, bool]:
    """«Publica tu evento»: qué entra en la agenda y el enlace al formulario. Devuelve (html, indexable)."""
    formulario = formulario.strip()
    if formulario:
        boton = (f'<p><a class="boton" href="{_e(formulario)}" rel="noopener">Enviar mi evento</a></p>'
                 "<p>Es gratis y no hace falta crear una cuenta.</p>")
    else:
        boton = "<p><b>El formulario abre pronto.</b> Vuelve en unos días.</p>"
    cuerpo = "\n".join([
        "<h1>Publica tu evento</h1>",
        "<p>¿Organizas un concierto, una obra, una exposición o cualquier plan cultural en Santo Domingo? Envíanos los "
        "datos y lo revisamos para sumarlo a la agenda. Si fuiste a algo que no está, también puedes enviarlo.</p>",
        boton,
        "<h2>Qué publicamos</h2>",
        "<ul><li>Eventos culturales abiertos al público en Santo Domingo: música, teatro, danza, arte, cine, "
        "literatura y gastronomía.</li>"
        "<li>Con fecha y lugar definidos, y un enlace donde se pueda confirmar: la página del evento, la boletería o "
        "la publicación del organizador.</li></ul>",
        "<h2>Cómo lo revisamos</h2>",
        "<ul><li>Cada envío lo revisa una persona antes de publicarse. No todo entra, y puede tardar unos días.</li>"
        "<li>Comparamos los datos con el enlace que nos des. Si algo no cuadra, te escribimos o lo dejamos fuera.</li>"
        "<li>No inventamos horas: si todavía no hay hora, sale «Hora por confirmar».</li>"
        "<li>«Gratis» solo si la entrada es gratis de verdad; si el precio no está claro, sale «Precio por "
        "confirmar».</li>"
        "<li>Publicar es gratis. No hay cuentas, pagos ni anuncios destacados.</li></ul>",
        "<h2>Qué datos piden</h2>",
        "<p>Título, fecha y hora, lugar, precio, un enlace oficial y, si lo tienes, el enlace del flyer. El correo de "
        "contacto es opcional y no se publica: solo lo usamos si falta algo (ver "
        '<a href="/privacidad/">Privacidad</a>).</p>',
        '<p>¿Dudas sobre cómo funciona la agenda? Lee <a href="/acerca/">Acerca de Agenda SDQ</a>.</p>',
    ])
    html = plantilla("/publica/", "Publica tu evento en la agenda cultural de Santo Domingo · Agenda SDQ",
                     "Envía tu evento cultural en Santo Domingo a Agenda SDQ. Es gratis y sin cuenta; cada envío se "
                     "revisa antes de publicarse.", cuerpo, noindex=not formulario)
    return html, bool(formulario)


def pagina_privacidad() -> str:
    cuerpo = "\n".join([
        "<h1>Privacidad</h1>",
        "<p>Agenda SDQ no tiene cuentas ni pide datos para ver la agenda.</p>",
        "<h2>Al usar el sitio</h2>",
        "<ul><li>No usamos cookies de seguimiento, publicidad ni herramientas de analítica.</li>"
        "<li>Los eventos que guardas en «Guardados» se quedan en tu teléfono o computadora (almacenamiento del "
        "navegador). No nos llegan.</li>"
        "<li>Las letras del sitio se cargan desde Google Fonts, y los enlaces «Ver en Google Maps» y «Compartir por "
        "WhatsApp» te llevan a esos servicios, que tienen sus propias reglas de privacidad.</li></ul>",
        "<h2>Si envías un evento</h2>",
        '<ul><li>El formulario de <a href="/publica/">Publica tu evento</a> es de Google Forms. Lo que escribes llega '
        "a una hoja de cálculo privada que solo revisa el equipo de Agenda SDQ.</li>"
        "<li>El correo de contacto es opcional. Solo lo usamos para preguntarte por tu evento: no se publica, no se "
        "comparte y no se usa para enviar publicidad.</li>"
        "<li>Del evento publicamos solo los datos del evento (título, fecha, hora, lugar, precio, enlace y una "
        "descripción breve), nunca quién lo envió.</li></ul>",
        f'<p>Para pedir que borremos lo que enviaste, o para cualquier duda, escribe a '
        f'<a href="mailto:{CONTACTO}">{CONTACTO}</a>.</p>',
    ])
    return plantilla("/privacidad/", "Privacidad · Agenda SDQ",
                     "Qué datos usa Agenda SDQ: sin cuentas ni rastreo; el correo del formulario no se publica.", cuerpo)


# --------------------------------------------------------------- escribir ---

def _escribir(docs: Path, ruta: str, html: str) -> None:
    path = docs / ruta.strip("/") / "index.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text(encoding="utf-8") != html:
        path.write_text(html, encoding="utf-8")


def _limpiar(docs: Path, carpeta: str, vigentes: set[str], log) -> None:
    base = docs / carpeta
    if not base.is_dir():
        return
    for d in base.iterdir():
        if d.is_dir() and d.name not in vigentes:
            shutil.rmtree(d)
            if log:
                log(f"Página borrada: /{carpeta}/{d.name}/")


def generar(docs: Path, eventos: list[dict], registro: Registro, hoy: date, book=None, log=None) -> list[str]:
    """Escribe todas las páginas y guarda el registro. Devuelve las URLs absolutas que van al sitemap."""
    docs = Path(docs)
    urls: list[str] = []
    vistos: dict[str, dict] = {}
    series: dict[str, list[dict]] = {}
    for ev in eventos:
        ruta = ev.get("url") or ""
        if ruta.startswith("/evento/"):
            vistos.setdefault(ruta.split("/")[2], ev)
        elif ruta.startswith("/serie/"):
            series.setdefault(ruta.split("/")[2], []).append(ev)

    for slug, ev in vistos.items():
        registro.eventos[slug]["datos"] = {k: ev.get(k) for k in _GUARDAR if ev.get(k) not in (None, "", [])}
    for slug, occ in series.items():
        occ.sort(key=lambda o: (o["date"], o.get("time") or ""))
        registro.series[slug]["datos"] = {k: occ[0].get(k) for k in _GUARDAR if occ[0].get(k) not in (None, "", [])}
        registro.series[slug]["ultima"] = occ[-1]["date"]
    for ruta in registro.podar(hoy):
        shutil.rmtree(docs / ruta, ignore_errors=True)

    for slug, entrada in sorted(registro.eventos.items()):
        datos = entrada.get("datos")
        if not datos:
            continue
        ruta = f"/evento/{slug}/"
        vigente = slug in vistos
        lugar = book.by_id.get(datos.get("venueId")) if book is not None and datos.get("venueId") else None
        _escribir(docs, ruta, pagina_evento(vistos.get(slug, datos), ruta, hoy, vigente, lugar))
        if vigente:
            urls.append(_abs(ruta))
    for slug, entrada in sorted(registro.series.items()):
        ruta = f"/serie/{slug}/"
        occ = series.get(slug, [])
        if not occ and not entrada.get("datos"):
            continue
        _escribir(docs, ruta, pagina_serie(occ, entrada.get("datos") or {}, ruta))
        if occ:
            urls.append(_abs(ruta))
    _limpiar(docs, "evento", set(registro.eventos), log)
    _limpiar(docs, "serie", set(registro.series), log)

    for nombre, html in paginas_lista(eventos, hoy).items():
        _escribir(docs, f"/{nombre}/", html)
        urls.append(_abs(f"/{nombre}/"))
    if book is not None:
        for lugar in book.venues:
            html, con_eventos = pagina_lugar(lugar, eventos, hoy)
            _escribir(docs, f"/lugares/{lugar.id}/", html)
            if con_eventos:
                urls.append(_abs(f"/lugares/{lugar.id}/"))
        _limpiar(docs, "lugares", {v.id for v in book.venues}, log)
    _escribir(docs, "/acerca/", pagina_acerca(eventos))
    urls.append(_abs("/acerca/"))
    _escribir(docs, "/privacidad/", pagina_privacidad())
    urls.append(_abs("/privacidad/"))
    html, indexable = pagina_publica(FORMULARIO_URL)
    _escribir(docs, "/publica/", html)
    if indexable:
        urls.append(_abs("/publica/"))
    registro.guardar()
    return urls
