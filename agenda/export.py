"""Exporta los eventos próximos como JSON para el frontend (misma forma que el prototipo)."""

from __future__ import annotations

import json
import os
from datetime import date, datetime, timezone
from pathlib import Path

from agenda import descartes, estatico, paginas
from agenda import venues as venues_mod
from agenda.db import DB
from agenda.dedupe import dedupe
from agenda.models import Event


def _load_venues(log):
    """Los lugares son un extra: si el archivo falla, los eventos se publican igual."""
    try:
        return venues_mod.default()
    except (OSError, ValueError) as exc:
        if log:
            log(f"AVISO: no se pudo leer agenda/venues.json ({exc}); los eventos salen sin coordenadas")
        return None


def _load_descartados(log):
    """Si la lista no se puede leer, se publica todo y se avisa: no debe tumbar la exportación."""
    try:
        return descartes.cargar()
    except (OSError, ValueError) as exc:
        if log:
            log(f"AVISO: no se pudo leer agenda/titulos_descartados.json ({exc}); no se descarta ningún título")
        return set()


# Freno: si una corrida trae muchos menos eventos que lo publicado, no publica y avisa (una fuente que de pronto
# devuelve basura o una base perdida no deben vaciar el sitio ni borrar páginas ya indexadas).
FRENO_MINIMO = 20  # por debajo de esto lo publicado es muy poco para comparar
FRENO_PROPORCION = 0.5  # publica solo si trae al menos la mitad de lo publicado


class FrenoPublicacion(Exception):
    pass


def _publicados(path: Path) -> int | None:
    try:
        return int(json.loads(path.read_text(encoding="utf-8"))["count"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def export_json(db: DB, path: str | Path, today: date, log=None, venues=None, descartados=None) -> int:
    """Escribe los eventos próximos, con los repetidos entre fuentes ya unidos. Devuelve cuántos.

    Si junto a events.json está index.html (docs/), además escribe ahí la lista de los próximos 7 días para los
    buscadores y regenera sitemap.xml (agenda/estatico.py).

    Cada evento cuyo lugar está en agenda/venues.json lleva `venueId` (y `address` si se conoce); si el lugar tiene coordenadas, también
    `lat`, `lng` y `geoPrecision`. Junto a events.json se escribe venues.json con los lugares de esos eventos.
    """
    raw = [Event(**p) for p in db.upcoming(today)]
    raw = descartes.filtrar(raw, descartados if descartados is not None else _load_descartados(log), log)
    merged = dedupe(raw)
    book = venues if venues is not None else _load_venues(log)
    events = []
    ids: list[list[str]] = []  # claves de cada fuente de cada evento (para reconocer su página aunque cambie)
    used: dict[str, venues_mod.Venue] = {}
    unknown: dict[str, int] = {}
    for m in merged:
        pub = m.event.to_public()
        pub["sources"] = [{"srcName": s["name"], "srcUrl": s["url"]} for s in m.sources]
        if book is not None and m.event.venue:
            v = book.find(m.event.venue)
            if v is None:
                unknown[m.event.venue] = unknown.get(m.event.venue, 0) + 1
            else:
                used[v.id] = v
                pub["venueId"] = v.id
                if v.address:  # el sitio la usa para el enlace «Ver en Google Maps»
                    pub["address"] = v.address
                if v.has_coords:
                    pub["lat"], pub["lng"], pub["geoPrecision"] = v.lat, v.lng, v.precision
        events.append(pub)
        ids.append(sorted({paginas.clave_fuente(s["id"], s["url"]) for s in m.sources} | {m.event.key}))
    if log and book is not None:
        if unknown:
            log(f"{len(unknown)} lugar(es) sin registrar en agenda/venues.json (agrégalos para ubicarlos en el mapa):")
            for name, n in sorted(unknown.items()):
                log(f"   - {name}  ({n} evento{'s' if n != 1 else ''})")
        pending = [v.name for v in used.values() if not v.has_coords]
        if pending:
            log(f"{len(pending)} lugar(es) registrados pero sin coordenadas: {', '.join(sorted(pending))}")
    if log:
        joined = [m for m in merged if len(m.sources) > 1]
        if joined:
            log(f"{len(raw) - len(merged)} repetido(s) unidos en {len(joined)} evento(s):")
            for m in joined:
                log(f"   - {m.event.title}  ({', '.join(s['id'] for s in m.sources)})")
                for c in m.conflicts:
                    log(f"       ! {c}")
    path = Path(path)
    antes = _publicados(path)
    if (antes is not None and antes >= FRENO_MINIMO and len(events) < antes * FRENO_PROPORCION
            and os.environ.get("AGENDA_FORZAR_PUBLICACION") != "1"):
        raise FrenoPublicacion(
            f"la corrida trae {len(events)} eventos y lo publicado tiene {antes}: no se publicó nada. Si la baja es real, "
            "corre el workflow a mano con «forzar» (AGENDA_FORZAR_PUBLICACION=1).")
    # Páginas propias (Fase 2 de SEO), solo si events.json va junto al sitio (docs/).
    registro = paginas.Registro(path.parent / paginas.REGISTRO) if (path.parent / "index.html").exists() else None
    if registro is not None:
        paginas.asignar(events, ids, registro)
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "today": today.isoformat(),
        "count": len(events),
        "events": events,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    if book is not None:
        places = {
            "generated_at": out["generated_at"],
            "count": len(used),
            "venues": [v.to_public() for v in sorted(used.values(), key=lambda v: v.id)],
        }
        path.with_name("venues.json").write_text(json.dumps(places, ensure_ascii=False, indent=2), encoding="utf-8")
    # Lista para buscadores dentro de index.html y sitemap.xml, si events.json va junto al sitio (docs/).
    urls = paginas.generar(path.parent, events, registro, today, book, log) if registro is not None else None
    estatico.publicar(path.parent, events, today, log, urls)
    return len(events)
