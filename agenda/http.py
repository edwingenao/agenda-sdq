"""Cliente HTTP cortés: respeta robots.txt (con comodines), espera entre peticiones y reintenta."""

from __future__ import annotations

import os
import time
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx
from protego import Protego

from agenda import __version__

AGENT = "AgendaCulturalSDQ"


class Disallowed(Exception):
    """robots.txt no permite la URL (o no se pudo leer robots.txt)."""


class Unreachable(Disallowed):
    """El sitio no respondió (DNS, conexión, tiempo agotado o 5xx) al leer robots.txt: suele ser pasajero."""


def retry_after_seconds(value: str | None) -> float | None:
    """Segundos que pide la cabecera Retry-After (número o fecha HTTP); None si no viene o no se entiende."""
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())


class Fetcher:
    ROBOTS_ATTEMPTS = 3
    ROBOTS_RETRY_WAIT = 10.0  # segundos; la espera crece: 10 s y 20 s
    # 429 (demasiadas peticiones): Ticketmax empezó a responderlo el 18 dic 2026 a mitad de su lista de eventos.
    # Se espera lo que pida Retry-After (o 30 s, 60 s...), sin pasar de RATE_LIMIT_MAX_WAIT, y desde ahí ese sitio
    # va más despacio el resto de la corrida (la pausa entre peticiones se duplica, hasta RATE_LIMIT_MAX_DELAY).
    RATE_LIMIT_ATTEMPTS = 3
    RATE_LIMIT_WAIT = 30.0
    RATE_LIMIT_MAX_WAIT = 120.0
    RATE_LIMIT_MAX_DELAY = 20.0

    def __init__(
        self,
        default_delay: float = 3.0,
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
        sleep=time.sleep,
        clock=time.monotonic,
    ):
        contact = os.environ.get("AGENDA_CONTACT", "define AGENDA_CONTACT con tu correo")
        ua = f"{AGENT}/{__version__} (proyecto personal; contacto: {contact})"
        self.default_delay = default_delay
        self._sleep = sleep
        self._clock = clock
        self._client = httpx.Client(
            headers={"User-Agent": ua, "Accept-Language": "es-DO,es;q=0.9,en;q=0.5"},
            timeout=timeout,
            follow_redirects=True,
            transport=transport,
        )
        self._robots: dict[str, Protego] = {}
        self._last: dict[str, float] = {}
        self._slow: dict[str, float] = {}  # pausa mínima subida para un sitio que respondió 429

    def close(self) -> None:
        self._client.close()

    def _robots_for(self, url: str) -> Protego:
        p = urlparse(url)
        origin = f"{p.scheme}://{p.netloc}"
        if origin in self._robots:
            return self._robots[origin]
        # Un fallo de red pasajero (DNS, conexión, tiempo agotado) o un 5xx se reintenta: antes, un solo fallo de DNS
        # en el runner de GitHub dejaba la fuente entera fuera del día. Si sigue fallando, se omite por precaución.
        r: httpx.Response | None = None
        err: Exception | None = None
        for attempt in range(self.ROBOTS_ATTEMPTS):
            if attempt:
                self._sleep(self.ROBOTS_RETRY_WAIT * attempt)
            try:
                r = self._client.get(origin + "/robots.txt")
            except httpx.HTTPError as e:
                r, err = None, e
                continue
            if r.status_code < 500:
                break
        if r is None:
            raise Unreachable(
                f"no se pudo leer robots.txt de {origin} tras {self.ROBOTS_ATTEMPTS} intentos: {err}"
            ) from err
        if r.status_code == 200:
            rp = Protego.parse(r.text)
        elif 400 <= r.status_code < 500:
            rp = Protego.parse("")  # sin robots.txt: todo permitido
        else:
            raise Unreachable(f"robots.txt de {origin} respondió {r.status_code}; se omite por precaución")
        self._robots[origin] = rp
        return rp

    def allowed(self, url: str) -> bool:
        return self._robots_for(url).can_fetch(url, AGENT)

    def get(self, url: str, delay: float | None = None, params: dict | None = None) -> httpx.Response:
        rp = self._robots_for(url)
        if not rp.can_fetch(url, AGENT):
            raise Disallowed(f"robots.txt no permite {url}")
        host = urlparse(url).netloc
        wait = max(self.default_delay if delay is None else delay, rp.crawl_delay(AGENT) or 0, self._slow.get(host, 0))
        last = self._last.get(host)
        if last is not None:
            elapsed = self._clock() - last
            if elapsed < wait:
                self._sleep(wait - elapsed)
        err: Exception | None = None
        failures = 0  # caídas de red o 5xx: hasta 3 intentos, como antes
        limited = 0  # respuestas 429: su propia cuenta, hasta RATE_LIMIT_ATTEMPTS
        while True:
            try:
                r = self._client.get(url, params=params)
                self._last[host] = self._clock()
                if r.status_code >= 500:
                    raise httpx.HTTPStatusError("5xx", request=r.request, response=r)
                r.raise_for_status()
                return r
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as e:
                err = e
                self._last[host] = self._clock()
                status = e.response.status_code if isinstance(e, httpx.HTTPStatusError) else None
                if status == 429:
                    limited += 1
                    self._slow[host] = min(max(wait, 1.0) * 2, self.RATE_LIMIT_MAX_DELAY)
                    if limited >= self.RATE_LIMIT_ATTEMPTS:
                        break
                    asked = retry_after_seconds(e.response.headers.get("Retry-After"))
                    pause = asked if asked is not None else self.RATE_LIMIT_WAIT * limited
                    self._sleep(min(pause, self.RATE_LIMIT_MAX_WAIT))
                    continue
                if status is not None and status < 500:
                    break
                failures += 1
                if failures >= 3:
                    break
                self._sleep(2 * failures)
        assert err is not None
        raise err
