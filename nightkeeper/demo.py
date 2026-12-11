"""Modo demo: datos de ejemplo en lugar de los de esta PC (para capturas y el video del README).

Se activa con NK_DEMO=1 (app.py y herramientas_dev/*.py llaman a `activar()`). No toca la lógica de
producción: reemplaza, en memoria y solo en este proceso, cada función que lee algo de la PC
(registro, discos, drivers, winget, PowerShell…) por una que devuelve datos inventados, y apaga
las que cambian algo (limpiar, desinstalar, instalar, registro, tareas…). Las preferencias, el
historial y los informes se leen de una carpeta temporal nueva, sembrada con ejemplos.

Los iconos de los programas de ejemplo se dibujan aquí (formas simples con los colores de
gui/tema.py). Nunca se extrae el icono de un programa instalado en esta PC.
"""
from __future__ import annotations

import os
import shutil
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

KB, MB, GB = 1024, 1024 ** 2, 1024 ** 3
ACTIVO = False
CARPETA: Path | None = None          # carpeta de datos de la demo (temporal)
PERFIL = r"C:\Users\Demo"
EQUIPO = "PC-DEMO"


def pedido() -> bool:
    return os.environ.get("NK_DEMO", "").strip() == "1"


# ================================================================ programas de ejemplo
# (clave, nombre, editor, versión, versión nueva, GB, glifo, color, carpeta, exe, fecha)
_PF, _LOCAL = r"C:\Program Files", PERFIL + r"\AppData\Local"
APPS = [
    ("aurora", "Aurora Navegador", "Aurora Labs", "128.0.2", "129.0.1", 0.42, "globo", "MAR",
     _PF + r"\Aurora", "aurora.exe", "2026-11-28"),
    ("parlo", "Parlo Chat", "Parlo Inc.", "3.4.1", "3.5.0", 0.38, "chat", "LILA",
     _LOCAL + r"\Parlo", "Parlo.exe", "2026-10-02"),
    ("ritmo", "Ritmo Música", "Ritmo Media", "1.2.9", "", 0.31, "nota", "ROSA",
     _LOCAL + r"\Ritmo", "Ritmo.exe", "2026-09-14"),
    ("lienzo", "Lienzo Foto", "Estudio Lienzo", "5.1.0", "", 2.8, "foto", "MENTA",
     _PF + r"\Lienzo Foto", "lienzo.exe", "2026-06-20"),
    ("cuaderno", "Cuaderno Notas", "Cuaderno Apps", "2.7.0", "2.8.1", 0.21, "notas", "MIEL",
     _LOCAL + r"\Programs\Cuaderno", "Cuaderno.exe", "2026-08-03"),
    ("nimbo", "Nimbo Sync", "Nimbo Cloud", "24.3.1", "", 0.29, "nube", "MAR",
     _PF + r"\Nimbo Sync", "NimboSync.exe", "2026-07-11"),
    ("arena", "Arena Juegos", "Arena Interactive", "9.1.4", "", 1.6, "juego", "ERROR",
     _PF + r"\Arena Juegos", "arena.exe", "2026-05-30"),
    ("taller", "Taller Código", "Taller Dev", "1.94.2", "1.95.0", 0.62, "codigo", "ACENTO",
     _LOCAL + r"\Programs\Taller Codigo", "taller.exe", "2026-11-15"),
    ("zip", "ZipRápido", "Utilidades Libres", "24.08", "", 0.01, "zip", "AVISO",
     _PF + r"\ZipRapido", "ziprapido.exe", "2025-12-01"),
    ("cine", "CineBox", "CineBox Project", "3.0.21", "", 0.18, "video", "LILA",
     _PF + r"\CineBox", "cinebox.exe", "2026-03-22"),
    ("hoja", "Hoja y Texto", "Suite Abierta", "24.8.4", "25.2.0", 1.3, "oficina", "OK",
     _PF + r"\Hoja y Texto", "suite.exe", "2026-02-09"),
    ("captura", "CapturaPro", "Capturas MX", "30.2.0", "", 0.45, "grabar", "ERROR",
     _PF + r"\CapturaPro", "capturapro.exe", "2026-10-27"),
    ("escudo", "Escudo Antivirus", "Escudo Seguridad", "12.0.3", "", 0.9, "escudo", "OK",
     _PF + r"\Escudo", "escudo.exe", "2026-11-30"),
    ("correo", "Correo Claro", "Claro Software", "1.18.0", "", 0.24, "correo", "MAR",
     _LOCAL + r"\Programs\Correo Claro", "correo.exe", "2026-04-18"),
    ("visor", "Visor PDF Ligero", "Lector Libre", "4.2.0", "", 0.09, "documento", "ROSA",
     _PF + r"\Visor PDF", "visorpdf.exe", "2026-01-25"),
    ("trazo", "Trazo Vectorial", "Trazo Studio", "2.3.1", "", 0.52, "pluma", "LILA",
     _PF + r"\Trazo", "trazo.exe", "2026-08-29"),
]
TIENDA = [("calc", "Calculadora Plus", "Apps Demo", "11.2", 0.02, "calculadora", "MAR"),
          ("clima", "Clima Hoy", "Apps Demo", "4.6", 0.05, "sol", "AVISO"),
          ("fotos", "Fotos Express", "Apps Demo", "2026.11", 0.31, "foto", "MENTA"),
          ("reloj", "Reloj Mundial", "Apps Demo", "3.1", 0.01, "reloj", "ACENTO")]

# ruta (en minúsculas) -> (glifo, color): para dibujar el icono de cada programa de ejemplo
_ICONOS: dict[str, tuple[str, str]] = {}


def _exe(a) -> str:
    return a[8] + "\\" + a[9]


def _registrar_iconos() -> None:
    for a in APPS:
        _ICONOS[_exe(a).lower()] = (a[6], a[7])
        _ICONOS[a[8].lower()] = (a[6], a[7])
    for t in TIENDA:
        _ICONOS[_carpeta_tienda(t).lower()] = (t[5], t[6])
    for ruta, glifo, color in _EXTRA_ICONOS:
        _ICONOS[ruta.lower()] = (glifo, color)


def _carpeta_tienda(t) -> str:
    return rf"C:\Program Files\WindowsApps\Demo.{t[1].replace(' ', '')}_{t[3]}.0_x64__demo"


# ejecutables que no son programas instalados (drivers, herramientas, tareas)
_EXTRA_ICONOS = [
    (_PF + r"\Audio HD\audiopanel.exe", "audio", "MIEL"),
    (_PF + r"\Impresora Demo\monitor.exe", "impresora", "MAR"),
    (_PF + r"\Aurora\updater.exe", "globo", "MAR"),
    (_PF + r"\Nimbo Sync\nimbo-mantenimiento.exe", "nube", "MAR"),
    (_LOCAL + r"\Programs\node\node.exe", "codigo", "OK"),
    (_LOCAL + r"\Programs\python\python.exe", "codigo", "MAR"),
]


def _programas():
    from .core import desinstalador as des
    salida = []
    for a in APPS:
        salida.append(des.Programa(a[1], a[3], a[2], a[10], int(a[5] * GB),
                                   desinstalar=f'"{a[8]}\\desinstalar.exe"', ubicacion=a[8],
                                   clave=rf"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Demo{a[0]}",
                                   icono=f'"{_exe(a)}",0'))
    return salida


def _tienda():
    from .core import desinstalador as des
    return [des.Programa(t[1], t[3], t[2], "2026-10-01", int(t[4] * GB), ubicacion=_carpeta_tienda(t),
                         tipo="tienda", paquete=f"Demo.{t[1].replace(' ', '')}_{t[3]}.0_x64__demo")
            for t in TIENDA]


# ================================================================ al iniciar Windows
def _inicio():
    from .core import inicio as ini
    HKCU, HKLM = ini.HKCU, ini.HKLM
    usuario, todos = "Registro (tu usuario)", "Registro (todos los usuarios)"

    def app(clave):
        return next(a for a in APPS if a[0] == clave)

    def run(nombre, exe, args, origen, colmena, activo, tipico, amigable="", dejar=""):
        return ini.Elemento(nombre, f'"{exe}" {args}'.strip(), origen, activo, colmena, "Run",
                            amigable=amigable, dejar=dejar, tipico=tipico)

    def tarea(nombre, exe, ruta, editor, activo, tipico, disparo="sesion"):
        quien = f" · {editor}"
        return ini.Elemento(nombre, f'"{exe}"', f"Tarea {ini.TEXTO_DISPARO[disparo]}{quien}", activo,
                            HKLM, "Tarea", tarea=ruta, disparo=disparo, editor=editor, tipico=tipico)

    return sorted([
        run("ParloChat", _exe(app("parlo")), "--minimizado", usuario, HKCU, True, "medio", "Parlo Chat"),
        run("RitmoMusica", _exe(app("ritmo")), "--segundo-plano", usuario, HKCU, True, "medio",
            "Ritmo Música"),
        run("NimboSync", _exe(app("nimbo")), "/background", todos, HKLM, True, "alto", "Nimbo Sync"),
        run("ArenaJuegos", _exe(app("arena")), "-silent", usuario, HKCU, True, "alto", "Arena Juegos"),
        run("EscudoAV", _exe(app("escudo")), "/tray", todos, HKLM, True, "medio", "Escudo Antivirus",
            ini.SEGURIDAD),
        run("AudioHD", _PF + r"\Audio HD\audiopanel.exe", "-s", todos, HKLM, True, "bajo",
            "Panel de audio HD", ini.DRIVER),
        run("MonitorImpresora", _PF + r"\Impresora Demo\monitor.exe", "", todos, HKLM, False, "bajo",
            "Monitor de la impresora"),
        run("CuadernoNotas", _exe(app("cuaderno")), "--oculto", usuario, HKCU, False, "bajo",
            "Cuaderno Notas"),
        run("CapturaPro", _exe(app("captura")), "/min", usuario, HKCU, True, "medio", "CapturaPro"),
        tarea("Actualizador de Aurora", _PF + r"\Aurora\updater.exe", r"\Aurora\Actualizador",
              "Aurora Labs", True, "bajo"),
        tarea("Mantenimiento de Nimbo Sync", _PF + r"\Nimbo Sync\nimbo-mantenimiento.exe",
              r"\Nimbo\Mantenimiento", "Nimbo Cloud", True, "bajo", "arranque"),
    ], key=lambda e: e.nombre.lower())


# ================================================================ actualizaciones (winget)
def _actualizaciones():
    from .core import actualizador
    salida = []
    for a in APPS:
        if a[4]:
            salida.append(actualizador.Actualizacion(
                a[1], f"Demo.{a[1].replace(' ', '')}", a[3], a[4], icono=_exe(a),
                marcado=a[4].split(".")[0] == a[3].split(".")[0]))
    return salida


# ================================================================ drivers
_DRIVERS = [  # (dispositivo, clase, fabricante, proveedor, versión, fecha, problema)
    ("Gráficos integrados de alto rendimiento", "Display", "Fabricante de gráficos", "Proveedor Demo",
     "31.0.101.5186", "2025-06-12", ""),
    ("Audio de alta definición", "MEDIA", "Audio HD", "Audio HD", "6.0.9600.1", "2025-02-18", ""),
    ("Controladora Ethernet 2.5 GbE", "Net", "Redes Demo", "Redes Demo", "2.1.4.3", "2024-11-05", ""),
    ("Adaptador Wi-Fi 6E", "Net", "Redes Demo", "Redes Demo", "23.60.1.2", "2025-04-30", ""),
    ("Adaptador Bluetooth", "Bluetooth", "Redes Demo", "Redes Demo", "23.60.0.1", "2025-04-30", ""),
    ("Controladora USB 3.2", "USB", "Chipset Demo", "Chipset Demo", "10.0.26100.1", "2024-09-01", ""),
    ("Controladora NVMe", "SCSIAdapter", "Almacenamiento Demo", "Almacenamiento Demo", "1.5.2.0",
     "2024-08-14", ""),
    ("Lector de tarjetas SD", "SDHost", "Periféricos Demo", "Periféricos Demo", "10.0.18.3", "2021-03-09",
     "No funciona: falta el driver"),
    ("Cámara web HD", "Camera", "Periféricos Demo", "Periféricos Demo", "1.0.4.12", "2024-01-22", ""),
    ("Teclado HID", "Keyboard", "(Teclados estándar)", "Microsoft", "10.0.26100.1", "2006-06-21", ""),
    ("Ratón HID", "Mouse", "(Ratones estándar)", "Microsoft", "10.0.26100.1", "2006-06-21", ""),
    ("Impresora de oficina", "Printer", "Impresora Demo", "Impresora Demo", "4.3.0.8", "2023-10-10", ""),
    ("Módulo de plataforma segura 2.0", "SecurityDevices", "(Estándar)", "Microsoft", "10.0.26100.1",
     "2006-06-21", ""),
    ("Motor de administración", "System", "Chipset Demo", "Chipset Demo", "2406.5.5.0", "2024-07-19", ""),
    ("Componente de audio", "SoftwareComponent", "Audio HD", "Audio HD", "1.0.0.12", "2025-02-18", ""),
]


def _drivers():
    from .core import drivers
    return [drivers.Driver(d, c, f, p, v, fe, f"oem{i + 10}.inf", True, pr)
            for i, (d, c, f, p, v, fe, pr) in enumerate(_DRIVERS)]


def _drivers_nuevos(avisar=lambda _: None):
    from .core import drivers
    avisar("Buscando en Windows Update…")
    time.sleep(0.6)
    return [drivers.Actualizacion("demo-1", "Redes Demo - Net - 23.80.0.4", "Adaptador Wi-Fi 6E",
                                  "Redes Demo", "Net", "2026-10-14", 14 * MB, "23.80.0.4",
                                  dispositivo="Adaptador Wi-Fi 6E", tiene_version="23.60.1.2",
                                  tiene_fecha="2025-04-30"),
            drivers.Actualizacion("demo-2", "Audio HD - MEDIA - 6.0.9700.2", "Audio de alta definición",
                                  "Audio HD", "MEDIA", "2026-09-02", 48 * MB, "6.0.9700.2",
                                  dispositivo="Audio de alta definición", tiene_version="6.0.9600.1",
                                  tiene_fecha="2025-02-18")]


def _drivers_viejos():
    from .core import drivers
    return [drivers.PaqueteViejo("oem41.inf", "graficos.inf", "Proveedor Demo", "Display", "31.0.101.4502",
                                 "2024-03-01", 820 * MB, "31.0.101.5186"),
            drivers.PaqueteViejo("oem27.inf", "audiohd.inf", "Audio HD", "MEDIA", "6.0.9500.1",
                                 "2024-05-11", 96 * MB, "6.0.9600.1"),
            drivers.PaqueteViejo("oem33.inf", "wifi6e.inf", "Redes Demo", "Net", "23.40.0.2",
                                 "2024-10-02", 61 * MB, "23.60.1.2")]


# ================================================================ restos
def _restos_antiguos(avisar=lambda _: None):
    from .core import desinstalador as des
    avisar("Leyendo programas instalados…")
    time.sleep(0.3)
    avisar("Buscando carpetas sin programa…")
    time.sleep(0.3)
    roaming = PERFIL + r"\AppData\Roaming"
    return [
        des.Resto("carpeta", _PF + r"\Editor Retro", 0, "Carpeta vacía", programa="Editor Retro"),
        des.Resto("carpeta", roaming + r"\JuegoPixel", 212 * MB,
                  "Carpeta donde estaba instalado", programa="Juego Pixel"),
        des.Resto("registro", r"HKCU\Software\ConvertidorMP3", 0,
                  "El programa ya no está, pero sigue en la lista de programas", programa="Convertidor MP3"),
        des.Resto("acceso", PERFIL + r"\Desktop\Editor Retro.lnk", 0,
                  "Acceso directo: apunta a un archivo que ya no existe", programa="Editor Retro"),
    ]


def _restos_de(p, indice=None):
    from .core import desinstalador as des
    roaming = PERFIL + r"\AppData\Roaming\\" + p.nombre.split()[0]
    return [des.Resto("carpeta", p.ubicacion or roaming, 0, "Carpeta donde estaba instalado",
                      programa=p.nombre),
            des.Resto("carpeta", roaming, 38 * MB, "Datos de la app", programa=p.nombre),
            des.Resto("registro", rf"HKCU\Software\{p.nombre.replace(' ', '')}", 0, "Lo creó el instalador",
                      programa=p.nombre)]


# ================================================================ limpieza
_LIMPIEZA = {  # clave -> (bytes, archivos)
    "temp_usuario": (1260 * MB, 3412), "temp_windows": (412 * MB, 860),
    "windows_update": (1840 * MB, 214), "entrega": (690 * MB, 37), "errores": (36 * MB, 12),
    "miniaturas": (148 * MB, 9), "navegadores": (530 * MB, 4120), "sombreadores": (310 * MB, 980),
    "prefetch": (22 * MB, 240), "papelera": (356 * MB, 48),
    "hist_aurora": (24 * MB, 9), "cookies_aurora": (3 * MB, 2),
    "app_parlo": (286 * MB, 1530), "app_ritmo": (940 * MB, 2210), "app_arena": (175 * MB, 3300),
    "app_taller": (96 * MB, 410), "dev_npm": (1120 * MB, 41000), "dev_pip": (380 * MB, 2900),
}
_NUEVAS = [  # categorías de programas de ejemplo
    ("hist_aurora", "Historial de Aurora", "Navegadores", "Páginas visitadas y sugerencias de la barra de "
     "direcciones. No toca favoritos, contraseñas ni pestañas abiertas."),
    ("cookies_aurora", "Cookies de Aurora", "Navegadores", "Tendrás que volver a iniciar sesión en los "
     "sitios web. No toca contraseñas guardadas."),
    ("app_parlo", "Parlo Chat", "Apps", "Caché de imágenes y videos de los chats. Se vuelve a crear al usarlo."),
    ("app_ritmo", "Ritmo Música", "Apps", "Canciones guardadas para escuchar más rápido. Se vuelven a bajar."),
    ("app_arena", "Arena Juegos (páginas de la tienda)", "Apps", "Páginas de la tienda guardadas. Se vuelven "
     "a bajar al abrirla."),
    ("app_taller", "Taller Código", "Apps", "Caché del editor y extensiones descargadas. Se vuelve a crear."),
]
_RUTAS_LIMPIEZA = {
    "temp_usuario": _LOCAL + r"\Temp", "temp_windows": r"C:\Windows\Temp",
    "windows_update": r"C:\Windows\SoftwareDistribution\Download",
    "entrega": r"C:\Windows\ServiceProfiles\NetworkService\AppData\Local\Microsoft\Windows\DeliveryOptimization",
    "errores": r"C:\ProgramData\Microsoft\Windows\WER", "miniaturas": _LOCAL + r"\Microsoft\Windows\Explorer",
    "navegadores": _LOCAL + r"\Aurora\User Data", "sombreadores": _LOCAL + r"\D3DSCache",
    "prefetch": r"C:\Windows\Prefetch", "papelera": r"C:\$Recycle.Bin",
    "hist_aurora": _LOCAL + r"\Aurora\User Data", "cookies_aurora": _LOCAL + r"\Aurora\User Data",
    "app_parlo": PERFIL + r"\AppData\Roaming\Parlo", "app_ritmo": _LOCAL + r"\Ritmo\Data",
    "app_arena": _LOCAL + r"\Arena\htmlcache", "app_taller": PERFIL + r"\AppData\Roaming\Taller",
    "dev_npm": _LOCAL + r"\npm-cache", "dev_pip": _LOCAL + r"\pip\cache",
}
_ICONO_CATEGORIA = {"hist_aurora": "aurora", "cookies_aurora": "aurora", "app_parlo": "parlo",
                    "app_ritmo": "ritmo", "app_arena": "arena", "app_taller": "taller"}
_ICONO_DEV = {"dev_npm": _LOCAL + r"\Programs\node\node.exe", "dev_pip": _LOCAL + r"\Programs\python\python.exe"}


def _categorias(declarativas: bool = True):
    from .core import limpieza
    propias = {c.clave: c for c in limpieza.categorias() + limpieza.categorias_dev()}
    lista = [propias[k] for k in ("temp_usuario", "temp_windows", "windows_update", "entrega", "errores",
                                  "miniaturas", "navegadores", "sombreadores", "prefetch", "papelera",
                                  "dev_npm", "dev_pip")]
    for clave, nombre, grupo, texto in _NUEVAS:
        lista.append(limpieza.Categoria(clave, nombre, texto, [], marcada=grupo == "Apps" and clave != "app_arena",
                                        grupo=grupo))
    for c in lista:
        _fingir_categoria(c)
    orden = {"Windows": 0, "Navegadores": 1, "Apps": 2, "Programación": 3}
    return sorted(lista, key=lambda c: orden.get(c.grupo, 9))


def _fingir_categoria(c) -> None:
    from .core import limpieza
    tam, n = _LIMPIEZA.get(c.clave, (0, 0))

    def analizar(tam=tam, n=n):
        time.sleep(0.05)
        return limpieza.Analisis(tam, [], n)

    c.existe = lambda: True
    c.abiertos = lambda: []
    c.analizar = analizar
    c.limpiar = lambda a: limpieza.Resultado(liberado=a.bytes, borrados=a.elementos)
    # la ruta que muestra el Panel al analizar: la de la demo, nunca la de esta PC
    c.objetivos = [(_RUTAS_LIMPIEZA.get(c.clave, PERFIL + r"\AppData\Local\Temp"), "contenido")]


def _iconos_limpieza(cats, programas=None, buscar=None):
    salida = {}
    for c in cats:
        if c.clave in _ICONO_CATEGORIA:
            a = next(x for x in APPS if x[0] == _ICONO_CATEGORIA[c.clave])
            salida[c.clave] = (_exe(a),)
        elif c.clave in _ICONO_DEV:
            salida[c.clave] = (_ICONO_DEV[c.clave],)
    return salida


# ================================================================ espacio en disco
_ARBOL = ("C:\\", 0, [
    ("Users", 0, [
        ("Demo", 2 * MB, [
            ("Videos", 120 * MB, [("Vacaciones 2025", 38 * GB, []), ("Tutoriales", 11 * GB, []),
                                  ("Grabaciones de pantalla", 6.4 * GB, [])]),
            ("Juegos", 0, [("Arena", 0, [("Ciudad de Neón", 64 * GB, []), ("Carreras Turbo", 41 * GB, []),
                                         ("Bosque Pixel", 3.2 * GB, [])])]),
            ("Imágenes", 300 * MB, [("Fotos 2024", 19 * GB, []), ("Fotos 2025", 23 * GB, []),
                                     ("Capturas", 1.1 * GB, [])]),
            ("Documentos", 1.4 * GB, [("Proyectos", 7.8 * GB, []), ("Facturas", 0.6 * GB, []),
                                      ("Escuela", 2.3 * GB, [])]),
            ("Descargas", 14 * GB, [("Instaladores", 9.5 * GB, [])]),
            ("Música", 0, [("Álbumes", 8.6 * GB, [])]),
            ("AppData", 0, [("Local", 21 * GB, []), ("Roaming", 6.2 * GB, [])]),
            ("Escritorio", 820 * MB, []),
        ]),
        ("Public", 40 * MB, []),
    ]),
    ("Windows", 0, [("System32", 9.8 * GB, []), ("WinSxS", 8.1 * GB, []), ("SoftwareDistribution", 1.9 * GB, []),
                    ("Installer", 4.6 * GB, []), ("Temp", 0.4 * GB, [])]),
    ("Program Files", 0, [("Lienzo Foto", 2.8 * GB, []), ("Arena Juegos", 1.6 * GB, []),
                          ("Hoja y Texto", 1.3 * GB, []), ("Escudo", 0.9 * GB, []), ("Aurora", 0.42 * GB, [])]),
    ("Program Files (x86)", 0, [("Comunes", 2.4 * GB, [])]),
    ("ProgramData", 0, [("Paquetes", 5.6 * GB, [])]),
], 13.5 * GB)
_GRANDES = [  # ruta relativa a PERFIL, GB, días desde el último cambio
    (r"Juegos\Arena\Ciudad de Neón\datos.pak", 38.0, 40),
    (r"Videos\Vacaciones 2025\Playa completa.mp4", 12.4, 160),
    (r"Juegos\Arena\Carreras Turbo\pistas.pak", 9.2, 300),
    (r"Descargas\Instaladores\sistema-linux.iso", 5.8, 420),
    (r"Videos\Tutoriales\Curso de edición.mkv", 4.1, 510),
    (r"Videos\Grabaciones de pantalla\partida-larga.mp4", 3.3, 95),
    (r"Documentos\Proyectos\respaldo-fotos.zip", 2.9, 610),
    (r"Imágenes\Fotos 2024\panorama.tif", 1.4, 700),
    (r"Descargas\Instaladores\suite-oficina.exe", 1.1, 380),
    (r"Música\Álbumes\concierto en vivo.flac", 0.9, 820),
    (r"Documentos\Escuela\presentacion final.pptx", 0.42, 900),
    (r"Descargas\manual de usuario.pdf", 0.21, 650),
]


def _arbol(origen):
    from .core import espacio
    ahora = time.time()

    def hacer(spec, padre, ruta_padre):
        nombre, propio, hijos = spec[0], int(spec[1]), spec[2]
        ruta = nombre if padre is None else os.path.join(ruta_padre, nombre)
        n = espacio.Nodo(espacio._nombre_de(ruta), ruta, padre, modificado=ahora - 86400 * 3)
        n.propio = propio
        n.propios = max(1, propio // (8 * MB)) if propio else 0
        n.tamano, n.archivos = propio, n.propios
        for h in hijos:
            hijo = hacer(h, n, ruta)
            n.hijos.append(hijo)
            n.tamano += hijo.tamano
            n.archivos += hijo.archivos
            n.carpetas += hijo.carpetas + 1
        if not hijos and propio:
            n.archivos = n.propios = max(3, propio // (40 * MB))
            n.carpetas = max(1, n.archivos // 25)
        if n.hijos and n.propio > 0:
            n.hijos.append(espacio.Nodo(espacio._texto_sueltos(n.propios), ruta, n, tamano=n.propio,
                                        propio=n.propio, archivos=n.propios, propios=n.propios,
                                        modificado=n.modificado, sueltos=True))
        n.hijos.sort(key=lambda h: (-h.tamano, h.nombre.lower()))
        espacio._renumerar(n)
        return n

    raiz_spec = (_ARBOL[0], int(_ARBOL[3]), _ARBOL[2])
    raiz = hacer(raiz_spec, None, "")
    destino = espacio.buscar(raiz, str(origen)) if str(origen).rstrip("\\") != "C:" else raiz
    if destino is None:
        destino = raiz
    destino.padre = None
    grandes = [espacio.Archivo(os.path.join(PERFIL, r), int(g * GB), ahora - d * 86400) for r, g, d in _GRANDES]
    return espacio.Resultado(destino, grandes, list(grandes), destino.archivos, destino.carpetas, 3, 0, 2.4)


def _analizar_espacio(origen, avisar=lambda _: None, cancelado=lambda: False, cada: float = 0.15):
    r = _arbol(origen)
    total = r.raiz.tamano
    pasos = 14
    rutas = [os.path.join(PERFIL, x) for x in ("Videos", "Juegos", "Imágenes", "Documentos", "AppData")]
    for i in range(1, pasos + 1):
        if cancelado():
            r.cancelado = True
            return r
        avisar({"archivos": r.archivos * i // pasos, "carpetas": r.carpetas * i // pasos,
                "bytes": total * i // pasos, "actual": rutas[i % len(rutas)]})
        time.sleep(0.12)
    return r


def _discos():
    from .core import espacio
    return [espacio.Disco("C:\\", "Sistema", 476 * GB, 144 * GB, False),
            espacio.Disco("D:\\", "Datos", 1863 * GB, 1104 * GB, False)]


def _uso_disco(ruta):
    r = str(ruta).upper()
    total, libre = (1863 * GB, 1104 * GB) if r.startswith("D") else (476 * GB, 144 * GB)
    return shutil._ntuple_diskusage(total, total - libre, libre)


# ================================================================ equipo, memoria, salud
def _memoria():
    from .core import rendimiento
    return rendimiento.Memoria(16 * GB, int(6.1 * GB))


def _ficha():
    from .core import equipo as eq
    ahora = datetime.now()
    return eq.Ficha(
        windows="Windows 11 Pro", version="24H2", build="26100.2605", arquitectura="64 bits",
        fabricante="Demo Systems", modelo=EQUIPO, portatil=False,
        cpu="Procesador x64 de 8 núcleos", nucleos=8, hilos=16, mhz=3600,
        ram_total=16 * GB, ram_libre=int(6.1 * GB),
        modulos=[eq.Modulo(8 * GB, 3200, "DDR4", "Ranura A1", "Genérica"),
                 eq.Modulo(8 * GB, 3200, "DDR4", "Ranura B1", "Genérica")], ranuras=4,
        graficas=[eq.Grafica("Gráficos integrados de alto rendimiento", "31.0.101.5186", "2025-06-12")],
        placa="Placa base Demo B650", bios="Demo BIOS 1.20", bios_fecha="2025-03-14",
        discos=[eq.Disco("SSD NVMe 512 GB", "SSD", "NVMe", 512 * 1000 ** 3, "Healthy"),
                eq.Disco("Disco duro 2 TB", "HDD", "SATA", 2000 * 1000 ** 3, "Healthy")],
        encendido_desde=ahora - timedelta(hours=3, minutes=12), bateria=None,
        wu=eq.EstadoWU(servicio="Manual", ultima_instalacion=ahora - timedelta(days=6),
                       ultima_busqueda=ahora - timedelta(days=1)),
        pendientes=[], leida=ahora)


def _pendientes_wu(avisar=lambda _: None):
    from .core import equipo as eq
    avisar("Consultando Windows Update…")
    time.sleep(0.5)
    return [eq.Pendiente("Actualización de seguridad acumulativa (demo)", "KB0000001", "Seguridad",
                         640 * MB, "Important")]


def _salud_historial():
    hoy = time.strftime("%Y-%m-%dT%H:%M:%S")
    return [{"fecha": hoy, "discos": {
        "DEMO-SSD-01": {"nombre": "SSD NVMe 512 GB", "tipo": "SSD", "salud": "Sano", "temperatura": 38,
                        "desgaste": 4, "horas": 2810, "errores": 0, "predice_falla": False, "smart": {},
                        "bajo_umbral": []},
        "DEMO-HDD-02": {"nombre": "Disco duro 2 TB", "tipo": "HDD", "salud": "Sano", "temperatura": 33,
                        "desgaste": None, "horas": 9120, "errores": 0, "predice_falla": False, "smart": {},
                        "bajo_umbral": []}}}]


def _salud_discos(guardar: bool = True):
    from .core import salud
    return [salud.Disco("DEMO-SSD-01", "SSD NVMe 512 GB", "SSD", 512 * 1000 ** 3, "Sano", 38, 52, 4, 2810),
            salud.Disco("DEMO-HDD-02", "Disco duro 2 TB", "HDD", 2000 * 1000 ** 3, "Sano", 33, 41, None, 9120)]


def _restauracion():
    from .core import restauracion as r
    ahora = datetime.now(timezone.utc)
    vol = "\\\\?\\Volume{00000000-demo-0000-0000-000000000000}\\"
    puntos = [r.Punto(14, ahora - timedelta(days=4), "NightkeeperPC: antes de limpiar", 0),
              r.Punto(13, ahora - timedelta(days=19), "Instalación de Lienzo Foto", 0),
              r.Punto(12, ahora - timedelta(days=33), "Actualización de Windows", 18)]
    inst = [r.Instantanea(f"{{demo-{p.numero}}}", p.fecha, vol) for p in puntos]
    return r.Estado(puntos, inst, vol, True, int(6.4 * GB), 0, 48 * GB)


def _privacidad():
    from .core import privacidad as pr
    return [pr.Estado(a, i % 3 != 1, False, True) for i, a in enumerate(pr.AJUSTES)]


def _hibernacion():
    from .core import rendimiento
    return rendimiento.Hibernacion(True, "completo", int(6.4 * GB), r"C:\hiberfil.sys", True, False)


# ================================================================ historial e informes (sembrados)
def _sembrar(carpeta: Path) -> None:
    import json
    ahora = datetime.now()
    libre = 144 * GB
    lineas = []
    for dias, origen, gb in ((62, "Limpieza", 3.1), (48, "Programada", 1.4), (34, "Panel", 2.2),
                             (20, "Programada", 0.9), (13, "Limpieza", 4.6), (6, "Programada", 1.2)):
        f = (ahora - timedelta(days=dias)).strftime("%Y-%m-%d %H:%M")
        b = int(gb * GB)
        lineas.append(json.dumps({"fecha": f, "origen": origen, "liberado": b, "libre_antes": libre - b,
                                  "libre_despues": libre, "detalle": [
                                      f"Archivos temporales de programas: {gb * 0.4:.1f} GB",
                                      f"Descargas de Windows Update: {gb * 0.6:.1f} GB"]},
                                 ensure_ascii=False))
    (carpeta / "historial.jsonl").write_text("\n".join(lineas) + "\n", encoding="utf-8")
    inicio = (ahora - timedelta(days=6)).replace(hour=12, minute=0, second=4)
    corrida = {"inicio": inicio.strftime("%Y-%m-%dT%H:%M:%S"), "version": "2.0.0",
               "minutos_desde_arranque": 95, "con_corriente": True, "duracion_s": 142,
               "liberado": int(1.2 * GB),
               "limpiadas": [["Archivos temporales de programas", int(0.5 * GB)],
                             ["Descargas de Windows Update", int(0.7 * GB)]],
               "saltadas": [["Parlo Chat", "estaba abierto"]],
               "actualizacion": {"actualizados": ["Cuaderno Notas 2.7.0"], "fallidos": {}, "saltados": []},
               "discos": []}
    (carpeta / "corridas_programadas.jsonl").write_text(json.dumps(corrida, ensure_ascii=False) + "\n",
                                                        encoding="utf-8")
    from dataclasses import asdict
    prefs = {"actualizar_ultima_busqueda": {"fecha": (ahora - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M"),
                                            "lista": [asdict(a) for a in _actualizaciones()]}}
    (carpeta / "preferencias.json").write_text(json.dumps(prefs, ensure_ascii=False, indent=1),
                                               encoding="utf-8")


# ================================================================ iconos dibujados
_COLORES_ICONO = ("MAR", "MENTA", "MIEL", "LILA", "ROSA")
_TIPOS = {  # extensión -> (glifo, color de la franja)
    **{e: ("video", "LILA") for e in (".mp4", ".mkv", ".avi", ".mov")},
    **{e: ("foto", "MENTA") for e in (".jpg", ".png", ".tif", ".raw", ".heic")},
    **{e: ("nota", "ROSA") for e in (".mp3", ".flac", ".wav")},
    **{e: ("zip", "MIEL") for e in (".zip", ".7z", ".rar", ".iso", ".pak", ".vhdx")},
    **{e: ("documento", "MAR") for e in (".pdf", ".docx", ".pptx", ".xlsx", ".txt")},
}


def _color(token: str, claro: bool = False) -> "QColor":
    from PySide6.QtGui import QColor
    from .gui import tema
    v = tema.CLARO.get(token, tema.CLARO["ACENTO"])
    if isinstance(v, tuple):
        v = v[0] if claro else v[1]
    return QColor(v)


def _limpio(fuente: str) -> str:
    f = fuente.strip()
    if f.lower().startswith("app:"):
        f = f[4:]
    f = f.strip().strip('"')
    if "," in f and f.rsplit(",", 1)[1].strip().lstrip("-").isdigit():
        f = f.rsplit(",", 1)[0].strip().strip('"')
    return os.path.normpath(f) if f else ""


def _dibujar_fuente(fuente: str, px: int):
    """QImage de una fuente de la demo (un programa de ejemplo, una carpeta o un archivo), o None.
    Solo dibuja: nunca abre el archivo."""
    ruta = _limpio(fuente)
    if not ruta:
        return None
    clave = ruta.lower()
    if clave in _ICONOS:
        glifo, color = _ICONOS[clave]
        return _icono_app(glifo, color, px)
    if len(clave) <= 3 and clave[1:2] == ":":
        return _icono_disco(px)
    ext = os.path.splitext(clave)[1]
    if ext == ".exe":
        return _icono_app("ventana", "ACENTO", px)
    if ext in _TIPOS or (ext and len(ext) <= 6 and " " not in ext):
        glifo, color = _TIPOS.get(ext, ("", "SECUNDARIO"))
        return _icono_archivo(glifo, color, px)
    return _icono_carpeta(px)


def _lienzo(px: int):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter
    img = QImage(px, px, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    return img, p


def _icono_app(glifo: str, color: str, px: int):
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QBrush, QLinearGradient, QPen
    img, p = _lienzo(px)
    base = _color(color)
    g = QLinearGradient(0, 0, 0, px)
    g.setColorAt(0, base.lighter(128))
    g.setColorAt(1, base)
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    m = px * 0.04
    p.drawRoundedRect(QRectF(m, m, px - 2 * m, px - 2 * m), px * 0.24, px * 0.24)
    blanco = _color("SOBRE_ACENTO")
    pluma = QPen(blanco, max(1.2, px * 0.075), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pluma)
    p.setBrush(Qt.NoBrush)
    u = px / 24.0
    r = lambda x, y, w, h: QRectF(x * u, y * u, w * u, h * u)      # noqa: E731
    pt = lambda x, y: QPointF(x * u, y * u)                         # noqa: E731
    if glifo == "globo":
        p.drawEllipse(r(6, 6, 12, 12))
        p.drawEllipse(r(9.5, 6, 5, 12))
        p.drawLine(pt(6, 12), pt(18, 12))
    elif glifo == "chat":
        p.drawRoundedRect(r(5.5, 6, 13, 9.5), 3 * u, 3 * u)
        p.drawPolyline([pt(9, 15.5), pt(8, 19), pt(12.5, 15.5)])
    elif glifo == "nota":
        p.drawLine(pt(10, 16.5), pt(10, 6.5))
        p.drawLine(pt(10, 6.5), pt(17, 5.5))
        p.drawLine(pt(17, 5.5), pt(17, 15))
        p.setBrush(blanco)
        p.drawEllipse(r(6.5, 15, 3.5, 3))
        p.drawEllipse(r(13.5, 13.5, 3.5, 3))
    elif glifo == "foto":
        p.drawRoundedRect(r(5, 6.5, 14, 11), 2 * u, 2 * u)
        p.drawPolyline([pt(6.5, 16), pt(10.5, 11.5), pt(13, 14), pt(15, 12.5), pt(17.5, 15.5)])
        p.drawEllipse(r(14, 8.5, 2.2, 2.2))
    elif glifo == "notas":
        p.drawRoundedRect(r(6.5, 5, 11, 14), 2 * u, 2 * u)
        for y in (9, 12, 15):
            p.drawLine(pt(9, y), pt(15, y))
    elif glifo == "nube":
        p.drawArc(r(5, 10, 7, 7), 90 * 16, 180 * 16)
        p.drawArc(r(8, 6, 9, 9), 20 * 16, 160 * 16)
        p.drawArc(r(13, 9.5, 6.5, 7.5), -90 * 16, 160 * 16)
        p.drawLine(pt(8.5, 17), pt(16.3, 17))
    elif glifo == "juego":
        p.drawRoundedRect(r(4.5, 8, 15, 9), 4.5 * u, 4.5 * u)
        p.drawLine(pt(8, 11), pt(8, 14))
        p.drawLine(pt(6.5, 12.5), pt(9.5, 12.5))
        p.setBrush(blanco)
        p.drawEllipse(r(14.5, 10.5, 1.6, 1.6))
        p.drawEllipse(r(16, 12.6, 1.6, 1.6))
    elif glifo == "codigo":
        p.drawPolyline([pt(9.5, 8), pt(5.5, 12), pt(9.5, 16)])
        p.drawPolyline([pt(14.5, 8), pt(18.5, 12), pt(14.5, 16)])
        p.drawLine(pt(13, 7), pt(11, 17))
    elif glifo == "zip":
        p.drawRoundedRect(r(6, 5, 12, 14), 2 * u, 2 * u)
        for y in (7, 9.5, 12):
            p.drawLine(pt(11, y), pt(13, y))
        p.drawRect(r(10.5, 14, 3, 3))
    elif glifo == "video":
        p.setBrush(blanco)
        p.drawPolygon([pt(9, 7), pt(18, 12), pt(9, 17)])
    elif glifo == "oficina":
        p.drawRoundedRect(r(6, 5, 12, 14), 2 * u, 2 * u)
        p.drawLine(pt(9, 9), pt(15, 9))
        p.drawLine(pt(9, 12), pt(15, 12))
        p.drawLine(pt(9, 15), pt(13, 15))
    elif glifo == "grabar":
        p.drawEllipse(r(5.5, 5.5, 13, 13))
        p.setBrush(blanco)
        p.drawEllipse(r(9, 9, 6, 6))
    elif glifo == "escudo":
        p.drawPolygon([pt(12, 5), pt(18, 7.5), pt(17.2, 13), pt(12, 19), pt(6.8, 13), pt(6, 7.5)])
        p.drawPolyline([pt(9.5, 12), pt(11.3, 14), pt(14.8, 10)])
    elif glifo == "correo":
        p.drawRoundedRect(r(5, 7, 14, 10), 2 * u, 2 * u)
        p.drawPolyline([pt(5.5, 8), pt(12, 13), pt(18.5, 8)])
    elif glifo == "documento":
        p.drawPolygon([pt(7, 5), pt(14, 5), pt(17.5, 8.5), pt(17.5, 19), pt(7, 19)])
        p.drawLine(pt(9.5, 12), pt(15, 12))
        p.drawLine(pt(9.5, 15), pt(15, 15))
    elif glifo == "pluma":
        p.drawLine(pt(7, 17), pt(16, 8))
        p.drawPolyline([pt(14, 6), pt(18, 10)])
        p.drawLine(pt(6, 18), pt(8, 18))
    elif glifo == "calculadora":
        p.drawRoundedRect(r(7, 5, 10, 14), 2 * u, 2 * u)
        p.drawLine(pt(9.5, 8.5), pt(14.5, 8.5))
        p.setBrush(blanco)
        for x in (9.3, 13.3):
            for y in (12, 15.3):
                p.drawEllipse(r(x, y, 1.4, 1.4))
    elif glifo == "sol":
        p.drawEllipse(r(9, 9, 6, 6))
        for x1, y1, x2, y2 in ((12, 4.5, 12, 6.5), (12, 17.5, 12, 19.5), (4.5, 12, 6.5, 12),
                               (17.5, 12, 19.5, 12), (6.7, 6.7, 8, 8), (16, 16, 17.3, 17.3),
                               (6.7, 17.3, 8, 16), (16, 8, 17.3, 6.7)):
            p.drawLine(pt(x1, y1), pt(x2, y2))
    elif glifo == "reloj":
        p.drawEllipse(r(5.5, 5.5, 13, 13))
        p.drawPolyline([pt(12, 8.5), pt(12, 12), pt(14.5, 13.5)])
    elif glifo == "audio":
        p.drawPolygon([pt(6, 10), pt(9, 10), pt(13, 6.5), pt(13, 17.5), pt(9, 14), pt(6, 14)])
        p.drawArc(r(12, 8.5, 6, 7), -60 * 16, 120 * 16)
    elif glifo == "impresora":
        p.drawRect(r(8, 5.5, 8, 4))
        p.drawRoundedRect(r(5, 9.5, 14, 7), 1.5 * u, 1.5 * u)
        p.drawRect(r(8, 14, 8, 5))
    else:       # ventana genérica
        p.drawRoundedRect(r(5, 6, 14, 12), 2 * u, 2 * u)
        p.drawLine(pt(5, 9.5), pt(19, 9.5))
    p.end()
    return img


def _icono_carpeta(px: int):
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QPainterPath
    img, p = _lienzo(px)
    u = px / 24.0
    p.setPen(Qt.NoPen)
    p.setBrush(_color("AVISO").darker(108))
    atras = QPainterPath()
    atras.moveTo(QPointF(2.5 * u, 6 * u))
    atras.lineTo(QPointF(9 * u, 6 * u))
    atras.lineTo(QPointF(11 * u, 8 * u))
    atras.lineTo(QPointF(21.5 * u, 8 * u))
    atras.lineTo(QPointF(21.5 * u, 19 * u))
    atras.lineTo(QPointF(2.5 * u, 19 * u))
    atras.closeSubpath()
    p.drawPath(atras)
    p.setBrush(_color("AVISO").lighter(125))
    p.drawRoundedRect(QRectF(2.5 * u, 9.5 * u, 19 * u, 10 * u), 1.6 * u, 1.6 * u)
    p.end()
    return img


def _icono_archivo(glifo: str, color: str, px: int):
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QPen
    img, p = _lienzo(px)
    u = px / 24.0
    p.setPen(QPen(_color("BORDE_FUERTE"), max(1.0, u * 0.9)))
    p.setBrush(_color("SUPERFICIE"))
    p.drawPolygon([QPointF(5 * u, 2.5 * u), QPointF(14.5 * u, 2.5 * u), QPointF(19 * u, 7 * u),
                   QPointF(19 * u, 21.5 * u), QPointF(5 * u, 21.5 * u)])
    p.setPen(Qt.NoPen)
    p.setBrush(_color(color))
    p.drawRoundedRect(QRectF(7 * u, 12.5 * u, 10 * u, 6.5 * u), 1.2 * u, 1.2 * u)
    if glifo == "video":
        p.setBrush(_color("SUPERFICIE"))
        p.drawPolygon([QPointF(10.6 * u, 13.8 * u), QPointF(14 * u, 15.75 * u), QPointF(10.6 * u, 17.7 * u)])
    p.end()
    return img


def _icono_disco(px: int):
    from PySide6.QtCore import QRectF, Qt
    img, p = _lienzo(px)
    u = px / 24.0
    p.setPen(Qt.NoPen)
    p.setBrush(_color("SECUNDARIO"))
    p.drawRoundedRect(QRectF(3 * u, 7 * u, 18 * u, 10 * u), 2.5 * u, 2.5 * u)
    p.setBrush(_color("OK"))
    p.drawEllipse(QRectF(15.5 * u, 11 * u, 2.4 * u, 2.4 * u))
    p.end()
    return img


def _extraer(fuentes, nombre: str, px: int):
    for f in fuentes:
        try:
            img = _dibujar_fuente(f, px)
        except Exception:     # noqa: BLE001
            img = None
        if img is not None and not img.isNull():
            return img
    return None


# ================================================================ activar
def _poner(modulo, nombre: str, valor) -> None:
    if not hasattr(modulo, nombre):
        raise AttributeError(f"{modulo.__name__}.{nombre} ya no existe: actualiza nightkeeper/demo.py")
    setattr(modulo, nombre, valor)


def _devuelve(valor):
    return lambda *a, **k: valor


def activar() -> Path:
    """Cambia todas las fuentes de datos por las de ejemplo. Llamar antes de crear la ventana."""
    global ACTIVO, CARPETA
    if ACTIVO:
        return CARPETA
    ACTIVO = True
    CARPETA = Path(tempfile.mkdtemp(prefix="nightkeeper_demo_"))
    _registrar_iconos()

    tempfile.gettempdir()        # fija la carpeta temporal real antes de cambiar TEMP
    os.environ.update({"USERPROFILE": PERFIL, "USERNAME": "Demo", "COMPUTERNAME": EQUIPO,
                       "HOMEPATH": r"\Users\Demo", "SystemDrive": "C:", "TEMP": _LOCAL + r"\Temp",
                       "TMP": _LOCAL + r"\Temp", "LOCALAPPDATA": _LOCAL,
                       "APPDATA": PERFIL + r"\AppData\Roaming", "USERDOMAIN": EQUIPO,
                       "OneDrive": PERFIL + r"\OneDrive"})
    shutil.disk_usage = _uso_disco

    from .core import (actualizador, arreglos, discos, drivers, duplicados, equipo, escalonado, espacio,
                       firmas, historial, inicio, kit_red, limpieza, monitor, perfil, privacidad, programada,
                       proyectos, rendimiento, restauracion, salud, sistema, version_nueva)
    from .core import desinstalador as des
    from .core import herramientas as her
    from .core import programas as progs

    # ---- carpeta de datos, perfil y permisos
    _poner(sistema, "carpeta_datos", lambda: CARPETA)
    _poner(sistema, "carpeta_respaldos_pesados", lambda crear=True: CARPETA / "respaldos")
    _poner(sistema, "es_admin", _devuelve(True))
    _poner(perfil, "carpeta", lambda nombre: Path(PERFIL) / str(nombre))
    _sembrar(CARPETA)

    # ---- nada que cambie la PC ni que pregunte a Windows (red de seguridad)
    for nombre, valor in (("powershell", ""), ("powershell_json", []), ("ejecutar", (1, "")),
                          ("crear_punto_restauracion", (True, "Punto creado (demo).")),
                          ("a_la_papelera", sistema.ResultadoPapelera(True)), ("vaciar_papelera", True),
                          ("abrir_en_explorador", None), ("relanzar_como_admin", False),
                          ("papelera_info", (356 * MB, 48))):
        _poner(sistema, nombre, _devuelve(valor))
    _poner(version_nueva, "revisar", _devuelve(None))

    # ---- programas y restos
    _poner(des, "listar_programas", _programas)
    _poner(des, "listar_apps_tienda", _tienda)
    _poner(des, "paquetes_tienda", _devuelve(set()))
    _poner(des, "sigue_instalado", _devuelve(False))
    _poner(des, "esperar_desinstalacion", _devuelve(True))
    _poner(des, "desinstalar", _devuelve(0))
    _poner(des, "buscar_restos", _restos_de)
    _poner(des, "buscar_restos_antiguos", _restos_antiguos)
    _poner(des, "procesos_en", _devuelve([]))
    _poner(des, "cerrar_procesos", _devuelve([]))
    _poner(des, "eliminar_restos", lambda restos, nombre="": des.ResultadoRestos(len(restos)))
    _poner(monitor, "tomar_foto", _devuelve({}))
    _poner(progs, "instalados", lambda *a, **k: [p.nombre for p in _programas()])

    # ---- al iniciar Windows
    _poner(inicio, "listar", lambda tareas=True, editores=False: [e for e in _inicio() if tareas or not e.es_tarea])
    _poner(inicio, "completar", lambda elementos, leer_archivos=True: elementos)
    for nombre in ("cambiar", "retrasar", "quitar_retraso", "cambiar_tarea"):
        _poner(inicio, nombre, _devuelve(None))
    _poner(escalonado, "abierto", _devuelve(False))
    _poner(escalonado, "capacidad", _devuelve({"tipo": "SSD", "bus": "NVMe"}))
    _poner(escalonado, "aplicar", _devuelve([]))

    # ---- actualizaciones de programas
    _poner(actualizador, "disponible", _devuelve(True))
    _poner(actualizador, "buscar", lambda *a, **k: (time.sleep(0.8), _actualizaciones())[1])
    _poner(actualizador, "actualizar", lambda lista, avisar=lambda _: None: [(a, True, "Listo") for a in lista])

    # ---- drivers
    _poner(drivers, "listar_drivers", _drivers)
    _poner(drivers, "dispositivos", _devuelve([]))
    _poner(drivers, "versiones_viejas", _drivers_viejos)
    _poner(drivers, "buscar_actualizaciones", _drivers_nuevos)
    _poner(drivers, "buscar_en_catalogo", _drivers_nuevos)
    _poner(drivers, "instalar", lambda lista, avisar=lambda _: None:
           drivers.ResultadoInstalacion([a.titulo for a in lista], [], False))
    _poner(drivers, "quitar_viejos", lambda paquetes, avisar=lambda _: None: ("", len(paquetes), CARPETA))
    _poner(drivers, "respaldar", _devuelve((True, "")))
    _poner(drivers, "restaurar", _devuelve((True, "")))
    _poner(kit_red, "tamano", _devuelve(180 * MB))

    # ---- limpieza
    _poner(limpieza, "todas", _categorias)
    _poner(limpieza, "abiertos", _devuelve([]))
    _poner(programada, "frecuencia", _devuelve("semanal"))
    _poner(programada, "programar", lambda frec, hora="12:00": "")

    # ---- espacio en disco
    _poner(espacio, "discos", _discos)
    _poner(espacio, "analizar", _analizar_espacio)
    _poner(historial, "libre", lambda unidad=historial.UNIDAD: _uso_disco(unidad).free)

    # ---- memoria, rendimiento, equipo
    _poner(rendimiento, "memoria", _memoria)
    _poner(rendimiento, "liberar_ram", _devuelve((int(1.3 * GB), "")))
    _poner(rendimiento, "hibernacion", _hibernacion)
    _poner(rendimiento, "tiene_bateria", _devuelve(False))
    _poner(rendimiento, "plan_activo", _devuelve("equilibrado"))
    _poner(rendimiento, "abiertos", _devuelve([]))
    _poner(rendimiento, "aplicar_perfil", _devuelve([]))
    _poner(rendimiento, "cambiar_hibernacion", lambda accion: _hibernacion())
    _poner(equipo, "leer_ficha", _ficha)
    _poner(equipo, "buscar_pendientes", _pendientes_wu)

    # ---- protección: restauración y salud de discos
    _poner(restauracion, "leer", _restauracion)
    for nombre in ("crear_ahora", "activar_proteccion"):
        _poner(restauracion, nombre, _devuelve((True, "Hecho (demo).")))
    _poner(restauracion, "borrar_viejos", _devuelve((0, [])))
    _poner(salud, "historial", _salud_historial)
    _poner(salud, "ultima_alerta", _devuelve([]))
    _poner(salud, "revisar", _salud_discos)
    _poner(salud, "leer", _salud_discos)

    # ---- privacidad
    _poner(privacidad, "estados", _privacidad)
    _poner(privacidad, "aplicar", _devuelve([]))

    # ---- herramientas (solo al pulsar sus botones): sin resultados de esta PC
    _poner(arreglos, "componentes_juegos", _devuelve([]))
    _poner(arreglos, "extensiones", _devuelve([]))
    _poner(arreglos, "salud_discos", lambda: _salud_discos())
    _poner(discos, "discos_virtuales", _devuelve([]))
    _poner(discos, "raices_onedrive", _devuelve([]))
    _poner(proyectos, "buscar", lambda *a, **k: [])
    _poner(duplicados, "buscar", lambda *a, **k: [])
    _poner(firmas, "revisar", lambda *a, **k: [])
    _poner(her, "buscar_accesos_rotos", _devuelve([]))

    # ---- interfaz: nombre del usuario, Windows Update, iconos y limpieza
    from .gui import comunes, iconos_app, pagina_limpieza, pagina_panel
    iconos_app.CARPETA_CACHE = CARPETA / "iconos"
    _poner(iconos_app, "_extraer", _extraer)
    _poner(pagina_panel, "pausa_windows_update", lambda ahora=None: (None, ""))
    _poner(pagina_limpieza, "resolver_iconos", _iconos_limpieza)
    _poner(comunes, "nombre_de_pila", _devuelve("Alex"))
    for m in (pagina_panel,):
        if hasattr(m, "nombre_de_pila"):
            m.nombre_de_pila = comunes.nombre_de_pila
    _ocultar_carpeta_real()
    return CARPETA


def _ocultar_carpeta_real() -> None:
    """La carpeta de datos de la demo vive en el TEMP real (lleva el nombre del usuario): el aviso
    de «Respaldos e historial» muestra en su lugar las rutas que tendría en C:\\Users\\Demo."""
    from .gui import ventana
    original = ventana.BarraTitulo.__init__
    if getattr(original, "_demo", False):
        return

    def __init__(self, *a, **k):
        original(self, *a, **k)
        if hasattr(self, "b_datos"):
            self.b_datos.setToolTip(
                "Abre la carpeta con las copias de seguridad y el historial de lo que hizo "
                f"NightkeeperPC:\n{PERFIL}\\Documents\\NightkeeperPC"
                f"\nCopias de los drivers: {_LOCAL}\\NightkeeperPC\\respaldos")

    __init__._demo = True
    ventana.BarraTitulo.__init__ = __init__
