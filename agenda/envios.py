"""Eventos enviados con el formulario «Publica tu evento» -> bloques para agenda/series_recurrentes.json.

Las respuestas del formulario (Google Forms) llegan a una hoja de Google. Edwin (o Claude) revisa cada fila contra el
enlace oficial y escribe «Aprobado» en la columna Estado. Después:

    python -m agenda.envios respuestas.csv          # la hoja descargada como CSV (Archivo > Descargar > .csv)

imprime un bloque de serie por cada fila aprobada, listo para revisar y pegar en la lista `series` de
agenda/series_recurrentes.json. No escribe ningún archivo ni publica nada: el bloque sale con `"active": false` y se
activa a mano al pegarlo, después de mirarlo. El correo de contacto nunca se copia (va solo en la hoja).

Reglas que aplica (las mismas de la agenda):
- Sin hora en el envío, `start_time` queda null («Hora por confirmar»).
- «Gratis» solo si el envío marcó Gratis; «De pago» con un monto que se entiende da `paid` con min y max; lo demás,
  `unconfirmed`.
- `confidence` es `sin_verificar` hasta que quien revisa lo cambie a `oficial` (si el enlace es del organizador y
  confirma los datos) o `listado`.

Los títulos de columna son los del formulario que crea scripts/publica_formulario.gs. Si se cambia una pregunta allí,
hay que cambiarla aquí también.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from datetime import date
from pathlib import Path

from agenda.paginas import slugify

COL = {
    "titulo": "Título del evento",
    "fecha": "Fecha",
    "hora": "Hora de inicio",
    "otras": "Otras fechas y horas",
    "lugar": "Lugar",
    "direccion": "Dirección o sector",
    "precio": "Precio",
    "monto": "Monto en RD$",
    "categorias": "Categoría",
    "enlace": "Enlace oficial",
    "flyer": "Enlace al flyer",
    "descripcion": "Descripción breve",
    "quien": "¿Quién envía?",
    "marca": "Marca temporal",
    "estado": "Estado",
    "notas": "Notas de revisión",
}
# Opciones del formulario -> categorías de series_recurrentes.json (Literatura y lo demás van en Cultura).
CATEGORIAS = {"música": "Música", "teatro": "Teatro", "danza": "Danza", "arte": "Arte", "cine": "Cine",
              "gastronomía": "Gastronomía", "literatura": "Cultura", "otra": "Cultura", "cultura": "Cultura"}


def fecha_iso(texto: str) -> str | None:
    """«2026-12-05», «5/12/2026» o «05/12/2026 14:03:00» (hoja en español: día/mes/año) -> «2026-12-05»."""
    texto = (texto or "").strip()
    if m := re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", texto):
        a, mes, d = map(int, m.groups())
    elif m := re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", texto):
        d, mes, a = map(int, m.groups())
    else:
        return None
    try:
        return date(a, mes, d).isoformat()
    except ValueError:
        return None


def hora_24(texto: str) -> str | None:
    """«20:30», «20:30:00», «8:30 p. m.» o «8:30 PM» -> «20:30». Vacío o ilegible -> None (no se inventa)."""
    t = (texto or "").strip().lower().replace(".", "").replace(" ", "")
    m = re.match(r"(\d{1,2}):(\d{2})(?::\d{2})?(am|pm)?$", t)
    if not m:
        return None
    h, mi, ampm = int(m.group(1)), int(m.group(2)), m.group(3)
    if ampm == "pm" and h < 12:
        h += 12
    elif ampm == "am" and h == 12:
        h = 0
    if h > 23 or mi > 59:
        return None
    return f"{h:02d}:{mi:02d}"


def precio(tipo: str, monto: str) -> dict:
    tipo = (tipo or "").strip().lower()
    if tipo.startswith("gratis"):
        return {"status": "free"}
    if tipo.startswith("de pago"):
        nums = [int(n.replace(",", "").replace(".", "")) for n in re.findall(r"\d[\d,.]*", monto or "")]
        nums = [n for n in nums if n > 0]
        if nums:
            return {"status": "paid", "min": min(nums), "max": max(nums)}
    return {"status": "unconfirmed"}


def categorias(texto: str) -> list[str]:
    salida = []
    for parte in re.split(r"[,;]", texto or ""):
        clave = parte.strip().lower().split(" ")[0] if parte.strip() else ""
        cat = CATEGORIAS.get(clave)
        if cat and cat not in salida:
            salida.append(cat)
    return salida[:2] or ["Cultura"]


def bloque(fila: dict, hoy: date) -> dict:
    g = lambda k: (fila.get(COL[k]) or "").strip()  # noqa: E731
    titulo, fecha = g("titulo"), fecha_iso(g("fecha"))
    if not titulo or not fecha:
        raise ValueError(f"falta título o fecha legible ({titulo!r}, {g('fecha')!r})")
    enlace = g("enlace")
    lugar = ", ".join(x for x in [g("lugar"), g("direccion")] if x) or None
    cats = categorias(g("categorias"))
    notas = [f"Enviado con el formulario «Publica tu evento» el {fecha_iso(g('marca')) or g('marca')} "
             f"({g('quien') or 'sin decir quién'})."]
    if g("otras"):
        notas.append(f"Otras fechas según el envío (agregarlas a pattern.dates si se confirman): {g('otras')}")
    if g("flyer"):
        notas.append(f"Flyer: {g('flyer')}")
    if g("notas"):
        notas.append(f"Revisión: {g('notas')}")
    return {
        "id": f"{slugify(titulo, 40)}-{fecha}",
        "title": titulo,
        "active": False,
        "pattern": {"freq": "dates", "dates": [fecha]},
        "start_time": hora_24(g("hora")),
        "end_time": None,
        "valid_from": None,
        "valid_until": None,
        "exceptions": [],
        "venue": lugar,
        "category": cats,
        "price": precio(g("precio"), g("monto")),
        "description": g("descripcion")[:280] or None,
        "url": enlace,
        "sources": [{"name": "Formulario «Publica tu evento»" + (f" ({g('quien')})" if g("quien") else ""),
                     "url": enlace, "seen": hoy.isoformat(),
                     "says": "Datos enviados con el formulario; comparar con el enlace oficial antes de activar"}],
        "confidence": "sin_verificar",
        "last_confirmed": hoy.isoformat(),
        "stale_after_days": 30,
        "notes": " ".join(notas),
    }


def aprobados(ruta: Path, hoy: date) -> tuple[list[dict], list[str]]:
    with open(ruta, encoding="utf-8-sig", newline="") as f:
        filas = list(csv.DictReader(f))
    bloques, errores = [], []
    for n, fila in enumerate(filas, start=2):  # la fila 1 de la hoja son los títulos
        if (fila.get(COL["estado"]) or "").strip().lower() != "aprobado":
            continue
        try:
            bloques.append(bloque(fila, hoy))
        except ValueError as err:
            errores.append(f"Fila {n}: {err}")
    return bloques, errores


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("Uso: python -m agenda.envios respuestas.csv", file=sys.stderr)
        return 2
    bloques, errores = aprobados(Path(argv[0]), date.today())
    for e in errores:
        print(e, file=sys.stderr)
    print(json.dumps(bloques, ensure_ascii=False, indent=2))
    print(f"{len(bloques)} aprobados. Revisa cada bloque, pon \"active\": true y pégalo en "
          "agenda/series_recurrentes.json.", file=sys.stderr)
    return 1 if errores else 0


if __name__ == "__main__":
    raise SystemExit(main())
