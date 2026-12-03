"""Aviso a buscadores con IndexNow (Bing, Yandex, Seznam, Naver...) cuando cambia la agenda publicada.

Uso (lo corre el workflow diario solo si la corrida publicó cambios):  python -m agenda.indexnow

La clave es pública por diseño: el protocolo pide servirla en el propio sitio, en docs/<clave>.txt, para que el
buscador compruebe que el aviso viene del dueño. Las URLs salen de docs/sitemap.xml. Un fallo aquí solo se avisa en
el log: nunca debe tumbar la publicación.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import httpx

DOCS = Path(__file__).resolve().parent.parent / "docs"
HOST = "agendasdq.com"
ENDPOINT = "https://api.indexnow.org/indexnow"
_CLAVE = re.compile(r"^[0-9a-f]{32}$")


def clave(docs: Path = DOCS) -> str:
    """La única docs/<32 hex>.txt cuyo contenido es su propio nombre."""
    halladas = [p.stem for p in docs.glob("*.txt") if _CLAVE.match(p.stem) and p.read_text(encoding="utf-8").strip() == p.stem]
    if len(halladas) != 1:
        raise ValueError(f"se esperaba una clave de IndexNow en {docs} y hay {len(halladas)}")
    return halladas[0]


def urls_del_sitemap(docs: Path = DOCS) -> list[str]:
    xml = (docs / "sitemap.xml").read_text(encoding="utf-8")
    return [u for u in re.findall(r"<loc>([^<]+)</loc>", xml) if u.startswith(f"https://{HOST}/")]


def payload(docs: Path = DOCS) -> dict:
    k = clave(docs)
    return {"host": HOST, "key": k, "keyLocation": f"https://{HOST}/{k}.txt", "urlList": urls_del_sitemap(docs)}


def avisar(docs: Path = DOCS, transport: httpx.BaseTransport | None = None, log=print) -> bool:
    try:
        datos = payload(docs)
        if not datos["urlList"]:
            log("IndexNow: el sitemap no trae URLs; no se avisa")
            return False
        with httpx.Client(timeout=30.0, transport=transport) as c:
            r = c.post(ENDPOINT, json=datos)
        # 200 = recibido; 202 = recibido, la clave se validará después.
        if r.status_code in (200, 202):
            log(f"IndexNow: avisadas {len(datos['urlList'])} URL(s) (HTTP {r.status_code})")
            return True
        log(f"AVISO: IndexNow respondió HTTP {r.status_code}: {r.text[:200]}")
    except (OSError, ValueError, httpx.HTTPError) as exc:
        log(f"AVISO: no se pudo avisar a IndexNow ({exc})")
    return False


if __name__ == "__main__":
    avisar()
    sys.exit(0)  # nunca falla el workflow por esto
