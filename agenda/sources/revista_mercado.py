"""Revista Mercado (revistamercado.do): notas sueltas con planes en Santo Domingo, en texto libre, leídas con IA.

Verificado el 3 dic 2026 desde la PC:
  - robots.txt permite los artículos y no bloquea /wp-json/. El enlace «Términos y Condiciones» lleva a la política de
    privacidad, que no dice nada sobre reutilizar el contenido. Se guardan solo datos y el enlace a la nota.
  - La categoría «Experiencias» (id 40 de WordPress) mezcla farándula, lujo y Netflix con unas pocas notas de agenda: 6
    entre el 28 oct y el 20 nov, ninguna en las dos semanas siguientes. No es semanal.
  - Cada artículo trae JSON-LD `NewsArticle` con `articleBody` (texto completo, con un subtítulo por evento) y
    `datePublished`. Entre párrafos hay enlaces «Te puede interesar: …» a otras notas: se quitan.
  - La barra lateral lista las noticias del día: la huella se calcula solo con el artículo; si no, cada nota «cambiaría»
    a diario y se pagaría otra vez.

El texto va a `llm.extract_events` y lo que propone el modelo se contrasta con la nota antes de publicarlo: solo Santo
Domingo, sin eventos pasados, y hora, precio y gratis solo si están en el bloque de ese evento. Todo sale con
needs_review=True. Sin AGENDA_LLM=1 y ANTHROPIC_API_KEY la fuente no publica nada (y lo dice en la corrida).
"""

from __future__ import annotations

import hashlib
import html as htmllib
import json
import re
import unicodedata
from datetime import date, timedelta

from agenda import llm
from agenda.models import Event, guess_kids, normalize_category, zone_for
from agenda.sources.base import Source

API = "https://revistamercado.do/wp-json/wp/v2/posts?categories=40&per_page=100&after={after}T00:00:00&_fields=id,date,link,title"
RECENT_DAYS = 21
MAX_DESCRIPTION = 280
MAX_BLOCK = 2500
CATEGORIES = {"Música", "Teatro", "Danza", "Cine", "Arte", "Cultura"}
SDQ_CITIES = {"santo domingo", "distrito nacional", "santo domingo este", "santo domingo oeste",
              "santo domingo norte", "santo domingo de guzman"}

# Los patrones se aplican al texto sin acentos ni mayúsculas (_norm).
AGENDA_TITLE = re.compile(
    r"\b(fin de semana|planes|cartelera|teatro nacional|conciertos?|boletas|exposicion(es)?|que hacer)\b")
NOT_AGENDA = re.compile(r"\b(estrenos|netflix|streaming|en el cine|taquilla|escapadas?|destinos)\b")
SDQ_TITLE = re.compile(r"\b(santo domingo|teatro nacional|ciudad colonial|zona colonial|distrito nacional)\b")
OTHER_CITY = re.compile(
    r"\b(punta cana|bavaro|santiago|la romana|altos de chavon|puerto plata|samana|la vega|puerto rico|miami|nueva york"
    r"|madrid|barcelona)\b")
FREE_WORDS = re.compile(r"\b(gratis|gratuit[oa]s?|entrada libre|libre acceso)\b")
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_PROMO = re.compile(r"^\s*te puede interesar\b", re.I)
_FIELD = re.compile(r"^(donde|cuando|entradas?|horario|vigencia|precios?|fecha|hora|lugar|direccion)\b[^:]{0,25}:")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower())
    return re.sub(r"\s+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip()


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", _norm(s)).strip("-")[:60]


def is_agenda_title(title: str) -> bool:
    """La nota parece una agenda (por su título) y no es solo de otra ciudad ni de cine comercial."""
    t = _norm(title)
    if not AGENDA_TITLE.search(t) or NOT_AGENDA.search(t):
        return False
    return bool(SDQ_TITLE.search(t)) or not OTHER_CITY.search(t)


def agenda_notes(posts: list) -> list[tuple[str, str]]:
    """(título, enlace) de los posts de la API que parecen agenda."""
    out = []
    for p in posts if isinstance(posts, list) else []:
        title = htmllib.unescape((p.get("title") or {}).get("rendered") or "")
        if p.get("link") and is_agenda_title(title):
            out.append((title, p["link"]))
    return out


def article(html: str) -> tuple[str, str, date | None]:
    """(texto, titular, fecha de publicación) del JSON-LD `NewsArticle`. Texto "" si la página no lo trae."""
    for raw in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", html, re.S):
        try:
            data = json.loads(raw, strict=False)
        except json.JSONDecodeError:
            continue
        items = data.get("@graph", [data]) if isinstance(data, dict) else data
        for it in items:
            if not isinstance(it, dict) or it.get("@type") != "NewsArticle" or not it.get("articleBody"):
                continue
            lines = [re.sub(r"\s+", " ", ln).strip() for ln in htmllib.unescape(it["articleBody"]).splitlines()]
            text = "\n".join(ln for ln in lines if ln and not _PROMO.match(ln))
            # Correos y teléfonos no se mandan a la API.
            text = re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "", text)
            text = re.sub(r"\(?\b8[024]9\)?[\s.-]?\d{3}[\s.-]?\d{4}\b", "", text)
            try:
                published = date.fromisoformat(str(it.get("datePublished"))[:10])
            except ValueError:
                published = None
            return text, htmllib.unescape(it.get("headline") or ""), published
    return "", "", None


# --- el bloque de la nota que habla de cada evento ---


def _is_heading(line: str) -> bool:
    """Subtítulo de la nota: línea corta, sin punto final, que no es un precio ni un dato («Entrada: Gratuita»)."""
    return len(line) <= 110 and line[-1] not in ".:;," and "rd$" not in line and not _FIELD.match(line)


def _occurrences(title: str, t: str) -> list[tuple[int, int]]:
    """Dónde aparece el título en un texto normalizado. El modelo a veces lo acorta o lo corrige: si no está tal cual,
    se buscan sus primeras palabras largas, seguidas o casi (al menos dos, que una sola no identifica nada)."""
    n = _norm(title).strip(" \"'«»“”.")
    if not n:
        return []
    found = [m.span() for m in re.finditer(rf"(?<!\w){re.escape(n)}(?!\w)", t)]
    words = [w for w in re.findall(r"\w+", n) if len(w) > 3][:3]
    if not found and len(words) >= 2:
        found = [m.span() for m in re.finditer(r"\b" + r"\W+(?:\w+\W+){0,3}?".join(words) + r"\b", t)]
    return found


def event_blocks(titles: list[str], text: str, headline: str = "") -> dict[str, str]:
    """El trozo de la nota (normalizado) que habla de cada evento; "" si su título no aparece.

    Va desde el subtítulo que lo nombra —o desde su primera mención después de la introducción— hasta el subtítulo
    siguiente o hasta que se nombra otro evento sin subtítulo propio. Si el modelo solo propuso un evento y el titular
    lo nombra, la nota entera habla de él."""
    lines = [n for ln in text.splitlines() if (n := _norm(ln))]
    t = "\n".join(lines)
    if len(set(titles)) == 1 and _occurrences(titles[0], _norm(headline)):
        return {titles[0]: t}

    headings, pos = [], 0
    for ln in lines:
        if _is_heading(ln):
            headings.append((pos, pos + len(ln)))
        pos += len(ln) + 1
    intro_end = headings[0][0] if headings else 0

    spans, own = {}, set()
    for title in titles:
        spans[title] = _occurrences(title, t)
        for start, end in headings:
            if any(start <= s < end for s, _ in spans[title]):
                own.add(title)
                break

    out = {}
    for title in titles:
        occ = spans[title]
        if not occ:
            out[title] = ""
            continue
        if title in own:
            start, end = next(h for h in headings if any(h[0] <= s < h[1] for s, _ in occ))
        else:
            start, end = next((o for o in occ if o[0] >= intro_end), occ[0])
        stops = [h[0] for h in headings if h[0] >= end]
        stops += [s for other in titles if other != title and other not in own for s, _ in spans[other] if s >= end]
        out[title] = t[start:min([end + MAX_BLOCK, *stops])]
    return out


def _amount_in_text(n, block: str) -> bool:
    """El monto aparece en pesos en el bloque (RD$1,200, RD$ 1200 o 1.200 pesos). US$50 no cuenta."""
    if not isinstance(n, int) or isinstance(n, bool) or n <= 0:
        return False
    plain = re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", block)
    return re.search(rf"rd\$\s*{n}(?!\d)|(?<!\d){n}\s+pesos\b", plain) is not None


def _time_in_text(hhmm: str, block: str) -> bool:
    """La hora aparece en el bloque, en 12 o 24 horas (20:30, 8:30 p. m., 8 de la noche)."""
    h, m = int(hhmm[:2]), hhmm[3:]
    hours = rf"(?<![\d:])0?(?:{h}|{h % 12 or 12})"
    if re.search(rf"{hours}:{m}(?!\d)", block):
        return True
    return m == "00" and re.search(rf"{hours}\s*(?:[ap]\.?\s?m\b|de la (?:manana|tarde|noche))", block) is not None


def build_events(items: list, note_url: str, text: str, today: date, headline: str = "") -> list[Event]:
    """Pasa lo que propuso el modelo por las reglas del producto. Nada que no esté en la nota llega al sitio."""
    items = [i for i in items or [] if isinstance(i, dict) and str(i.get("title") or "").strip()]
    blocks = event_blocks([str(i["title"]) for i in items], text, headline)
    horizon = today + timedelta(days=400)
    out: list[Event] = []
    seen: set[str] = set()
    for it in items:
        title = re.sub(r"\s+", " ", str(it["title"])).strip()
        block = blocks[str(it["title"])]
        # Sin bloque, el título no está en la nota: no hay con qué contrastarlo.
        if not block or _norm(it.get("city") or "").split(",")[0] not in SDQ_CITIES:
            continue
        dates = set()
        for d in it.get("dates") or []:
            try:
                dates.add(date.fromisoformat(str(d)))
            except ValueError:
                continue
        dates = sorted(d for d in dates if d <= horizon)
        if not dates or dates[-1] < today:
            continue

        start_time = str(it.get("start_time") or "")
        start_time = start_time if _TIME.match(start_time) and _time_in_text(start_time, block) else None
        pmin, pmax = it.get("price_min"), it.get("price_max")
        pmin = pmin if _amount_in_text(pmin, block) else None
        pmax = pmax if pmin is not None and _amount_in_text(pmax, block) and pmax > pmin else None
        if pmin is not None:
            is_free = False
        elif it.get("is_free") is True and FREE_WORDS.search(block):
            is_free, pmin = True, 0
        else:
            is_free = None

        venue = re.sub(r"\s+", " ", str(it.get("venue") or "")).strip()
        desc = re.sub(r"\s+", " ", str(it.get("description") or "")).strip()
        if len(desc) > MAX_DESCRIPTION:
            desc = desc[: MAX_DESCRIPTION - 1].rstrip() + "…"
        url = f"{note_url}#{_slug(title)}-{dates[0].isoformat()}"
        if url in seen:
            continue
        seen.add(url)
        out.append(Event(
            source="revista_mercado",
            source_name="Revista Mercado",
            url=url,
            title=title,
            dates=[d.isoformat() for d in dates],
            start_time=start_time,
            venue=venue,
            zone=zone_for(venue),
            category=it.get("category") if it.get("category") in CATEGORIES else normalize_category(title),
            is_free=is_free,
            price_min=pmin,
            price_max=pmax,
            kids=guess_kids(title, desc),
            description=desc,
            needs_review=True,
        ))
    return out


class RevistaMercado(Source):
    id = "revista_mercado"
    name = "Revista Mercado"
    delay = 5.0
    extract = staticmethod(llm.extract_events)  # las pruebas lo cambian por uno falso

    def page_fingerprint(self, html: str) -> str:
        return hashlib.sha1(article(html)[0].encode()).hexdigest()

    def run(self) -> list[Event]:
        if not llm.available():
            self.log(f"[{self.id}] extracción con IA desactivada (falta AGENDA_LLM=1 o ANTHROPIC_API_KEY): no se lee.")
            return []
        after = (self.today - timedelta(days=RECENT_DAYS)).isoformat()
        posts = self.fetcher.get(API.format(after=after), delay=self.delay).json()
        notes = agenda_notes(posts)
        if not notes:
            self.log(f"[{self.id}] ninguna nota de agenda entre las {len(posts)} de los últimos {RECENT_DAYS} días.")
            return []
        events: list[Event] = []
        error: Exception | None = None
        for title, url in notes:
            try:
                events += self._read_note(title, url)
            except Exception as e:  # una nota que falla no debe perder los eventos de las demás
                self.log(f"[{self.id}] {url}: {type(e).__name__}: {e}")
                error = e
        if error and not events:
            raise error
        return events

    def _read_note(self, title: str, url: str) -> list[Event]:
        html, fp, changed = self.fetch_page(url)
        if not changed:
            self.log(f"[{self.id}] «{title}» no cambió desde la última lectura.")
            return []
        text, headline, published = article(html)
        if not text:
            self.log(f"[{self.id}] {url} no trae el texto en su JSON-LD: revisar el adaptador.")
            return []
        items = self.extract(text, url, self.today, headline or title, published)
        if items is None:
            self.log(f"[{self.id}] la extracción no devolvió un resultado usable para {url}.")
            return []
        events = build_events(items, url, text, self.today, headline or title)
        self.log(f"[{self.id}] «{title}» ({published or '?'}): el modelo propuso {len(items)}, "
                 f"{len(events)} pasan las reglas.")
        self.db.record_page(url, fp, self.now)
        return events
