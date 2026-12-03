"""Títulos descartados: eventos de prueba y títulos genéricos no se publican."""

import json
from datetime import date

from agenda import descartes
from agenda.db import DB
from agenda.export import export_json
from agenda.models import Event


def ev(title, url="https://x.test/1"):
    return Event(source="tix", source_name="TIX", url=url, title=title, dates=["2026-12-05"], venue="Sala")


def test_clave_ignora_mayusculas_acentos_y_signos():
    assert descartes.clave("¡Inscríbete!") == descartes.clave("inscribete") == "inscribete"
    assert descartes.clave("  Prueba   JADE ") == "prueba jade"


def test_archivo_real_trae_los_dos_casos():
    lista = descartes.cargar()
    assert {"prueba jade", "inscribete"} <= lista


def test_solo_titulo_entero():
    d = {"inscribete"}
    quedan = descartes.filtrar([ev("Inscríbete"), ev("Taller: inscríbete ya", "https://x.test/2")], d)
    assert [e.title for e in quedan] == ["Taller: inscríbete ya"]


def test_export_omite_y_lo_dice_en_el_log(tmp_path):
    db = DB(tmp_path / "a.db")
    for i, t in enumerate(["prueba jade", "Concierto real"]):
        db.upsert_event(ev(t, f"https://x.test/{i}"), "2026-12-03T10:00:00")
    log = []
    n = export_json(db, tmp_path / "events.json", date(2026, 12, 3), log=log.append, venues=None,
                    descartados={"prueba jade"})
    titulos = [e["title"] for e in json.loads((tmp_path / "events.json").read_text(encoding="utf-8"))["events"]]
    assert n == 1 and titulos == ["Concierto real"]
    assert any("descartado" in l for l in log) and any("prueba jade" in l for l in log)
