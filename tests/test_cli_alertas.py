"""Aviso cuando una fuente falla: `agenda run` deja data/alerta.txt y el workflow lo convierte en una falla visible."""

from datetime import date

from agenda import cli
from agenda.http import Disallowed
from agenda.models import Event
from agenda.sources.base import Source

TODAY = date(2026, 11, 24)


def make(sid, behaviour):
    class S(Source):
        id = sid
        name = sid.upper()
        delay = 0

        def run(self):
            if isinstance(behaviour, Exception):
                raise behaviour
            return behaviour

    return S


def ev(sid):
    return Event(source=sid, source_name=sid, url=f"https://x.test/{sid}", title="Algo", dates=["2026-12-01"], venue="Sala")


def run(tmp_path, monkeypatch, sources, argv_extra=()):
    monkeypatch.setattr(cli, "SOURCES", sources)
    monkeypatch.setenv("AGENDA_ALERT", str(tmp_path / "alerta.txt"))
    monkeypatch.setattr(cli, "Fetcher", lambda: type("F", (), {"close": lambda self: None})())
    args = ["run", "--db", str(tmp_path / "a.db"), "--out", str(tmp_path / "events.json"), "--today", "2026-11-24", *argv_extra]
    return cli.main(args)


def test_failing_source_writes_alert_but_keeps_others(tmp_path, monkeypatch, capsys):
    srcs = {"bueno": make("bueno", [ev("bueno")]), "roto": make("roto", RuntimeError("se cayó")),
            "bloqueado": make("bloqueado", Disallowed("403"))}
    assert run(tmp_path, monkeypatch, srcs) == 0  # no todas fallaron: se publica lo que hay
    text = (tmp_path / "alerta.txt").read_text(encoding="utf-8")
    assert "`roto`: RuntimeError: se cayó" in text and "`bloqueado`: omitida" in text and "bueno" not in text.split("(aviso)")[0]
    assert (tmp_path / "events.json").exists()
    assert "ALERTA: 2 fuente(s)" in capsys.readouterr().out


def test_no_failures_removes_old_alert(tmp_path, monkeypatch):
    (tmp_path / "alerta.txt").write_text("- `viejo`: algo\n", encoding="utf-8")
    assert run(tmp_path, monkeypatch, {"bueno": make("bueno", [ev("bueno")])}) == 0
    assert not (tmp_path / "alerta.txt").exists()


def test_empty_source_is_only_a_notice(tmp_path, monkeypatch, capsys):
    srcs = {"bueno": make("bueno", [ev("bueno")]), "vacio": make("vacio", [])}
    assert run(tmp_path, monkeypatch, srcs) == 0
    assert not (tmp_path / "alerta.txt").exists()  # sin errores no hay alerta; solo aviso en el log
    assert "AVISO: vacio no tiene eventos próximos" in capsys.readouterr().out


def test_notices_travel_with_a_real_alert(tmp_path, monkeypatch):
    srcs = {"roto": make("roto", RuntimeError("x")), "vacio": make("vacio", []), "bueno": make("bueno", [ev("bueno")])}
    run(tmp_path, monkeypatch, srcs)
    assert "(aviso) vacio no tiene eventos próximos" in (tmp_path / "alerta.txt").read_text(encoding="utf-8")


def test_all_sources_failing_keeps_exit_code_1(tmp_path, monkeypatch):
    assert run(tmp_path, monkeypatch, {"roto": make("roto", RuntimeError("x"))}) == 1
    assert (tmp_path / "alerta.txt").exists()


def test_run_prints_event_count_not_the_last_notice(monkeypatch, tmp_path, capsys):
    """Regresión: la variable del bucle de avisos pisaba el contador y salía «Exportados <aviso> eventos»."""
    import inspect

    from agenda import cli

    src = inspect.getsource(cli.cmd_run)
    assert "for n in notices" not in src


def test_unreachable_site_alerts_only_from_third_run_in_a_row(tmp_path, monkeypatch, capsys):
    """Una caída de red (como el DNS del Teatro Nacional desde GitHub) no pone la corrida en rojo el primer día."""
    from agenda.http import Unreachable

    caido = {"bueno": make("bueno", [ev("bueno")]), "caido": make("caido", Unreachable("DNS"))}
    alerta = tmp_path / "alerta.txt"
    for _ in range(2):
        assert run(tmp_path, monkeypatch, caido) == 0
        assert not alerta.exists()
    assert "solo aviso" in capsys.readouterr().out
    run(tmp_path, monkeypatch, caido)  # 3.ª seguida: ahora sí alerta
    assert "`caido`: omitida: DNS (sitio inalcanzable, 3 corrida(s) seguida(s))" in alerta.read_text(encoding="utf-8")
    for _ in range(6):  # luego calla una semana...
        run(tmp_path, monkeypatch, caido)
        assert not alerta.exists()
    run(tmp_path, monkeypatch, caido)  # ...y vuelve a avisar a los 7 días
    assert alerta.exists()


def test_recovery_resets_the_streak(tmp_path, monkeypatch):
    from agenda.http import Unreachable

    alerta = tmp_path / "alerta.txt"
    for _ in range(2):
        run(tmp_path, monkeypatch, {"x": make("x", Unreachable("DNS")), "b": make("b", [ev("b")])})
    run(tmp_path, monkeypatch, {"x": make("x", [ev("x")]), "b": make("b", [ev("b")])})  # volvió
    run(tmp_path, monkeypatch, {"x": make("x", Unreachable("DNS")), "b": make("b", [ev("b")])})
    assert not alerta.exists()  # vuelve a contar desde 1


def test_network_errors_inside_a_source_count_as_unreachable(tmp_path, monkeypatch):
    import httpx

    srcs = {"b": make("b", [ev("b")]), "x": make("x", httpx.ConnectError("Temporary failure in name resolution"))}
    run(tmp_path, monkeypatch, srcs)
    assert not (tmp_path / "alerta.txt").exists()


def test_a_broken_page_still_alerts_right_away(tmp_path, monkeypatch):
    srcs = {"b": make("b", [ev("b")]), "x": make("x", ValueError("mismatched tag"))}
    run(tmp_path, monkeypatch, srcs)
    assert "`x`: ValueError: mismatched tag" in (tmp_path / "alerta.txt").read_text(encoding="utf-8")


def _too_many(url="https://ticketmax.org/evento/900788/"):
    import httpx

    req = httpx.Request("GET", url)
    return httpx.HTTPStatusError("Client error '429 Too Many Requests'", request=req, response=httpx.Response(429, request=req))


def test_429_only_alerts_from_third_run_in_a_row(tmp_path, monkeypatch):
    """El 18 y 19 dic 2026 Ticketmax respondió 429 y la corrida quedó en rojo cada día: ahora es aviso hasta la 3.ª."""
    srcs = {"b": make("b", [ev("b")]), "ticketmax": make("ticketmax", _too_many())}
    alerta = tmp_path / "alerta.txt"
    for _ in range(2):
        assert run(tmp_path, monkeypatch, srcs) == 0
        assert not alerta.exists()
    run(tmp_path, monkeypatch, srcs)
    assert "`ticketmax`: HTTPStatusError" in alerta.read_text(encoding="utf-8")


def test_events_read_before_a_failure_are_kept(tmp_path, monkeypatch):
    import json

    err = _too_many()
    err.partial_events = [ev("parcial")]
    run(tmp_path, monkeypatch, {"b": make("b", [ev("b")]), "parcial": make("parcial", err)})
    data = json.loads((tmp_path / "events.json").read_text(encoding="utf-8"))
    data = data.get("events", data) if isinstance(data, dict) else data
    assert "https://x.test/parcial" in json.dumps(data)
