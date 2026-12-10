# -*- mode: python ; coding: utf-8 -*-
# Receta de PyInstaller para NightkeeperPC. La usan construir_instalador.bat (carpeta, «onedir»)
# y construir_exe.bat (un solo archivo: con NK_UN_ARCHIVO=1). A mano:
#     python -m PyInstaller --noconfirm --clean NightkeeperPC.spec
#
# Deja fuera lo que el programa no usa (medido: la carpeta baja de ~122 MB a ~50 MB):
#   - modulos de Qt que solo arrastran los plugins (Quick/Qml por el teclado virtual, Pdf por el
#     plugin de imagenes PDF, Network/OpenGL) y opengl32sw.dll (OpenGL por software, 20 MB)
#   - plugins de imagen que no se usan: solo hacen falta .ico y .svg
#   - traducciones de Qt (no se carga ningun QTranslator: los textos son propios)
# Si algun dia se usa una imagen .png/.jpg o QtNetwork, hay que quitarlo de aqui.
import os

UN_ARCHIVO = os.environ.get("NK_UN_ARCHIVO") == "1"
RAIZ = SPECPATH

MODULOS_FUERA = [
    "PySide6.QtNetwork", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtQml",
    "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    "PySide6.QtWebEngineCore", "PySide6.Qt3DCore", "PySide6.QtMultimedia",
    "PySide6.QtVirtualKeyboard", "PySide6.QtDBus",
    "tkinter", "pytest", "unittest", "pydoc", "doctest", "lib2to3", "idlelib",
]
# plugins de Qt que si se usan; los demas se quitan
PLUGINS = {"platforms": {"qwindows"}, "imageformats": {"qico", "qsvg"},
           "iconengines": {"qsvgicon"}}
DLL_FUERA = {"opengl32sw", "qt6pdf", "qt6qml", "qt6qmlmeta", "qt6qmlmodels", "qt6qmlworkerscript",
             "qt6quick", "qt6virtualkeyboard", "qt6network", "qt6opengl", "qt6dbus"}


def _sirve(destino: str) -> bool:
    partes = destino.replace("\\", "/").lower().split("/")
    nombre = os.path.splitext(partes[-1])[0]
    if "pyside6" in partes:
        if "translations" in partes:
            return False
        if "plugins" in partes:
            i = partes.index("plugins")
            tipo = partes[i + 1] if i + 1 < len(partes) - 1 else ""
            return nombre in PLUGINS.get(tipo, set())
        if nombre in DLL_FUERA:
            return False
    return True


a = Analysis(
    [os.path.join(RAIZ, "app.py")],
    datas=[(os.path.join(RAIZ, "recursos"), "recursos")],
    excludes=MODULOS_FUERA,
    optimize=2,           # sin docstrings ni asserts: el codigo no usa ninguno de los dos
)
a.binaries = [b for b in a.binaries if _sirve(b[0])]
a.datas = [d for d in a.datas if _sirve(d[0])]
pyz = PYZ(a.pure)

comunes = dict(
    name="NightkeeperPC",
    debug=False,
    strip=False,
    upx=False,            # UPX dispara falsos positivos de antivirus
    console=False,
    uac_admin=True,
    icon=[os.path.join(RAIZ, "recursos", "nightkeeper.ico")],
)

if UN_ARCHIVO:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], runtime_tmpdir=None, **comunes)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **comunes)
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="NightkeeperPC")
