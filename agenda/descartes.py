"""Títulos que no se publican (agenda/titulos_descartados.json): eventos de prueba y títulos genéricos.

La comparación es del título entero, sin mayúsculas, acentos ni signos, para no descartar por error un evento real
que solo contenga la palabra (un «Taller: inscríbete ya» sí se publica).
"""

from __future__ import annotations

import json
from pathlib import Path

from agenda.dedupe import norm_text

ARCHIVO = Path(__file__).with_name("titulos_descartados.json")


def clave(titulo: str | None) -> str:
    return norm_text(titulo)


def cargar(path: Path = ARCHIVO) -> set[str]:
    datos = json.loads(Path(path).read_text(encoding="utf-8"))
    return {clave(t) for t in datos.get("titulos", []) if clave(t)}


def filtrar(eventos: list, descartados: set[str], log=None) -> list:
    """Quita los eventos cuyo título está en la lista y los nombra en el log."""
    fuera = [e for e in eventos if clave(e.title) in descartados]
    if log and fuera:
        log(f"{len(fuera)} evento(s) descartado(s) por título (agenda/titulos_descartados.json):")
        for e in fuera:
            log(f"   - {e.title}  ({e.source}, {e.url})")
    return [e for e in eventos if clave(e.title) not in descartados]
