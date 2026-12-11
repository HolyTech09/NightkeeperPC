"""Exportar e importar la configuracion para dejar varias PCs iguales (idea de winutil y
UniGetUI). Solo lo que tiene sentido en otra PC: que limpiar, perfiles, reglas del actualizador,
privacidad, frecuencia del mantenimiento y programas que no se actualizan. No viaja lo que es de
esta maquina (programas retrasados, historial, respaldos, restos conservados por ruta).

Opcionalmente lleva la lista de programas (`programas`) para reinstalarlos con winget.

El instalador importa solo `nightkeeper.json` si esta junto a el: copiar ambos a una USB basta
para clonar la configuracion en varias PCs.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import sistema

# actualizador, historial, privacidad, programada y rendimiento se importan al usarse: el tema se
# lee de aqui antes de abrir la ventana y no debe alargar el arranque

VERSION = 1
MODOS_TEMA = ("auto", "claro", "oscuro")


# ---------------------------------------------------------------- preferencias de la app
# Opciones de esta PC que no son de ninguna seccion (p. ej. el tema): Documentos\NightkeeperPC\
# preferencias.json, como limpieza.json o conservar.json. No viajan con exportar().
def _ruta_preferencias() -> Path:
    return sistema.carpeta_datos() / "preferencias.json"


def preferencias() -> dict:
    try:
        datos = json.loads(_ruta_preferencias().read_text(encoding="utf-8"))
        return datos if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        return {}


def guardar_preferencia(clave: str, valor) -> None:
    datos = preferencias()
    datos[clave] = valor
    _ruta_preferencias().write_text(json.dumps(datos, indent=1, ensure_ascii=False), encoding="utf-8")


def modo_tema() -> str:
    """«auto» (sigue a Windows), «claro» u «oscuro». Por defecto «auto»."""
    modo = preferencias().get("tema")
    return modo if modo in MODOS_TEMA else "auto"


def guardar_modo_tema(modo: str) -> None:
    guardar_preferencia("tema", modo if modo in MODOS_TEMA else "auto")


def _marcas_efectivas() -> dict[str, bool]:
    """Lo que se ve marcado en Limpieza (lo guardado o, si nunca se cambio, lo de fabrica)."""
    from . import historial, limpieza
    m = historial.marcas()
    return {c.clave: bool(m.get(c.clave, c.marcada)) for c in limpieza.todas()}


def exportar(destino: Path, programas: list | None = None) -> dict:
    from . import actualizador, historial, privacidad, programada, rendimiento
    cfg = rendimiento.cargar_config()
    from dataclasses import asdict
    datos = {
        "app": "NightkeeperPC", "version": VERSION, "creado": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "limpieza": _marcas_efectivas(),
        "rendimiento": {"perfiles": [asdict(p) for p in cfg["perfiles"]], "auto_ram": cfg["auto_ram"],
                        "vigilar": cfg["vigilar"], "nunca_cerrar": cfg["nunca_cerrar"]},
        "actualizador": actualizador.politicas(),
        "no_actualizar": {k: v for k, v in historial.conservados().items() if k.startswith("winget|")},
        "privacidad": [e.ajuste.clave for e in privacidad.estados() if e.activo and not e.empresa],
        "mantenimiento": programada.frecuencia(),
    }
    if programas:
        datos["programas"] = [p.dict() for p in programas]
    destino.write_text(json.dumps(datos, indent=1, ensure_ascii=False), encoding="utf-8")
    return datos


def importar(origen: Path) -> list[str]:
    """Aplica lo que trae el archivo. Devuelve un renglon por cada parte (para mostrar)."""
    from . import actualizador, historial, privacidad, programada, rendimiento
    datos = json.loads(origen.read_text(encoding="utf-8"))
    if datos.get("app") != "NightkeeperPC":
        raise ValueError("El archivo no es una configuración de NightkeeperPC.")
    hecho = []
    if isinstance(datos.get("limpieza"), dict):
        historial.guardar_marcas({**historial.marcas(), **datos["limpieza"]})
        hecho.append(f"Limpieza: {sum(datos['limpieza'].values())} tipos de archivo marcados.")
    r = datos.get("rendimiento")
    if isinstance(r, dict):
        cfg = rendimiento.cargar_config()          # se queda el perfil activo y su estado locales
        por_clave = {p.get("clave"): p for p in r.get("perfiles", []) if isinstance(p, dict)}
        for p in cfg["perfiles"]:
            for k, v in por_clave.get(p.clave, {}).items():
                if hasattr(p, k) and k not in ("clave", "nombre", "descripcion"):
                    setattr(p, k, v)
        for k in ("auto_ram", "vigilar", "nunca_cerrar"):
            if k in r:
                cfg[k] = r[k]
        rendimiento.guardar_config(cfg)
        hecho.append("Perfiles de rendimiento importados.")
    if isinstance(datos.get("actualizador"), dict):
        actualizador.guardar_politicas({**actualizador.POLITICAS, **datos["actualizador"]})
        hecho.append("Excluidos y automático de Actualizar programas importados.")
    if isinstance(datos.get("no_actualizar"), dict) and datos["no_actualizar"]:
        historial.conservar([(k, v.get("texto", k) if isinstance(v, dict) else k, "Actualizar programas")
                             for k, v in datos["no_actualizar"].items()])
        hecho.append(f"Programas que no se actualizan: {len(datos['no_actualizar'])}.")
    if isinstance(datos.get("privacidad"), list) and datos["privacidad"]:
        posibles = {e.ajuste.clave for e in privacidad.estados() if e.puede and not e.empresa}
        quiere = [c for c in datos["privacidad"] if c in posibles]
        errores = privacidad.aplicar({c: True for c in quiere})
        hecho.append(f"Privacidad: {len(quiere) - len(errores)} ajustes aplicados"
                     + (f" ({len(errores)} con error)" if errores else "") + ".")
    frec = datos.get("mantenimiento")
    # «apagado» en la PC de origen no apaga el de destino (el instalador acaba de prenderlo)
    if isinstance(frec, str) and frec in programada.FRECUENCIAS:
        try:
            programada.programar(frec)
            hecho.append(f"Mantenimiento automático: {programada.NOMBRES[frec].lower()}.")
        except Exception as e:     # noqa: BLE001
            hecho.append(f"Mantenimiento automático: no se pudo programar ({e}).")
    if datos.get("programas"):
        hecho.append(f"Programas para reinstalar: {len(datos['programas'])}.")
    return hecho


def programas_del_archivo(origen: Path) -> list:
    from . import programas
    datos = json.loads(origen.read_text(encoding="utf-8"))
    return programas.desde_json(datos.get("programas") or [])
