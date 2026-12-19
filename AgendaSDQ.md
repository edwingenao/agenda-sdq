# Agenda SDQ

Agenda cultural de Santo Domingo: música, cultura y planes gratis, en un solo lugar y actualizada cada día.
Proyecto personal de Edwin.

Este archivo es el punto de partida de cualquier sesión de Claude (claude.ai, claude.ai/code o Claude Code).
Léelo antes de tocar código o documentos del proyecto.

## Dónde vive cada cosa

| Qué | Dónde |
|---|---|
| Código (fuente de verdad) | https://github.com/edwingenao/agenda-sdq, rama `main` |
| Sitio publicado | https://agendasdq.com/ (GitHub Pages, carpeta `docs/`) |
| Datos que lee el sitio | `docs/events.json`, lo regenera el workflow diario |
| Decisiones e investigación | Documentos de Claude Docs (abajo) |

Documentos de Claude Docs:

- [Fuentes de la Agenda Cultural de Santo Domingo](https://claude.ai/artifact/Xu1Bo35kqWsjBUwhwUDY9M): todas las fuentes investigadas.
- [Primeras fuentes de eventos](https://claude.ai/artifact/1jqHEPHtNUVRvWGca6PMEh): pruebas de cada fuente.
- [Campos de cada evento](https://claude.ai/artifact/TJCe65gpmhnFhcrK3sLjBC): qué datos lleva un evento y sus reglas.
- [Esquema de base de datos](https://claude.ai/artifact/JWnFzEmJeU2tSd1WbZ9RQi): diseño de la base (el código actual usa una versión más simple, ver abajo).
- [Agenda SDQ (prototipo)](https://claude.ai/artifact/D54A6wtApPGoduUJjNtw8P) y dos lienzos de diseño: origen del diseño de `docs/index.html`.

Si un documento y el código no coinciden, manda el código; actualiza el documento o anota la diferencia aquí.

## Cómo funciona

1. **Scraper** (`agenda/`, Python): un adaptador por fuente en `agenda/sources/`. Cada uno devuelve `Event`
   (`agenda/models.py`). `python -m agenda run` lee todas las fuentes y guarda cada una por separado en SQLite
   (`data/agenda.db`, no se versiona).
2. **Exportación** (`agenda/export.py`): toma los eventos próximos, une los repetidos entre fuentes
   (`agenda/dedupe.py`) y escribe `docs/events.json`. Antes omite los títulos de `agenda/titulos_descartados.json` (eventos de prueba y
   títulos genéricos, comparados enteros sin mayúsculas ni acentos) y los nombra en el log.
   Al exportar, cada evento cuyo lugar está en `agenda/venues.json` gana `venueId` y, si el lugar tiene coordenadas,
   `lat`, `lng` y `geoPrecision`; además se escribe `docs/venues.json` con los lugares de esos eventos (ver "Lugares y mapa").
3. **Workflow** (`.github/workflows/scrape.yml`): corre a diario a las 6:17 a. m. de Santo Domingo y publica
   `events.json` y `venues.json`. Necesita la variable de repositorio `AGENDA_CONTACT` (ya definida). El secreto `ANTHROPIC_API_KEY` (ya definido) solo se usa
   para la extracción de respaldo con IA (`agenda/llm.py`): páginas del CCE o del Teatro Nacional que los selectores no logran leer
   y anuncios sueltos de Jazz en Dominicana, todo marcado para revisión. Ya no lo usa ninguna fuente como lectura principal.
   Si una fuente falla (error o bloqueo), `python -m agenda run` escribe `data/alerta.txt`, el workflow publica igual lo que sí se
   leyó y luego termina en rojo con la lista en su resumen: GitHub avisa por correo. Una fuente sin eventos próximos en la base
   solo sale como aviso en el log (puede ser normal: SIC, Casa de Teatro); esos avisos se copian al resumen solo cuando hay
   una falla, así que no son errores nuevos. Un fallo de red al leer robots.txt (DNS, conexión, 5xx) se reintenta 3 veces
   (esperas de 10 y 20 s) antes de omitir la fuente; si el sitio sigue caído, la fuente queda fuera ese día y sus eventos ya
   guardados en la base se siguen publicando. Esa caída de red (sitio inalcanzable) solo es aviso las dos primeras corridas
   seguidas; alerta (rojo y correo) a la 3.ª y luego una vez por semana mientras siga caído. La racha vive en la tabla
   `source_failures` de `data/agenda.db` y se borra cuando la fuente vuelve. Un error de otro tipo (la página cambió, un bug)
   alerta enseguida. Antes del 3 dic 2026 el Teatro Nacional ponía en rojo casi cada corrida por fallas de DNS desde GitHub.
   Un 429 (demasiadas peticiones) cuenta igual que una caída de red: `agenda/http.py` espera lo que pida `Retry-After`
   (o 30 y 60 s, nunca más de 120 s), reintenta hasta 3 veces y desde ahí va más despacio con ese sitio. Lo que una fuente leyó
   antes de fallar se guarda. Ticketmax empezó a responder 429 el 18 dic 2026 y eso puso en rojo las corridas del 18 y 19.
   La base `data/agenda.db` se guarda en la caché de GitHub también cuando la corrida termina en rojo (antes solo en verde,
   y los días con una falla se perdía lo leído y la racha de fallas).
4. **Sitio** (`docs/index.html`, con su CSS en `docs/app.css` y su JavaScript en `docs/app.js`, compartidos por todas las páginas):
   una sola página sin dependencias que carga `/events.json`. Al compartir el enlace sale una vista
   previa (etiquetas Open Graph y `docs/og.png`, 1200×630). Pantallas Bienvenida, Hoy,
   Calendario, Guardados y detalle. Desde 1180 px de ancho usa el diseño de escritorio (barra superior, filtros
   a la izquierda, mes en cuadrícula y panel de agenda o detalle a la derecha); abajo de eso, el de celular.
   **Para buscadores (Fase 1 de SEO, dic 2026):** al exportar, `agenda/estatico.py` escribe dentro de `index.html`, entre
   `<!--lista-->` y `<!--/lista-->`, la lista de eventos de hoy y los próximos 7 días (HTML simple, mismas reglas de hora y precio),
   y regenera `docs/sitemap.xml`. El JavaScript la reemplaza al cargar. Si faltan los marcadores, avisa en el log y no toca el archivo.
   **Páginas propias (Fase 2 de SEO, 3 dic 2026):** al exportar, `agenda/paginas.py` escribe en `docs/` una página por evento
   (`/evento/<titulo>-<aaaa-mm-dd>/`, decisión de Edwin del 3 dic: título + fecha de la primera función), una por serie curada que se
   repite (`/serie/<titulo>/`, por ejemplo Domingos de Bonyé, en vez de una por domingo), `/hoy/`, `/fin-de-semana/`, `/gratis/`, una por
   chip (`/musica/`, `/teatro-y-danza/`, `/arte/`, `/gastronomia/`, `/cultura/`), una por lugar de `venues.json` (`/lugares/<id>/`) y
   `/acerca/`, `/privacidad/` y `/publica/` («Publica tu evento», ver abajo). Cada evento de `events.json` trae su `url`. **Las URLs no cambian:** `docs/paginas.json` guarda el slug de cada página con
   las claves de todas las fuentes del evento, así que si la fuente corrige el título o el evento se une con otra fuente, sigue en la misma
   URL (no se edita a mano). Cada página de evento lleva datos estructurados `Event` (uno por función; `startDate` solo con fecha si no hay
   hora; `offers` solo con precio conocido; `isAccessibleForFree` solo si la fuente dice gratis; `geo` solo con precisión `edificio`) y su
   imagen por categoría (`docs/og/<chip>.png`, 1200×630). Un evento que ya pasó conserva su página con «Este evento ya pasó», `noindex`
   y fuera del sitemap (uno que la fuente quitó antes de su fecha dice que ya no aparece en la agenda); se borra un año después. Un
   lugar sin eventos próximos queda `noindex`. En las páginas de lista y de evento vigente la app toma el control en ese estado
   (`data-ruta` en `#app`); las tarjetas son enlaces `<a href>`, el detalle abierto cambia la dirección (`history.pushState`, Atrás
   lo cierra) y «Compartir por WhatsApp» manda la URL del evento, que trae su propia vista previa. El sitemap lleva todas las páginas indexables.
   **Freno:** si una corrida trae menos de la mitad de los eventos ya publicados (con 20 o más publicados), no publica nada y la corrida
   termina en rojo (correo de GitHub). Si la baja es real, correr el workflow a mano marcando «forzar» (`AGENDA_FORZAR_PUBLICACION=1`).
   **Pie y cabecera (4 dic 2026):** todas las pantallas y páginas llevan el botón «Publica tu evento» arriba a la derecha y un pie
   legal: «© <año> Agenda SDQ», el correo de contacto (`CONTACTO` en `agenda/estatico.py` y en `docs/app.js`; por ahora el de Edwin),
   el aviso de que los datos vienen de cada fuente y enlaces a Acerca de, Privacidad y Publica tu evento. `/privacidad/` dice que no
   hay cuentas, cookies de rastreo ni analítica, que Guardados vive en el navegador y que el correo del formulario no se publica.
   Archivos fijos en `docs/`: `robots.txt`, `404.html`, `favicon.svg`, `apple-touch-icon.png`, `og/` y `CNAME` (nunca se borra).
   Search Console (propiedad de dominio, verificada por DNS) tiene enviado `https://agendasdq.com/sitemap.xml`; Bing Webmaster Tools
   se importó desde Search Console el 3 dic 2026. Cuando una corrida publica cambios, el workflow avisa por **IndexNow**
   (`python -m agenda.indexnow`, Bing y otros) con las URLs del sitemap; la clave es pública por diseño y vive en `docs/<clave>.txt`.

## Eventos enviados por el público («Publica tu evento», dic 2026)

Decisión de Edwin (3 dic 2026): un canal abierto para que organizadores y público envíen eventos, inspirado en el «Publica tu
evento» de au-agenda.com, pero **sin cuentas ni cobros** y con **revisión antes de publicar** (precios verificados y curaduría).

- **Formulario:** Google Forms en la cuenta de Edwin, creado con `scripts/publica_formulario.gs` (instrucciones dentro). Pide
  título, fecha, hora, otras fechas, lugar, dirección, precio (Gratis / De pago / Todavía no se sabe) y monto, hasta 2 categorías,
  enlace oficial (obligatorio, para verificar), enlace al flyer, descripción (280), quién envía y un correo opcional. El flyer va
  como enlace porque Google Forms no deja subir archivos sin iniciar sesión.
- **Respuestas:** llegan a la hoja «Publica tu evento · respuestas», con dos columnas de revisión a la derecha: `Estado`
  (Pendiente, Aprobado, Rechazado, Publicado) y `Notas de revisión`. La hoja tiene correos de contacto: **nunca** se copia al repo.
- **En el sitio:** `/publica/` (generada por `agenda/paginas.py`) explica el criterio y enlaza al formulario. El enlace público va en
  `FORMULARIO_URL` (`agenda/paginas.py`); mientras esté vacío, la página dice que el formulario abre pronto, queda `noindex` y fuera
  del sitemap. Enlazan a `/publica/` el pie de todas las páginas generadas, `/acerca/` y el pie de la app (celular y escritorio).
- **Revisar un envío:** abrir el enlace oficial y comparar fecha, hora, lugar y precio. Se aplican las reglas de siempre: solo
  Santo Domingo, sin hora no se inventa, «gratis» solo si el enlace lo dice. Si cuadra, `Estado` = Aprobado.
- **Pasar los aprobados a la agenda (a mano por ahora):** descargar la hoja como CSV y correr
  `python -m agenda.envios respuestas.csv`. Imprime un bloque de serie por fila aprobada (`freq: dates`, `active: false`,
  `confidence: sin_verificar`, fuente «Formulario «Publica tu evento»» con el enlace oficial; sin el correo). Revisar cada bloque:
  agregar las otras fechas que se confirmaron, subir `confidence` a `oficial` si el enlace es del organizador, poner
  `"active": true`, pegarlo en `series` de `agenda/series_recurrentes.json`, correr `pytest` y hacer commit. Luego marcar la fila
  como Publicado. Si un lugar envía seguido, considerar una serie semanal o una fuente propia.
- **Más adelante:** acceso directo para los lugares que envían seguido (sin cuentas por ahora).

## Fuentes

| id | Fuente | Estado |
|---|---|---|
| `teatro_nacional` | Teatro Nacional Eduardo Brito | Activa. Su página no publica la hora |
| `casa_de_teatro` | Casa de Teatro (API JSON) | Activa, pero su API suele venir vacía |
| `sic` | Ministerio de Cultura, SIC-RD (API pública) | Activa. Todo gratis; a veces pasa semanas sin eventos futuros |
| `centro_leon` | Centro León | Activa, pero casi todo es en Santiago: aporta solo lo de la extensión en Calle Las Damas |
| `zona_colonial` | zonacolonial.do | **En pausa**: responde 403 a los servidores de GitHub (y al proxy de la nube de Claude). Desde un navegador funciona. Lector arreglado el 3 dic 2026 (la insignia de fecha pasó a "3 Dic"; ahora lee `data-date` de cada tarjeta). Lee solo las 20 tarjetas de la página: «Ver más» (72 anunciadas) es un POST interno a `admin-ajax.php` con nonce, no una API pública |
| `cce` | Centro Cultural de España | Activa. Solo la página 1 del buscador (robots.txt), 30 s entre peticiones |
| `jazz_en_dominicana` | Jazz en Dominicana (feed Atom) | Activa. Solo Santo Domingo |
| `teatro_las_mascaras` | Teatro Las Máscaras (portada del sitio) | Nueva, sin HTML real verificado: lee el texto de la portada (fechas, precio de la boleta, enlace a tix.do). Sin hora única: viernes y sábado 8:30 p. m., domingo 6:30 p. m. (va en la descripción) |
| `fundacion_sinfonia` | Fundación Sinfonía (sinfonia.org.do) | Nueva. Conciertos de la Orquesta Sinfónica Nacional con hora y precio; completa la hora de los del Teatro Nacional al unir repetidos |
| `ticketmax` | Ticketmax (ticketera, ticketmax.org) | Nueva. Lee la portada (solo Santo Domingo) y el JSON-LD de cada evento: hora y precio exactos. Detrás de los sitios de las salas en `SOURCE_PRIORITY` |
| `tix` | TIX (ticketera tix.do, su API pública) | Nueva. Hora real de cada función; sin precio (solo "gratis") ni ciudad: publica solo salas reconocidas de Santo Domingo y la corrida lista las demás. Pendiente: escribirle a info@tix.do (Edwin) |
| `museosrd` | Red Nacional de Museos (museosrd.gob.do) | Nueva, verificada con una corrida real el 24 nov 2026 (3 eventos próximos bien leídos): lee el texto de cada `/evento/<slug>/` (Fecha, Hora, Lugar, Dirección, Entrada) desde el sitemap. Sin `Entrada`, precio por confirmar. Solo Santo Domingo. El título sale de `<title>` (el `<h1>` es el encabezado del sitio). Las muestras de `samples/museosrd_*.txt` son texto, no HTML |
| `funglode` | Funglode (funglode.org/agenda) | Nueva (3 dic 2026), verificada desde un navegador: la API de WordPress da la lista y cada página trae tipo, fecha, hora y lugar. Sin precio ni ciudad. Solo eventos culturales (decisión del 3 dic). Va detrás de `recurring` en `SOURCE_PRIORITY` para no perder el rango del Festival de Cine Global (su página da solo la apertura). Desde la nube de Claude no responde; falta ver si GitHub llega |
| — | Artsy, muestras de Santo Domingo (artsy.net/shows/santo-domingo-dominican-republic) | Sin adaptador: solo lista 2 galerías (Lyle O. Reitzel y ASR Galería), unas 3 muestras al mes. Se cargan a mano como series con `range` (ASR Galería: Interconexión y ARQUIONIRIAS). Volver a mirar cuando abra una muestra |
| `recurring` | Series curadas a mano (`agenda/series_recurrentes.json`) | Activa: Domingos de Bonyé, 809 Mercado, EUROCINE 2026, Gerard Ellis en Lyle O. Reitzel (inauguración y muestra), 10 eventos de la guía de letstalkart.rd (7 al 15 oct), 2 muestras de ASR Galería y el Circuito de Galerías (15 oct, @agadominicana). Para agregar o reconfirmar una serie se edita ese archivo (instrucciones dentro). Admite semanal, n-ésimo día del mes, fechas sueltas y rangos (`range`, con "Hasta") |

El orden de confianza para unir repetidos está en `SOURCE_PRIORITY` (`agenda/dedupe.py`).

## Reglas del producto

- **Solo Santo Domingo.** Lo de otras ciudades se descarta. Si no se sabe dónde es, se publica marcado para revisión
  o no se publica, según la fuente.
- **Nunca inventar una hora.** Si la fuente no la da, `start_time` queda vacío y el sitio dice "Hora por confirmar".
- **Precio honesto.** Gratis solo si la fuente lo dice. Precio vacío o dudoso = "por confirmar", nunca gratis.
  Excepciones confirmadas por Edwin el 7 de octubre de 2026 (la fuente no trae precio): los cursos de Formación del CCE,
  las exposiciones en galerías (series curadas) y Fiesta Sunset Jazz ("No cover!" en la barra lateral del blog) son gratis.
- **Fechas en hora de Santo Domingo** (UTC-4, sin cambio de horario). Las fuentes en UTC se convierten.
- **Rangos sin sesiones** (una obra del 9 al 18) salen una sola vez con "Hasta": no se inventan días de función.
- **Siempre el enlace a la fuente original.** No se copian textos largos (descripción hasta ~280 caracteres) ni imágenes.
- **Cortesía con los sitios.** Respetar robots.txt y las pausas. Si un sitio bloquea (como zonacolonial.do), no se
  esquiva con otro navegador falso ni con proxies: se pide permiso o se busca otra vía.
- **Muestras sin datos personales.** Los archivos de `samples/` van sin correos, teléfonos ni URLs firmadas.

### Categorías

- El scraper asigna **una** categoría por evento: Música, Teatro, Danza, Arte, Cine o Cultura (por defecto), con las
  reglas de `normalize_category` en `agenda/models.py`.
- El sitio muestra los chips **Música, Teatro y danza, Arte, Gastronomía y Cultura**. Teatro y Danza se juntan; Cine y
  Literatura van dentro de Cultura.
- **Hasta 2 categorías por evento (dic 2026).** La segunda (`category2`) la da la fuente (las series curadas con dos en `category`)
  o se deduce **solo del título** con las mismas reglas, y solo si cae en otro chip («Vino & Tinta» en una galería: Arte + Gastronomía;
  el teatro musical sigue siendo solo Teatro). `events.json` trae `cat` (la principal, da el color) y `cats` (las dos). En el sitio el
  evento sale con cualquiera de sus dos chips y la etiqueta muestra ambas.
- Gastronomía solo tiene, por ahora, eventos de las series curadas (809 Mercado).

## Lugares y mapa

Base de lugares en `agenda/venues.json` (curada a mano, validada al cargar por `agenda/venues.py`): una entrada por lugar,
con sus `aliases` (las formas en que lo escriben las fuentes, salas incluidas), `address`, `zone`, `lat`/`lng`, `precision`,
`coord_source` y `verified`. El texto `venue` de cada evento se busca entre los alias sin acentos ni mayúsculas, por palabras
completas, y gana el alias más largo. La corrida lista en el log los lugares que no encuentra, para agregarlos.

- **Coordenadas solo con fuente citable** (Wikipedia/Wikidata, OpenStreetMap o una medición propia), siempre con `coord_source`.
  **No se copian de Google Maps ni de Google Places**: sus términos prohíben guardarlas y usarlas con otros mapas. Sin fuente,
  `lat` y `lng` quedan `null`: el lugar existe pero todavía no sale en el mapa. No se adivinan.
- `precision`: `edificio` (unos 75 m), `calle` (unos 300 m) o `sector` (hasta 1 km). El sitio debe decir "zona aproximada" cuando es `sector`.
  Los lugares dentro de la Plaza de la Cultura usan la coordenada del Teatro Nacional como `sector`, no como el edificio.
- `verified` es `false` hasta que alguien vea el marcador en el mapa y confirme que cae en el lugar.
- Estado (9 oct 2026): 63 lugares; 7 con coordenadas (Wikipedia: Teatro Nacional, Ruinas de San Francisco, UNPHU, y el resto
  de la Plaza de la Cultura aproximado); 56 por ubicar.
- **Ubicar los que faltan:** `python -m agenda.geocode` (desde la PC, con `AGENDA_CONTACT`). Consulta Nominatim (OpenStreetMap) con
  el `Fetcher` del proyecto (robots.txt, identificación, 1 petición por segundo). Escribe `data/venues_geocodificacion.md` con cada
  candidato y un enlace para buscarlo a mano; con `--aplicar` guarda solo los resultados que caen en Santo Domingo y cuyo nombre se
  parece al del lugar (nunca sobrescribe), y siempre con `verified: false`. `--revisar` compara las coordenadas existentes.
  Si robots.txt no permite la consulta, se detiene: se busca a mano con los enlaces del informe. El mapa debe mostrar
  «© colaboradores de OpenStreetMap».
- **Mapa en el sitio (decisión del 24 nov 2026):** no hay mapa propio. El detalle de cada evento trae «Ver en Google Maps», un enlace de
  búsqueda (`https://www.google.com/maps/search/?api=1&query=...`, esquema público y sin clave) armado con el nombre del lugar, su dirección
  (`address` del evento, si está en `venues.json`) o su zona, y «Santo Domingo, República Dominicana». Solo se manda texto a Google: no se
  guardan coordenadas ni datos de Google, así que no choca con la regla de arriba. Las coordenadas de `venues.json` quedan como dato
  opcional (por ejemplo para un mapa propio más adelante); `python -m agenda.geocode` ya no es necesario para que el sitio muestre mapas.

## Cómo trabajar

- **GitHub es la única fuente de verdad del código.** Empieza actualizando desde `main` y termina con commit y push,
  o con un pull request si el cambio necesita revisión.
- **Código nuevo, contra el código del repo.** Un adaptador usa `agenda.models.Event`, hereda de `Source` y pide las
  páginas con `self.fetcher` (respeta robots.txt, espera entre peticiones y se identifica con `AGENDA_CONTACT`).
  Nada de modelos provisionales ni `urllib` directo.
- **Pruebas:** `pytest` (todas offline). Todo cambio lleva sus pruebas; una fuente nueva lleva una muestra real en
  `samples/`.
- **Ver el sitio en local:** `python -m http.server 8765 --directory docs` y abrir http://localhost:8765.
- **Mensajes de commit** en español, explicando el porqué.

### Agregar una fuente

1. Verifica la fuente a mano: robots.txt, formato, si trae hora y precio, y si es en Santo Domingo.
2. Crea `agenda/sources/<id>.py` con una clase `Source` (`id`, `name`, `delay`, `run()`), con un docstring que diga
   qué se verificó y cuándo.
3. Regístrala en `agenda/sources/__init__.py` y agrégala a `SOURCE_PRIORITY` en `agenda/dedupe.py`.
4. Guarda una respuesta real, sin datos personales, en `samples/` y escribe `tests/test_<id>.py`.
5. Agrega la fila en la tabla de fuentes del `README.md` y en la de este archivo.

## Pendientes

- zonacolonial.do: escribirles para pedir acceso desde GitHub, o leerla desde una PC y subir el resultado.
- CCE: su buscador lista «Inscríbete» (`/w/inscríbete`), una página genérica, como si fuera un curso. Hoy se descarta por título
  (`agenda/titulos_descartados.json`); si se quiere el curso real, revisar esa página desde la PC y ajustar el adaptador `cce`.
- Fuentes sin integrar: Quinta Dominica (solo boletín por correo; hace falta un correo del proyecto), PDF "Mi Cultura"
  del Ministerio, Cinemateca (programas fijos, carga manual), Centro Cultural Banreservas (página vacía),
  galerías, ticketeras y medios.
- Fuentes de Gastronomía que publiquen con regularidad.
- Reconfirmar las series curadas antes de que venzan (60 días sin confirmar las marca para revisión) y activar las de temporada cuando anuncien fechas.
- La hora de los eventos del Teatro Nacional: su página no la publica, pero su API sí trae fecha y hora (ver la nota de abajo). Falta que el adaptador `teatro_nacional` la use.
- Opcional: ubicar los lugares sin coordenadas con `python -m agenda.geocode` (ya no hace falta para el mapa; ver "Lugares y mapa"). Mejor aprovechado: completar `address` en `venues.json` (17 de 64 la tienen desde el 3 dic 2026; cada una nueva cita su fuente en `address_source`), porque con dirección el enlace de Google Maps cae en el sitio exacto. Faltan, entre otros, Teatro Las Máscaras (su sitio no la publica), Centro Cultural Banreservas, Cinemateca y los bares y lounges de TIX.
- Confirmar el nombre y la dirección de los lugares que TIX publica solo con dirección (Calle Max Henríquez Ureña 33 local 3,
  Av. Lope de Vega 29, C. 19 de Marzo 113) y si «Hard Rock Cafe Blue Mall» y «Hard Rock Cafe Santo Domingo» son el mismo local.
- Funglode: adaptador `funglode` desde el 3 dic 2026 (ver la tabla de fuentes). Mirar la primera corrida de GitHub: si da error de red o 403, queda como zonacolonial.do (leer desde una PC o pedir acceso). Si publican conferencias que Edwin sí quiera, se agregan sus tipos a `CULTURAL` en `agenda/sources/funglode.py`.

- SEO Fase 2 (hecha, ver "Cómo funciona" punto 4): después de publicarla, pedir indexación en Search Console de `/hoy/`, `/gratis/` y un par
  de eventos, y revisar en unas semanas el informe de «Eventos» (datos estructurados) por si Google marca campos que faltan.

## Fuentes revisadas que no se integran todavía

Revisadas desde la PC el 6 de octubre de 2026. Antes de volver a probarlas, lee la nota.

| Fuente | Qué se encontró | Qué hacer |
|---|---|---|
| Teatro Guloya (teatroguloya.com) | App de Base44 con API pública sin autenticación en su mismo dominio: `/api/apps/6aab0bddff1e87a2bfb25e50/entities/Show?q={"status":"cartelera"}` (obras) y `/entities/Function?q={"status":"activa"}` (funciones: `starts_at` en UTC, `ticket_types` con precio, `capacity`). No tiene robots.txt. Los datos son de prueba: una obra con descripción de relleno, precio RD$1 y una función ya pasada (20 sep); las noticias citan montajes que no están en la cartelera | Volver a mirar cuando carguen la temporada real. El adaptador sería corto: unir `Function` con su `Show` por `show_id` |
| Feed de DGCINE (dgcine.gob.do/feed/) | Feed RSS con unas 10 notas; casi todas son institucionales (convenios, convocatorias, festivales fuera). Ese día solo 2 eran eventos: EUROCINE 2026 (26 oct al 1 nov, Caribbean Cinemas Galería 360, 15 películas, sin precio) y una exposición de la Cinemateca | Muy poco volumen para un adaptador. Cargar EUROCINE a mano en las series curadas, o leerlo junto con las agendas de prensa cuando haya extracción con IA |
| Biblioteca Nacional (bnphu.gob.do, eventos.bnphu.gob.do) | `eventos.bnphu.gob.do` prohíbe todo en robots.txt (`Disallow: /`). `bnphu.gob.do` responde con la verificación anti-bots de Cloudflare ("Just a moment…"), también en su API de WordPress | No se lee de forma automática ni se esquiva el bloqueo. Pedirles la programación o cargarla a mano |
| Teatro Nacional: API con hora (nota para mejorar `teatro_nacional`) | `/wp-json/trafico/tneb/v1/events?start=&end=` (fechas en segundos Unix) devuelve `{success, data:{events,start,end}}`. **Las fechas son la hora local escrita como si fuera UTC**: no se convierte (un evento de las 8:30 p. m. llega como 20:30 UTC; convertirlo da 16:30, que es un error). 00:00 significa que no publican hora. Se verificó contra uepatickets (7/10/2026, 8:30 p. m.). El precio y el enlace de boletos solo están en la página de cada evento (`.tneb-price-list-section-price`, `.tneb-price-list-subsection-price`, enlace «Compre sus boletas aquí»); sin lista de precios queda «por confirmar», nunca gratis. Dos funciones el mismo día (matiné y noche) son eventos distintos | Cambiar el adaptador para leer la API y agregar la hora; mantener la regla de no inventar la hora cuando llega 00:00 |
| Turizoneando (mitur.gob.do/turizoneando) | Revisado el 7 oct: temporada terminada, solo flyers en imagen y actividades gratuitas, sin feed ni texto con fecha y hora | No se integra. Volver a mirar cada junio, cuando abre la temporada |

### Guía de letstalkart.rd (Instagram), revisada el 7 de octubre de 2026

Carrusel mensual "Agenda cultural" con eventos, talleres y convocatorias, desde una captura de pantalla (no se
lee de forma automática). Los 5 eventos que ya teníamos por otras fuentes (Wagner/Molina, Sandy Gabriel, 3 x Todas las
canciones, Rojo, Retro Jazz) coinciden en fecha y lugar. Marca "Santiago" los eventos de esa ciudad y se descartaron.
Se cargaron a mano como series curadas los que faltaban. Se dejaron fuera las clases y talleres de pago, los cursos
virtuales y las convocatorias (concursos con fecha límite): no son eventos para asistir.

| Fuente | Qué se encontró | Qué hacer |
|---|---|---|
| letstalkart.rd y las cuentas de Instagram de cada organizador | Instagram no se lee de forma automática. La guía se marca "AI content" y no tiene sitio ni feed | Seguir cargando a mano desde capturas, o leer las mismas fechas en una fuente web (las de abajo) |
| Acento Cultural (acento.com.do) | **Descartada el 3 de diciembre de 2026.** Fue fuente activa (`acento_cultural`, agenda semanal leída con IA), pero la agenda dejó de salir: la nota más reciente es la 61, del 17 de septiembre de 2026, y desde entonces no aportó ningún evento. Se quitaron el adaptador, sus pruebas y su muestra. Las notas sueltas de Acento siguen sirviendo como fuente citada de series curadas | Volver a mirar solo si Acento retoma la agenda semanal (sus sitemaps la mostrarían). El adaptador está en el historial de git (antes del PR que lo quitó) |
| Ticketmax (ticketmax.org) | **Integrada** (fuente `ticketmax`). Revisado el 7 oct desde la PC: es la ticketera dominicana ("Boletos para eventos en República Dominicana"; sedes como Casa de Teatro y Hard Rock Cafe Santo Domingo). WordPress + WooCommerce; robots.txt solo bloquea `/wp-admin/` y pide 10 s a los bots de Meta. Cada evento (`/evento/<id>/`) trae JSON-LD `Event` con `startDate` con zona (-04:00), `offers` en DOP (`lowPrice`/`highPrice`) y `location` con `addressLocality`. 174 productos en `wp-sitemap-posts-product-1.xml` (incluye viejos) | **La mejor candidata siguiente**: adaptador corto leyendo el JSON-LD de cada evento desde el sitemap, filtrando por ciudad Santo Domingo y fecha futura |
| UEPA Tickets (uepatickets.com) | Sí existe (el Teatro Nacional enlaza a `uepatickets.com/tickets/...`), pero responde 403 con la verificación anti-bots de Cloudflare (`cf-mitigated: challenge`), también en las páginas de evento | No se lee ni se esquiva. Sus eventos de teatro suelen llegar por el Teatro Nacional |
| Fundación Sinfonía (sinfonia.org.do) | **Integrada** (fuente `fundacion_sinfonia`). Revisado el 7 oct: tiene agenda (`/agenda/<slug>/`, `evento-sitemap.xml` con 40 eventos en total, uno o dos al mes). Sin JSON-LD de evento, pero el texto trae fecha y **hora** ("4 de noviembre de 2026, 8:30 p.m."), sala y precios por zona. Sus conciertos (Orquesta Sinfónica Nacional) suelen ser en el Teatro Nacional | Poco volumen, pero útil: aporta la hora y el precio que le faltan al Teatro Nacional; al unir repetidos gana la hora. Adaptador corto por sitemap |
| Teatro Guloya | Su cuenta anuncia "Sola" (4 oct) y "Liborio" (9 al 11 oct). Revisada otra vez el 7 oct: la API sigue con los mismos datos de prueba (Liborio con descripción de relleno, precio RD$1 y una función del 20 sep; sin cambios desde el 19 sep) | No hay adaptador todavía: se mantiene la serie curada `liborio-teatro-guloya-2026-10`. Volver a mirar cuando la boletería tenga funciones de octubre |
| Bellas Artes, DEFAE, ENAD, Cinemateca, Galería 360, The Green Room, Club Arroyo Hondo | Solo publican en Instagram (o su sitio bloquea lectura automática) | Carga manual; The Green Room vende por TIX, así que la fuente `tix` ya trae su programación (incluido Omar Quezada, 7 oct) |

Circuito de Galerías (AGA, @agadominicana): cargado el 12 de octubre desde una captura (jueves 15 de oct, 7:00 p. m., Arawak Gallery, gratis, con reserva de cupo). Es el tercer jueves de cada mes de agosto a diciembre, pero según Edwin (3 dic 2026) no vuelve hasta 2027: no se carga diciembre. Volver a mirar @agadominicana cuando anuncien la temporada. Falta el enlace exacto del post y la dirección de Arawak Gallery.

Quedan por confirmar: la hora y el precio de casi todos los eventos cargados de esta guía (la columna "confirmar" del sitio
los marca), y que Velvet Room, Hard Rock Cafe y el Auditorio Patrick N. Hughson estén en Santo Domingo.

### Artsy, muestras de Santo Domingo (artsy.net/shows/santo-domingo-dominican-republic), revisada el 7 de octubre de 2026

Solo lista dos galerías: Lyle O. Reitzel y ASR Galería (esta es la "ARS" que se había supuesto). Trae título, galería y fechas,
sin año, dirección, horario ni precio; las cerradas salen sin fechas. robots.txt no prohíbe `/shows/` y publica `sitemap-shows.xml`;
no se revisaron sus términos de uso. Con unas 3 muestras al mes no justifica un adaptador: se cargan como series curadas con `range`
(Interconexión y ARQUIONIRIAS, de ASR Galería, quedaron cargadas). Volver a mirar la página cuando abra una muestra nueva.


### Noticias del Ministerio de Cultura (cultura.gob.do/noticias), revisadas el 7 de octubre de 2026

Sitio WordPress con feed RSS 2.0 (`/feed/`), `sitemap_index.xml` y un robots.txt sin ninguna prohibición. Las notas son comunicados de prensa
casi todos posteriores al hecho: las 16 más recientes (1 al 4 de oct) hablan de la Feria Internacional del Libro, que ya cerró el 4 de oct.
No traen calendario de eventos y los datos de fecha, hora, lugar y precio van dentro del texto. Solo una nota anuncia algo futuro
(la FILSD 2027, del 12 al 26 de septiembre de 2027, sin precio). Los eventos propios del Ministerio ya entran por `sic`.
No justifica un adaptador por ahora: rinde poco y repetiría `sic`. Útil como confirmación a mano y para series de temporada (FILSD, cuando
anuncien las fechas de 2027).

### Ayuntamiento del Distrito Nacional (adn.gob.do), revisado el 7 de octubre de 2026

WordPress con feed RSS 2.0 (`/feed/`), `wp-sitemap.xml` y un robots.txt que solo bloquea `/wp-admin/`. No tiene agenda ni calendario: el mapa del sitio
solo trae noticias, una página de Cultura que describe la Ciudad Colonial y secciones institucionales. Las 10 notas más recientes (19 sep al 7 oct) son
sobre obras, operativos de limpieza y actos de la alcaldesa; ninguna anuncia un evento con fecha futura. No se integra. Sirve como confirmación
a mano si una actividad municipal aparece en otra fuente.

### TIX (tix.do), revisado el 7 de octubre de 2026

Ticketera dominicana ("Buy moments not things"): vende las boletas de Las Máscaras y de Sandy Gabriel Jazz Residence. Desde la nube solo se ve el cascarón
de la página (título y metadatos): parece una app de JavaScript que carga los eventos después, y `/robots.txt` y `/sitemap.xml` devuelven ese mismo
cascarón, así que no se pudo leer ni su robots.txt ni un listado de eventos. El shell de la nube no llega al sitio (403 del proxy). Falta revisar desde la PC:
abrirlo en el navegador, mirar la pestaña Network para encontrar la API que lista eventos (con fecha, hora, lugar y precio), y leer sus términos de uso antes de
escribir un adaptador. Si la API es pública y permitida, sería una fuente muy buena: trae hora y precio, que los flyers no traen.

### padonde.do (guía de eventos y cine), revisado el 7 de octubre de 2026

Agregador de eventos de toda la República Dominicana (Santo Domingo y Santiago, con filtro por categoría). Sus términos dicen que junta información de "fuentes públicas,
páginas web de terceros, redes sociales y organizadores que publican directamente"; no nombra las fuentes, no menciona ticketeras ni IA y no dice nada sobre que
terceros reutilicen su contenido. robots.txt solo bloquea `/User` y `/login`; tiene un `sitemap.xml` con más de 100 `/evento/<slug>`. Desde la nube, `/eventos` llegó vacío
("No hay eventos disponibles", aunque el filtro cuenta 158 en Santo Domingo): parece una app de JavaScript.

Sus lugares de la portada ya los cubrimos: CCE (`cce`), Casa de Teatro (`casa_de_teatro`), Teatro Nacional y Sala Ravelo (`teatro_nacional`), The Green Room (`jazz_en_dominicana`,
parcial), Centro León (`centro_leon`), Wagner/Molina, Sandy Gabriel, 3 x Todas las canciones, Rojo y Concierto Aniversario (series curadas de la guía de letstalkart.rd).
Lo que sí aporta y no tenemos: Museo de la Catedral ("A La Merced", gratis), exposiciones de museos (Museo del Hombre Dominicano, Museo de Historia y Geografía), carreras y
eventos deportivos, fiestas de bares y lounges (Velvet Room SDQ, "The Evolution of Hood!!!"), festivales y ferias (Oktoberfest) y el Centro Comunitario.

Decisión: **no se lee padonde.do**. Es un agregador de segunda mano (sus datos vienen de otras fuentes, sin verificar), sus términos no permiten ni prohíben reutilizar
el contenido, y sería copiar el trabajo de un tercero. Se usa como mapa de dónde buscar. Las fuentes originales de lo que falta:

| Falta | Fuente original a revisar | Nota |
|---|---|---|
| Museos (Catedral, Hombre Dominicano, Historia y Geografía) | Museos RD (museosrd.gob.do) | **Integrada** (`museosrd`, revisada el 24 nov 2026): robots.txt abierto y un listado de eventos con fecha, hora, lugar y entrada. Lista además unos 30 museos (útil para `venues`) |
| Conciertos y fiestas de bares | Ticketmax, TIX | Ya en la lista para Code |
| Deportes (5K, maratones, trail) | Ticketeras de carreras | Fuera del alcance cultural por ahora; preguntar a Edwin si quiere categoría Deportes |
| Festivales y ferias (Oktoberfest) | Sitio de cada organizador | Cargar como serie curada cuando haya fecha |
| Santiago (Gran Teatro Cibao, Centro León) | — | Se descarta: solo Santo Domingo |

### EDANCO (Festival Internacional de Danza Contemporánea), revisado el 7 de octubre de 2026

Festival anual de danza en Santo Domingo (Sala Manuel Rueda, Bellas Artes, CCE y otros espacios), dirigido desde 2026 por Patricia Ortega. La edición 2026 (la 21.ª) fue del 22 de septiembre
al 4 de octubre, así que **ya terminó y no hay nada que cargar ahora**. No se encontró un sitio oficial con agenda (el dominio edanco.com.do no resuelve). Las fechas y sedes salen en notas de prensa
(Acento, El Nuevo Diario) y en el PDF de programa que Bellas Artes sube a su sitio (`wp.bellasartesrd.gob.do/wp-content/uploads/<año>/<mes>/PROGRAMA-<año>...pdf`, así fue en 2025).
Las notas traen horas por función, pero no precios. Qué hacer: serie curada de temporada para septiembre de 2027 cuando anuncien fechas (categoría Danza, hora de cada función
solo si el programa la da; precio por confirmar), y mirar el sitio de Bellas Artes en agosto.

### Alianza Francesa de Santo Domingo (afsd.net/agenda), revisada el 24 de noviembre de 2026

WordPress hecho por ATL Software (plugin Kiosque Builder). robots.txt solo bloquea `/wp-admin/` y las búsquedas internas; el `sitemap_index.xml` que anuncia da 404 y la API de WordPress no tiene un tipo de contenido de eventos. El calendario carga por un POST interno
(`/?ob=open-bridge/events`) que no es una API pública, y el texto visible de la agenda estaba desactualizado (actividades de agosto y septiembre, sin hora ni precio por evento). No se integra: carga manual desde capturas, o escribir a recepcion@afsd.net para pedir un feed.
