"""NightkeeperPC: limpieza, desinstalador, drivers y programas de inicio. Uso: python app.py

Si no se abrio como administrador, pide permiso a Windows y se vuelve a abrir.
Con --sin-admin se queda como esta (algunas funciones se desactivan).
"""
from __future__ import annotations

import ctypes
import os
import sys
import traceback


def _caja_mensaje(titulo: str, texto: str) -> None:
    try:
        ctypes.windll.user32.MessageBoxW(None, texto, titulo, 0x10)
    except Exception:     # noqa: BLE001
        pass


def ruta_log() -> str:
    """Ruta de registro.log (la misma que nightkeeper.core.autoregistro.ruta_log())."""
    try:
        from nightkeeper.core import autoregistro
        return str(autoregistro.ruta_log())
    except Exception:     # noqa: BLE001
        return ""


def _anotar(texto: str, tipo=None, valor=None, tb=None) -> None:
    try:
        from nightkeeper.core import autoregistro
        autoregistro.anotar_error(texto, tipo, valor, tb)
    except Exception:     # noqa: BLE001
        pass


def _avisar_fallo(texto: str) -> None:
    _anotar(texto.splitlines()[0] if texto else "Fallo al abrir")
    if sys.stderr is not None:
        try:
            print(texto, file=sys.stderr)
            sys.stderr.flush()
        except Exception:     # noqa: BLE001
            pass
    _caja_mensaje("NightkeeperPC no pudo abrirse", texto)


def _pedir_admin() -> bool:
    """Vuelve a lanzar el programa como administrador. True si Windows lo lanzo."""
    if "--sin-admin" in sys.argv or "--limpieza-programada" in sys.argv:
        return False
    try:
        if ctypes.windll.shell32.IsUserAnAdmin():
            return False
        exe = sys.executable
        if getattr(sys, "frozen", False):
            parametros, carpeta = "--sin-admin", os.path.dirname(exe)
        else:
            if exe.lower().endswith("python.exe"):
                sin_consola = exe[:-len("python.exe")] + "pythonw.exe"
                if os.path.exists(sin_consola):
                    exe = sin_consola
            script = os.path.abspath(__file__)
            parametros, carpeta = f'"{script}" --sin-admin', os.path.dirname(script)
        # --sin-admin: si el usuario dice que no, la copia elevada no vuelve a pedir
        r = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, parametros, carpeta, 1)
        return r > 32
    except Exception:     # noqa: BLE001
        return False


def _abrir() -> int:
    from PySide6.QtWidgets import QApplication

    from nightkeeper.gui import modo

    app = QApplication(sys.argv)
    app.setApplicationName("NightkeeperPC")
    try:     # claro u oscuro (lo guardado, o el de Windows) antes de crear la ventana
        modo.iniciar(app)
    except Exception:     # noqa: BLE001 - sin preferencias legibles: claro
        _anotar("No se pudo leer el tema")
        modo.iniciar(app, "claro")
    from nightkeeper.gui.ventana import VentanaPrincipal

    def sin_capturar(tipo, valor, tb):
        texto = "".join(traceback.format_exception(tipo, valor, tb))
        if sys.stderr is not None:
            print(texto, file=sys.stderr)
        _anotar("Error sin capturar", tipo, valor, tb)
        from nightkeeper.gui.comunes import informar
        ruta = ruta_log()
        informar(None, "NightkeeperPC", f"Algo falló de forma inesperada:\n\n{valor}"
                 + (f"\n\nEl detalle quedó guardado en:\n{ruta}" if ruta else ""),
                 error=True, detalle=texto)

    def hilo_sin_capturar(a):
        _anotar(f"Error sin capturar en el hilo {getattr(a.thread, 'name', '')}",
                a.exc_type, a.exc_value, a.exc_traceback)

    import threading
    sys.excepthook = sin_capturar
    threading.excepthook = hilo_sin_capturar
    ventana = VentanaPrincipal()
    if os.environ.get("NK_SALIR_AL_PINTAR"):
        _medir_y_salir_al_pintar(ventana, os.environ["NK_SALIR_AL_PINTAR"])
    ventana.show()
    if "--reinstalar-programas" in sys.argv:    # el instalador, al terminar, si el usuario lo dejo marcado
        i = sys.argv.index("--reinstalar-programas")
        if i + 1 < len(sys.argv):
            from pathlib import Path
            from PySide6.QtCore import QTimer
            ventana.ir_a_nombre("Herramientas")
            herramientas = ventana.herramientas     # (antes paginas[-1]: desde 1.9.0 es «Mi equipo»)
            QTimer.singleShot(600, lambda: herramientas.reinstalar_programas(Path(sys.argv[i + 1])))
    return app.exec()


def _medir_y_salir_al_pintar(ventana, destino: str) -> None:
    """Solo para medir el arranque. NK_SALIR_AL_PINTAR=1 (imprime) o =<archivo> (agrega una linea,
    para el .exe sin consola): al primer pintado de la ventana mide los ms desde que nacio el
    proceso y la memoria, y sale sin mas. Con NK_MEDIR_TODAS=1 espera ademas a que esten creadas
    todas las paginas (ver VentanaPrincipal._crear_siguiente) y anota ese tiempo tambien.
    Linea del archivo: «ms_pintado RSS_MB privada_MB modulos [ms_todas RSS_MB_todas]»."""
    from PySide6.QtCore import QEvent, QObject, QTimer

    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    yo = ctypes.c_void_p(k32.GetCurrentProcess())

    class _Mem(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [
            (n, ctypes.c_size_t) for n in (
                "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                "PagefileUsage", "PeakPagefileUsage", "PrivateUsage")]

    def medida() -> tuple[float, float, float]:
        """(ms desde que nacio el proceso, RSS MB, memoria privada MB)"""
        t = (ctypes.c_ulonglong * 4)()
        k32.GetProcessTimes(yo, ctypes.byref(t, 0), ctypes.byref(t, 8),
                            ctypes.byref(t, 16), ctypes.byref(t, 24))
        ahora = ctypes.c_ulonglong()
        k32.GetSystemTimePreciseAsFileTime(ctypes.byref(ahora))
        m = _Mem()
        m.cb = ctypes.sizeof(m)
        ctypes.windll.psapi.GetProcessMemoryInfo(yo, ctypes.byref(m), m.cb)
        return (ahora.value - t[0]) / 10_000, m.WorkingSetSize / 2**20, m.PrivateUsage / 2**20

    def terminar(linea: str) -> None:
        if destino == "1":       # desde consola (python app.py): a la salida estandar
            if sys.stdout is not None:
                print(linea, flush=True)
        else:                    # el .exe no tiene consola: a un archivo
            with open(destino, "a", encoding="utf-8") as f:
                f.write(linea + "\n")
        k32.TerminateProcess(yo, 0)     # sin limpiar: os._exit a veces truena con hilos de Qt vivos

    class _Filtro(QObject):
        def eventFilter(self, obj, ev):
            if ev.type() == QEvent.Paint and not hasattr(self, "pintado"):
                ms, rss, priv = medida()
                self.pintado = f"{ms:.0f} {rss:.1f} {priv:.1f} {len(sys.modules)}"
                if not os.environ.get("NK_MEDIR_TODAS"):
                    terminar(self.pintado)
                else:
                    QTimer.singleShot(0, self.esperar)
            return False

        def esperar(self):
            if not ventana._todas_creadas:
                QTimer.singleShot(5, self.esperar)
                return
            ms, rss, _ = medida()
            terminar(f"{self.pintado} {ms:.0f} {rss:.1f}")

    ventana._filtro_medir = _Filtro(ventana)
    ventana.installEventFilter(ventana._filtro_medir)


def _al_desinstalar() -> int:
    """Quita la limpieza automatica, devuelve los programas retrasados al inicio normal
    (si no, dejarian de abrirse solos al quitar NightkeeperPC), deshace los ajustes de
    privacidad que puso la app y el perfil de rendimiento activo."""
    from nightkeeper.core import inicio, programada
    try:
        programada.programar("")
    except Exception:     # noqa: BLE001
        pass
    try:
        for e in inicio.listar():
            if e.subclave == "Retrasado":
                try:
                    inicio.quitar_retraso(e)
                except Exception:     # noqa: BLE001
                    continue
    except Exception:     # noqa: BLE001
        pass
    try:     # privacidad: vuelve cada ajuste a como estaba antes de NightkeeperPC
        from nightkeeper.core import privacidad
        conocidas = {a.clave for a in privacidad.AJUSTES}
        puestas = [k for k in privacidad._guardados() if k in conocidas]
        if puestas:
            privacidad.aplicar({k: False for k in puestas})
    except Exception:     # noqa: BLE001
        pass
    try:     # rendimiento: plan de energia, notificaciones, servicios y programas como estaban
        from nightkeeper.core import rendimiento
        cfg = rendimiento.cargar_config()
        if cfg.get("estado"):
            # no reabrir programas: el desinstalador corre como admin y los abriria elevados
            cfg["estado"].pop("reabrir", None)
            rendimiento._restaurar(cfg, [])
            cfg["activo"] = "normal"
            rendimiento.guardar_config(cfg)
    except Exception:     # noqa: BLE001
        pass
    return 0


def _migrar_de_cleanpc() -> None:
    """La app antes se llamaba CleanPC: mueve sus tareas de Windows a la carpeta nueva (una vez)."""
    viejas = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "Tasks", "CleanPC")
    if not os.path.isdir(viejas):
        return
    from nightkeeper.core import inicio, programada
    for paso in (programada.migrar_de_cleanpc, inicio.migrar_de_cleanpc):
        try:
            paso()
        except Exception:     # noqa: BLE001
            pass
    try:
        os.rmdir(os.path.join(viejas, "Inicio retrasado"))
        os.rmdir(viejas)
    except OSError:
        pass


def main() -> int:
    # la limpieza programada abre el .exe con RunAsInvoker (programada._comando); que no lo
    # hereden los instaladores que lance winget
    os.environ.pop("__COMPAT_LAYER", None)
    if not getattr(sys, "frozen", False):
        os.chdir(os.path.dirname(os.path.abspath(__file__)))
        sys.path.insert(0, os.getcwd())
    if _pedir_admin():
        return 0
    from nightkeeper.core import perfil
    os.environ["NIGHTKEEPER_PERFIL"] = perfil.ajustar()
    try:
        from nightkeeper.core import autoregistro
        autoregistro.configurar()
    except Exception:     # noqa: BLE001
        pass
    if "--limpieza-programada" in sys.argv:
        try:
            from nightkeeper.core import programada
            return programada.correr()
        except Exception as e:     # noqa: BLE001 - sin ventana: queda en el registro y el informe
            _anotar("La limpieza programada falló")
            try:
                import time
                from nightkeeper.core import informe
                informe.registrar({"inicio": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                   "errores": [f"Error inesperado: {e or type(e).__name__} "
                                               "(detalles en registro.log)"]})
            except Exception:     # noqa: BLE001
                pass
            return 1
    if "--programar" in sys.argv:          # lo usa el instalador: --programar semanal
        from nightkeeper.core import programada
        i = sys.argv.index("--programar")
        frec = sys.argv[i + 1] if i + 1 < len(sys.argv) else "semanal"
        try:
            programada.programar(frec if frec in programada.FRECUENCIAS else "semanal")
            return 0
        except Exception:     # noqa: BLE001
            return 1
    midiendo = bool(os.environ.get("NK_SALIR_AL_PINTAR"))     # medir el arranque: no tocar tareas
    if not midiendo:
        _migrar_de_cleanpc()
    if not midiendo and (len(sys.argv) == 1 or sys.argv[1:] == ["--sin-admin"]):
        try:     # tareas creadas por versiones anteriores (ver programada.reparar)
            from nightkeeper.core import programada, sistema as _s
            if _s.es_admin():
                programada.reparar()
        except Exception:     # noqa: BLE001
            _anotar("No se pudo revisar la limpieza programada")
    if "--instalar-kit" in sys.argv:       # lo usa el instalador: --instalar-kit <carpeta del kit>
        from pathlib import Path
        from nightkeeper.core import kit_red
        i = sys.argv.index("--instalar-kit")
        try:
            texto = kit_red.instalar(Path(sys.argv[i + 1]))
            from nightkeeper.core import sistema as _s
            (_s.carpeta_datos() / "kit_red_instalado.txt").write_text(texto, encoding="utf-8")
            return 0
        except Exception:     # noqa: BLE001
            _anotar("No se pudo instalar el kit de red")
            return 1
    if "--importar" in sys.argv:           # lo usa el instalador: --importar <nightkeeper.json>
        from pathlib import Path
        from nightkeeper.core import configuracion
        i = sys.argv.index("--importar")
        try:
            configuracion.importar(Path(sys.argv[i + 1]))
            return 0
        except Exception:     # noqa: BLE001
            return 1
    if "--al-desinstalar" in sys.argv:     # lo usa el desinstalador: deja Windows como estaba
        return _al_desinstalar()
    try:
        return _abrir()
    except ImportError as e:
        if str(getattr(e, "name", "") or e).startswith("PySide6"):
            _avisar_fallo("Falta PySide6.\n\n"
                          "Para instalarlo, ejecuta en una consola:\n"
                          "    python -m pip install PySide6")
        else:
            _avisar_fallo(f"Falta un módulo:\n\n{traceback.format_exc()}")
        return 1
    except Exception:     # noqa: BLE001
        _avisar_fallo(f"NightkeeperPC no pudo abrirse:\n\n{traceback.format_exc()}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
