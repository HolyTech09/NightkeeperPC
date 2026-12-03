"""Informe de cada mantenimiento automatico (idea de Tron): que se limpio, que se salto y por
que, que se actualizo, que fallo y como estaban los discos. Asi, al volver a la PC, se sabe que
paso mientras nadie miraba.

Cada corrida es una linea de `corridas_programadas.jsonl` (el mismo archivo que ya registraba
las condiciones de arranque para evaluar el horario; los campos viejos se conservan).
"""
from __future__ import annotations

import json

from . import sistema

ARCHIVO = "corridas_programadas.jsonl"
MAXIMO = 500                       # se guardan como mucho las ultimas 500 corridas


def _ruta():
    return sistema.carpeta_datos() / ARCHIVO


def registrar(corrida: dict) -> None:
    try:
        ruta = _ruta()
        lineas = []
        if ruta.exists() and ruta.stat().st_size > 400_000:          # recortar de vez en cuando
            lineas = ruta.read_text(encoding="utf-8").splitlines()[-(MAXIMO - 1):]
            ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")
        with open(ruta, "a", encoding="utf-8") as f:
            f.write(json.dumps(corrida, ensure_ascii=False) + "\n")
    except OSError:
        pass


def corridas(limite: int = MAXIMO) -> list[dict]:
    """De la mas nueva a la mas vieja."""
    salida = []
    try:
        with open(_ruta(), encoding="utf-8") as f:
            for linea in f:
                try:
                    d = json.loads(linea)
                except ValueError:
                    continue
                if isinstance(d, dict) and d.get("inicio"):
                    salida.append(d)
    except OSError:
        pass
    return salida[::-1][:limite]


def ultima() -> dict | None:
    c = corridas(1)
    return c[0] if c else None


def problemas(c: dict) -> list[str]:
    """Lo que el usuario deberia mirar de una corrida."""
    p = []
    for nombre, error in c.get("fallidas") or []:
        p.append(f"No se pudo limpiar «{nombre}»: {error}")
    act = c.get("actualizacion") or {}
    for paquete, error in (act.get("fallidos") or {}).items():
        p.append(f"No se pudo actualizar {paquete}: {error}")
    for d in c.get("discos") or []:
        p.append(f"Disco con aviso: {d}")
    for e in c.get("errores") or []:
        p.append(e)
    return p


def _fecha(c: dict) -> str:
    return c.get("inicio", "").replace("T", " ")[:16]


def resumen(c: dict) -> str:
    """Una linea: «Hecho: 1.2 GB liberados · 3 programas actualizados · ⚠ 1 problema»."""
    if c.get("pospuesta"):
        return f"Pospuesto: {c['pospuesta']}"
    partes = [f"{sistema.tamano_legible(c.get('liberado', 0))} liberados"]
    act = c.get("actualizacion") or {}
    if act.get("actualizados"):
        n = len(act["actualizados"])
        partes.append(f"{n} programa{'s' if n != 1 else ''} actualizado{'s' if n != 1 else ''}")
    n = len(problemas(c))
    if n:
        partes.append(f"⚠ {n} problema{'s' if n != 1 else ''}")
    return "Hecho: " + " · ".join(partes)


def texto(c: dict) -> str:
    """Informe completo para leer."""
    lineas = [f"Mantenimiento automático del {_fecha(c)}"]
    if c.get("version"):
        lineas[0] += f" (NightkeeperPC {c['version']})"
    condiciones = []
    if c.get("minutos_desde_arranque") is not None:
        condiciones.append(f"la PC llevaba {c['minutos_desde_arranque']:.0f} min encendida")
    if c.get("con_corriente") is False:
        condiciones.append(f"con batería ({c.get('bateria_pct')} %)")
    if condiciones:
        lineas.append("Al empezar " + ", ".join(condiciones) + ".")
    if c.get("pospuesta"):
        lineas += ["", f"No se hizo nada: {c['pospuesta']}. Windows lo vuelve a intentar en la "
                   "siguiente oportunidad."]
        return "\n".join(lineas)
    if c.get("duracion_s") is not None:
        lineas.append(f"Tardó {c['duracion_s']:.0f} s.")

    lineas += ["", f"LIMPIEZA — {sistema.tamano_legible(c.get('liberado', 0))} liberados"]
    for nombre, b in c.get("limpiadas") or []:
        lineas.append(f"  ✓ {nombre}: {sistema.tamano_legible(b)}")
    for nombre, motivo in c.get("saltadas") or []:
        lineas.append(f"  · {nombre}: no se tocó ({motivo})")
    for nombre, error in c.get("fallidas") or []:
        lineas.append(f"  ✗ {nombre}: {error}")
    if not (c.get("limpiadas") or c.get("saltadas") or c.get("fallidas")):
        lineas.append("  No había nada que limpiar." if "limpiadas" in c else
                      "  (corrida de una versión anterior: sin detalle)")

    act = c.get("actualizacion")
    if act is not None:
        lineas += ["", "ACTUALIZAR PROGRAMAS"]
        if not act:
            lineas.append("  Apagado (Actualizar → Reglas → «Actualizar solos»).")
        elif act.get("pospuesta"):
            lineas.append(f"  Pospuesto: {act['pospuesta']}.")
        else:
            for p in act.get("actualizados") or []:
                lineas.append(f"  ✓ {p}")
            for p, error in (act.get("fallidos") or {}).items():
                lineas.append(f"  ✗ {p}: {error}")
            if not act.get("actualizados") and not act.get("fallidos"):
                lineas.append("  No había actualizaciones que se pudieran hacer solas.")

    if "discos" in c:
        lineas += ["", "DISCOS"]
        lineas += [f"  ⚠ {d}" for d in c["discos"]] or ["  ✓ Sin avisos."]
    if c.get("errores"):
        lineas += ["", "ERRORES"] + [f"  ✗ {e}" for e in c["errores"]]
    return "\n".join(lineas)
