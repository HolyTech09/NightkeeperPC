"""El formato de fecha de toda la app (lo que se ve; lo guardado en archivos no cambia).

Vive en core para que los textos de core (avisos, informes) usen el mismo formato que la ventana;
`gui.comunes` lo reexporta como `fecha`."""
from __future__ import annotations

MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
_MESES = MESES


def _a_fecha_local(valor):
    """datetime local sin zona, date, o None si `valor` no se entiende."""
    from datetime import date, datetime
    if isinstance(valor, datetime):
        return valor.astimezone().replace(tzinfo=None) if valor.tzinfo else valor
    if isinstance(valor, date):
        return valor
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        try:
            return datetime.fromtimestamp(valor)
        except (OSError, OverflowError, ValueError):
            return None
    if isinstance(valor, str):
        texto = valor.strip()
        try:
            if len(texto) == 10:                      # «2026-12-08»: solo el dia
                return date.fromisoformat(texto)
            return _a_fecha_local(datetime.fromisoformat(texto.replace("Z", "+00:00")))
        except ValueError:
            return None
    return None


def fecha(valor, hora: bool = True, ahora=None) -> str:
    """El formato de fecha de toda la app (úsalo en vez de armar fechas a mano).

        hoy        -> «hoy, 14:30»     (hora=False: «hoy»)
        ayer       -> «ayer, 9:05»     (hora=False: «ayer»)
        este año   -> «10 dic»         (sin hora, también en el futuro: «pausa hasta el 3 ene»)
        otro año   -> «23 sep 2025»

    `valor`: datetime (con o sin zona; con zona se pasa a la hora local), date, timestamp
    (time.time() / st_mtime) o texto ISO («2026-12-08», «2026-12-08 21:48», «2026-12-08T21:48:10»,
    con «Z» o zona). Un date o un texto de solo día no lleva hora. Vacío/None -> «—»; un texto que
    no se entiende se devuelve tal cual. `ahora` (datetime) es para pruebas; por defecto, ahora.
    Para el «, hora» suelto de hoy/ayer en una frase: «Última limpieza: hoy, 14:30»."""
    from datetime import datetime
    if valor is None or valor == "":
        return "—"
    d = _a_fecha_local(valor)
    if d is None:
        return str(valor)
    ahora = ahora or datetime.now()
    dia = d.date() if isinstance(d, datetime) else d
    dias = (ahora.date() - dia).days
    if dias in (0, 1):
        texto = "hoy" if dias == 0 else "ayer"
        if hora and isinstance(d, datetime):
            texto += f", {d.hour}:{d.minute:02d}"
        return texto
    texto = f"{dia.day} {_MESES[dia.month - 1]}"
    return texto if dia.year == ahora.year else f"{texto} {dia.year}"


def fecha_y_hora(valor, ahora=None) -> str:
    """Como `fecha()`, pero siempre con hora si la hay: «hoy, 14:30», «8 dic, 21:48»,
    «23 sep 2025, 8:00». Para tooltips y detalles donde la hora importa (puntos de restauración,
    informes, último arranque); en el texto de siempre usa `fecha()`."""
    from datetime import datetime
    texto = fecha(valor, ahora=ahora)
    d = _a_fecha_local(valor) if valor not in (None, "") else None
    if isinstance(d, datetime) and ":" not in texto:
        texto += f", {d.hour}:{d.minute:02d}"
    return texto


def en_frase(texto: str, de: bool = False) -> str:
    """Pone el artículo a una fecha ya formateada para meterla en una frase:
    «8 dic» -> «el 8 dic» (de=True: «del 8 dic»); «hoy, 14:30» se queda igual (de=True: «de hoy, 14:30»).
    «Revisado {en_frase(f)}», «Lista {en_frase(f, de=True)}»."""
    if not texto or texto == "—":
        return texto
    if texto.startswith(("hoy", "ayer")):
        return f"de {texto}" if de else texto
    return f"del {texto}" if de else f"el {texto}"
