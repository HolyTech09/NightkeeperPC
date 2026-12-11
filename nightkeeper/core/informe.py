"""Informe de cada mantenimiento automatico (idea de Tron): que se limpio, que se salto y por
que, que se actualizo, que fallo y como estaban los discos. Asi, al volver a la PC, se sabe que
paso mientras nadie miraba.

Cada corrida es una linea de `corridas_programadas.jsonl` (el mismo archivo que ya registraba
las condiciones de arranque para evaluar el horario; los campos viejos se conservan).
La corrida se escribe por etapas ("en_curso": True, "etapa": ...): varias lineas con el mismo
"inicio" son la misma corrida y vale la ultima. Si quedo "en_curso", se corto a la mitad.
"""
from __future__ import annotations

import json

from . import sistema
from .fechas import en_frase, fecha_y_hora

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
    """De la mas nueva a la mas vieja. De cada corrida, su ultima linea."""
    salida: dict[str, dict] = {}
    try:
        with open(_ruta(), encoding="utf-8") as f:
            for linea in f:
                try:
                    d = json.loads(linea)
                except ValueError:
                    continue
                if isinstance(d, dict) and d.get("inicio"):
                    salida.pop(d["inicio"], None)          # la ultima etapa va a su lugar
                    salida[d["inicio"]] = d
    except OSError:
        pass
    return list(salida.values())[::-1][:limite]


def marcar_interrumpidas() -> None:
    """Las corridas que quedaron «en curso» se cortaron (se apago la PC, Windows detuvo la
    tarea...). Lo llama la corrida siguiente, al empezar."""
    for c in corridas():
        if c.get("en_curso"):
            registrar({**c, "en_curso": False, "interrumpida": True})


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
        p.append(f"Aviso de salud de un disco: {d}")
    for e in c.get("errores") or []:
        p.append(e)
    if c.get("interrumpida"):
        p.append(f"Se cortó durante: {c.get('etapa', '')}")
    return p


def _fecha(c: dict) -> str:
    """«8 dic, 21:48» / «hoy, 21:48» (lo guardado sigue en ISO)."""
    return fecha_y_hora(c.get("inicio", ""))


def _duracion(s: float) -> str:
    """«45 s», «3 min» o «1 h 5 min»."""
    s = round(s or 0)
    if s < 60:
        return f"{s} s"
    m = round(s / 60)
    return f"{m} min" if m < 60 else f"{m // 60} h" + (f" {m % 60} min" if m % 60 else "")


def resumen(c: dict) -> str:
    """Una linea: «Hecho: 1.2 GB liberados · 3 programas actualizados · ⚠ 1 problema»."""
    if c.get("pospuesta"):
        return f"Pospuesto: {c['pospuesta']}"
    if c.get("en_curso"):
        return f"En curso: {c.get('etapa', '')}"
    if c.get("interrumpida"):
        return f"Se cortó durante: {c.get('etapa', '')}"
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
    lineas = [f"Mantenimiento automático {en_frase(_fecha(c), de=True)}"]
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
        espera = f" Se esperó {c['esperado_min']} min." if c.get("esperado_min") else ""
        lineas += ["", f"Pospuesto: {c['pospuesta']}.{espera} Se reintenta en la siguiente "
                   "fecha programada."]
        return "\n".join(lineas)
    if c.get("en_curso"):
        lineas += ["", f"En curso (paso: {c.get('etapa', '')}). Hecho hasta ahora:"]
    elif c.get("interrumpida"):
        lineas += ["", f"Se cortó durante «{c.get('etapa', '')}» (PC apagada o tarea detenida "
                   "por Windows). Hecho hasta ese momento:"]
    if c.get("duracion_s") is not None:
        lineas.append(f"Tardó {_duracion(c['duracion_s'])}.")

    lineas += ["", f"LIMPIEZA: {sistema.tamano_legible(c.get('liberado', 0))} liberados"]
    for nombre, b in c.get("limpiadas") or []:
        lineas.append(f"  ✓ {nombre}: {sistema.tamano_legible(b)}")
    for nombre, motivo in c.get("saltadas") or []:
        lineas.append(f"  · {nombre}: no se tocó ({motivo})")
    for nombre, error in c.get("fallidas") or []:
        lineas.append(f"  ✗ {nombre}: {error}")
    if not (c.get("limpiadas") or c.get("saltadas") or c.get("fallidas")):
        lineas.append("  Nada que limpiar." if "limpiadas" in c else
                      "  (sin terminar)" if "etapa" in c else
                      "  (sin detalle: lo registró una versión anterior)")

    act = c.get("actualizacion")
    if act is not None:
        lineas += ["", "ACTUALIZAR PROGRAMAS"]
        if not act:
            lineas.append("  Desactivado (Actualizar programas > Excluidos y automático).")
        elif act.get("pospuesta"):
            lineas.append(f"  Pospuesto: {act['pospuesta']}.")
        else:
            for p in act.get("actualizados") or []:
                lineas.append(f"  ✓ {p}")
            for p, error in (act.get("fallidos") or {}).items():
                lineas.append(f"  ✗ {p}: {error}")
            for p, motivo in act.get("saltados") or []:
                lineas.append(f"  · {p}: no se tocó ({motivo})")
            if not act.get("actualizados") and not act.get("fallidos") and not act.get("saltados"):
                lineas.append("  Nada que actualizar en automático (solo se instalan cambios "
                              "pequeños de versión).")

    if "discos" in c:
        lineas += ["", "SALUD DE LOS DISCOS"]
        lineas += [f"  ⚠ {d}" for d in c["discos"]] or ["  ✓ Sin avisos."]
    if c.get("errores"):
        lineas += ["", "ERRORES"] + [f"  ✗ {e}" for e in c["errores"]]
    return "\n".join(lineas)
