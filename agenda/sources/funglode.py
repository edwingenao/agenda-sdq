"""Funglode (funglode.org/agenda): agenda de la Fundación Global Democracia y Desarrollo.

Verificado el 3 dic 2026 desde un navegador (desde la nube de Claude el sitio no responde; no se probó desde GitHub):
  - robots.txt no prohíbe nada (`User-Agent: *` / `Disallow:` vacío).
  - WordPress + Elementor. No usa The Events Calendar (`/wp-json/tribe/events/v1/events` da 404). Los eventos son el tipo
    de contenido `agenda`, que la API de WordPress lista en `/wp-json/wp/v2/agenda` (título, enlace, fechas de edición),
    pero sin los campos del evento: ACF no está expuesto en la API.
  - Cada `/agenda/<slug>/` trae los campos ACF en widgets de Elementor, cada uno con su nombre en `data-settings`
    (`acf_field_list`): `tipo_de_evento` ("Colectiva", "Festival"…), `fecha_evento` ("18/12/2026"), `hora` ("7:00 p.m.")
    y `ubicacion` ("Galeria de arte de Funglode", "Caribbean Cinemas Galería 360"). Debajo, «Otros eventos» repite
    tarjetas de otros eventos con los mismos campos: solo cuentan los que van antes del título del evento.
  - No hay precio ni ciudad. Precio: "por confirmar" siempre (nunca gratis). Ciudad: lo de Funglode y los lugares de
    `venues.json` se dan por Santo Domingo; un lugar de otra ciudad se descarta y uno desconocido sale para revisión.
  - Ese día había solo 2 eventos (una colectiva en su galería y el XIX Festival de Cine Global). La agenda también
    publica conferencias, foros y seminarios académicos: **solo entran los tipos culturales** (`CULTURAL`); un tipo
    nuevo que no está en ninguna lista se omite y se nombra en el log para decidir.
"""

from __future__ import annotations

import html as htmllib
import json
import re
from datetime import date

from agenda import venues as venues_mod
from agenda.dates import parse_time
from agenda.htmlutil import parse
from agenda.models import Event, guess_kids, normalize_category, zone_for
from agenda.sources.base import Source

API = "https://funglode.org/wp-json/wp/v2/agenda"
MAX_DESCRIPTION = 280

# tipo_de_evento -> categoría del scraper. Solo estos entran.
CULTURAL = {
    "colectiva": "Arte",
    "exposicion": "Arte",
    "exposición": "Arte",
    "muestra": "Arte",
    "festival": None,  # por el título (Festival de Cine Global -> Cine)
    "concierto": "Música",
    "recital": "Música",
    "cine": "Cine",
    "cineforo": "Cine",
    "cinefórum": "Cine",
    "proyeccion": "Cine",
    "proyección": "Cine",
    "teatro": "Teatro",
    "danza": "Danza",
    "presentacion de libro": "Literatura",
    "presentación de libro": "Literatura",
    "puesta en circulacion": "Literatura",
    "puesta en circulación": "Literatura",
}
# Académicos o de formación: se omiten sin aviso.
NOT_CULTURAL = re.compile(
    r"conferencia|foro|seminario|conversatorio|panel|diplomado|curso|taller|charla|congreso|simposio|coloquio"
    r"|webinar|encuentro|mesa|lanzamiento|firma|acto|graduaci",
    re.I,
)
OTHER_CITY = re.compile(
    r"\b(santiago|puerto plata|punta cana|la romana|san pedro de macor[ií]s|nueva york|new york|madrid|virtual|online|zoom)\b",
    re.I,
)
FECHA = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")


def api_links(payload: str) -> list[tuple[str, str]]:
    """(url, título) de cada entrada de `/wp-json/wp/v2/agenda`."""
    out = []
    for item in json.loads(payload):
        link = (item.get("link") or "").strip()
        title = htmllib.unescape(((item.get("title") or {}).get("rendered") or "").strip())
        if link:
            out.append((link, title))
    return out


def acf_fields(tree) -> dict[str, str]:
    """Campos ACF del evento de la página: los widgets antes del título; los de «Otros eventos» van después y se ignoran."""
    fields: dict[str, str] = {}
    for node in tree.css('[data-settings], [data-widget_type="theme-post-title.default"]'):
        if node.attributes.get("data-widget_type") == "theme-post-title.default":
            h = node.css_first("h1, h2, h3")
            if h is not None:
                fields["_title"] = h.text(strip=True)
            break
        raw = node.attributes.get("data-settings") or ""
        if "acf_field_list" not in raw:
            continue
        try:
            name = json.loads(raw).get("acf_field_list")
        except ValueError:
            continue
        if not name:
            continue
        text = re.sub(r"\s+", " ", node.text(separator=" ", strip=True)).strip()
        label = node.css_first("span")
        if label is not None and text.startswith(label.text(strip=True)):  # "<span>Fecha</span>18/12/2026"
            text = text[len(label.text(strip=True)):].strip()
        if not text:
            continue
        if name == "fecha_evento" and not FECHA.search(text):
            continue  # las piezas sueltas de la insignia ("18", "Dec", "2026"): solo vale el campo completo
        fields.setdefault(name, text)
    return fields


def _description(tree) -> str:
    body = tree.css_first('[data-widget_type="theme-post-content.default"]')
    if body is None:
        return ""
    paras = [re.sub(r"\s+", " ", p.text(separator=" ", strip=True)).strip() for p in body.css("p")]
    paras = sorted((p for p in paras if p), key=lambda p: not p.lower().startswith("fecha"))  # "Fecha: del 5 nov al 18 dic" primero
    text = " ".join(paras)
    if len(text) > MAX_DESCRIPTION:
        text = text[: MAX_DESCRIPTION - 1].rstrip() + "…"
    return text


def in_santo_domingo(venue: str) -> bool | None:
    """True si se sabe que es en Santo Domingo, False si es de otra ciudad, None si no se sabe."""
    if OTHER_CITY.search(venue):
        return False
    if re.search(r"funglode|santo domingo", venue, re.I) or zone_for(venue):
        return True
    try:
        if venues_mod.default().find(venue) is not None:
            return True
    except (OSError, ValueError):
        pass
    return None


def parse_page(html: str, url: str, today: date, title_hint: str = "", log=print) -> Event | None:
    tree = parse(html)
    f = acf_fields(tree)
    m = FECHA.search(f.get("fecha_evento", ""))
    if not m:
        return None
    try:
        day = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None
    if day < today:
        return None

    kind = f.get("tipo_de_evento", "")
    key = kind.strip().lower()
    if key not in CULTURAL:
        if not NOT_CULTURAL.search(key):
            log(f"[funglode] tipo de evento sin clasificar, se omite: {kind!r} ({url})")
        return None

    title = f.get("_title") or title_hint
    if not title:
        return None
    venue = f.get("ubicacion", "")
    where = in_santo_domingo(venue) if venue else None
    if where is False:
        return None
    desc = _description(tree)
    category = CULTURAL[key] or normalize_category(title, kind, desc)
    hora = f.get("hora", "")
    return Event(
        source="funglode",
        source_name="Funglode",
        url=url,
        title=title,
        dates=[day.isoformat()],
        start_time=parse_time(hora) if hora else None,
        venue=venue,
        zone=zone_for(venue),
        category=category,
        is_free=None,  # el sitio no publica precio: por confirmar
        price_min=None,
        price_max=None,
        kids=guess_kids(title, desc),
        description=desc,
        needs_review=where is None,
    )


class Funglode(Source):
    id = "funglode"
    name = "Funglode"
    delay = 5.0
    default_max_details = 30

    def run(self) -> list[Event]:
        payload = self.fetcher.get(API, delay=self.delay, params={"per_page": 50, "_fields": "id,link,title"}).text
        links = api_links(payload)
        links.sort(key=lambda lt: self.db.page_known(lt[0]))  # primero las que no están en la base
        if self.max_details is not None:
            links = links[: self.max_details]
        out = []
        for url, title in links:
            html, fp, changed = self.fetch_page(url)
            if not changed:
                continue
            ev = parse_page(html, url, self.today, title, log=self.log)
            if ev:
                out.append(ev)
            self.db.record_page(url, fp, self.now)
        self.log(f"[{self.id}] {len(links)} entradas en la agenda, {len(out)} eventos culturales próximos nuevos o cambiados")
        return out
