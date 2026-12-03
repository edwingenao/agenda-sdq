"""IndexNow: la clave servida en docs/, las URLs del sitemap y que un fallo no rompa nada."""

import json

import httpx

from agenda import indexnow

CLAVE = "0123456789abcdef0123456789abcdef"


def docs(tmp_path, clave=CLAVE):
    (tmp_path / f"{clave}.txt").write_text(clave, encoding="utf-8")
    (tmp_path / "sitemap.xml").write_text(
        '<urlset><url><loc>https://agendasdq.com/</loc></url><url><loc>https://otro.test/x</loc></url></urlset>',
        encoding="utf-8")
    return tmp_path


def test_la_clave_real_esta_en_docs():
    k = indexnow.clave()
    assert (indexnow.DOCS / f"{k}.txt").read_text(encoding="utf-8").strip() == k


def test_payload(tmp_path):
    p = indexnow.payload(docs(tmp_path))
    assert p == {"host": "agendasdq.com", "key": CLAVE, "keyLocation": f"https://agendasdq.com/{CLAVE}.txt",
                 "urlList": ["https://agendasdq.com/"]}


def test_avisar_manda_el_payload(tmp_path):
    vistos = []

    def handler(req):
        vistos.append((str(req.url), json.loads(req.content)))
        return httpx.Response(202)

    log = []
    assert indexnow.avisar(docs(tmp_path), httpx.MockTransport(handler), log.append)
    assert vistos[0][0] == indexnow.ENDPOINT and vistos[0][1]["key"] == CLAVE
    assert "avisadas 1" in log[0]


def test_un_error_solo_avisa(tmp_path):
    log = []
    assert not indexnow.avisar(docs(tmp_path), httpx.MockTransport(lambda r: httpx.Response(403, text="no")), log.append)
    assert "HTTP 403" in log[0]
    sin_clave = tmp_path / "vacio"
    sin_clave.mkdir()
    assert not indexnow.avisar(sin_clave, log=log.append)
    assert "no se pudo avisar" in log[-1]
