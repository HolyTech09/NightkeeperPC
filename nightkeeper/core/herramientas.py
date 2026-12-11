"""Herramientas: reparar archivos de Windows, accesos directos rotos y optimizar discos."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from . import perfil, sistema


def _texto(salida: str) -> str:
    """sfc escribe en UTF-16 aunque se le capture como texto: quitar los nulos y el ruido."""
    t = salida.replace("\x00", "")
    t = re.sub(r"[^\S\n]*\r", "\n", t)
    return "\n".join(l.strip() for l in t.splitlines() if l.strip() and "%" not in l)


def reparar_windows(avisar=lambda _: None) -> str:
    """DISM /RestoreHealth (repara el almacen de componentes) y despues SFC /scannow."""
    informe = []
    avisar("Paso 1 de 2: revisando la copia de reparación de Windows (DISM, 10 a 30 minutos)…")
    codigo, salida = sistema.ejecutar(["DISM", "/Online", "/Cleanup-Image", "/RestoreHealth"], 7200)
    informe.append("Copia de reparación (DISM): " + ("terminó bien." if codigo == 0 else
                                                     f"terminó con el código de error {codigo}."))
    informe.append(_texto(salida).splitlines()[-1] if _texto(salida) else "")
    avisar("Paso 2 de 2: revisando los archivos de Windows (SFC, 5 a 15 minutos)…")
    codigo, salida = sistema.ejecutar(["sfc", "/scannow"], 7200)
    t = _texto(salida)
    ultimas = [l for l in t.splitlines() if not l.lower().startswith(("comenzando", "beginning",
                                                                       "esto llevar", "this process",
                                                                       "comprobación", "verification"))]
    informe.append("Archivos de Windows (SFC): " + " ".join(ultimas[-3:]))
    return "\n".join(x for x in informe if x)


@dataclass
class AccesoRoto:
    ruta: str
    destino: str


def _carpetas_accesos() -> list[Path]:
    env = os.environ
    return [perfil.carpeta("Desktop"),
            Path(env.get("PUBLIC", r"C:\Users\Public")) / "Desktop",
            Path(env.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs",
            Path(env.get("ProgramData", "")) / r"Microsoft\Windows\Start Menu\Programs"]


def buscar_accesos_rotos() -> list[AccesoRoto]:
    """Accesos .lnk que apuntan a un archivo o carpeta local que ya no existe."""
    carpetas = [str(c) for c in _carpetas_accesos() if c.is_dir()]
    lista = ",".join("'" + c.replace("'", "''") + "'" for c in carpetas)
    script = rf"""
$sh = New-Object -ComObject WScript.Shell
@(foreach ($c in @({lista})) {{
  Get-ChildItem -LiteralPath $c -Filter *.lnk -Recurse -ErrorAction SilentlyContinue | ForEach-Object {{
    try {{ $t = $sh.CreateShortcut($_.FullName).TargetPath }} catch {{ $t = '' }}
    [pscustomobject]@{{ R = $_.FullName; T = $t }}
  }}
}}) | ConvertTo-Json -Compress
"""
    rotos = []
    for d in sistema.powershell_json(script, 300):
        destino = str(d.get("T") or "")
        # solo rutas locales con letra de unidad que exista (no red, no USB desconectado)
        if not re.match(r"^[A-Za-z]:\\", destino):
            continue
        if not os.path.exists(destino[:3]) or os.path.exists(destino):
            continue
        rotos.append(AccesoRoto(str(d.get("R")), destino))
    return rotos


def optimizar_discos(avisar=lambda _: None) -> str:
    """Lo mismo que «Desfragmentar y optimizar unidades»: TRIM en SSD, desfragmentar en HDD."""
    script = r"""
$r = @()
Get-Volume | Where-Object { $_.DriveLetter -and $_.DriveType -eq 'Fixed' -and $_.FileSystem -in 'NTFS','ReFS' } | ForEach-Object {
  try { Optimize-Volume -DriveLetter $_.DriveLetter -ErrorAction Stop; $r += "$($_.DriveLetter): optimizado" }
  catch { $r += "$($_.DriveLetter): $($_.Exception.Message)" }
}
$r -join "`n"
"""
    avisar("Optimizando discos (en discos duros puede tardar bastante)…")
    return sistema.powershell(script, tiempo=None).strip() or "No hay discos que optimizar."


# ---------------------------------------------------------------- CompactOS
# Comprime los archivos de Windows con WOF (XPRESS4K). Libera de 2 a 4 GB y se revierte con
# /compactos:never. En discos de 32/64 GB es la diferencia entre poder actualizar o no. El costo
# (descomprimir al leer) se compensa en discos lentos: se lee menos del disco.
MUESTRA_COMPACT = ("ntoskrnl.exe", "shell32.dll", "mshtml.dll", "Windows.UI.Xaml.dll")


def compactos_activo() -> bool | None:
    """Sin depender del idioma de «compact /compactos:query»: si los archivos grandes del sistema
    ocupan en disco bastante menos que su tamano, estan comprimidos."""
    import ctypes
    k = ctypes.windll.kernel32
    k.GetCompressedFileSizeW.restype = ctypes.c_ulong
    real = disco = 0
    for f in MUESTRA_COMPACT:
        p = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", f)
        if not os.path.exists(p):
            continue
        alto = ctypes.c_ulong(0)
        bajo = k.GetCompressedFileSizeW(p, ctypes.byref(alto))
        real += os.path.getsize(p)
        disco += (alto.value << 32) + bajo
    return None if not real else disco < 0.8 * real


def compactos_conviene() -> tuple[bool, str]:
    """Recomendacion: disco del sistema de 64 GB o menos, o con menos de 10 GB libres."""
    import shutil
    u = shutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
    gb = lambda b: b / 1024**3
    if gb(u.total) <= 70 or gb(u.free) < 10:
        return True, (f"Disco del sistema: {gb(u.total):.0f} GB, {gb(u.free):.1f} GB libres. Conviene "
                      "comprimir Windows.")
    return False, (f"Disco del sistema: {gb(u.total):.0f} GB, {gb(u.free):.0f} GB libres. No hace "
                   "falta comprimir Windows.")


def compactos(activar: bool, avisar=lambda _: None) -> str:
    avisar("Comprimiendo Windows (de 10 a 30 minutos)…" if activar else "Descomprimiendo Windows…")
    import shutil
    antes = shutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\").free
    codigo, salida = sistema.ejecutar(["compact", "/compactos:" + ("always" if activar else "never")], 7200)
    despues = shutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\").free
    cambio = despues - antes
    estado = compactos_activo()
    if estado is activar:
        return (("Windows quedó comprimido. " if activar else "Windows quedó sin comprimir. ")
                + (f"Se liberaron {sistema.tamano_legible(cambio)}." if cambio > 0 else
                   f"Se usaron {sistema.tamano_legible(-cambio)}."))
    return f"No se pudo terminar (compact devolvió el código {codigo}).\n\n{_texto(salida)[-800:]}"
