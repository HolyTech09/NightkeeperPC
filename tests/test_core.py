"""Pruebas de la logica (no borran nada fuera de carpetas temporales)."""
import os
import time

from nightkeeper.core import desinstalador as des
from nightkeeper.core import limpieza, rendimiento, sistema


def test_tamano_legible():
    assert sistema.tamano_legible(0) == "0 B"
    assert sistema.tamano_legible(1536) == "1.5 KB"
    assert sistema.tamano_legible(5 * 1024**3) == "5.0 GB"


def test_nombre_base_quita_version_y_arquitectura():
    assert des.nombre_base("7-Zip 26.03 (x64)") == "7-Zip"
    assert des.nombre_base("Mozilla Firefox (x64 es-MX)") == "Mozilla Firefox"
    assert des.nombre_base("CPUID CPU-Z 3.02") == "CPUID CPU-Z"


def test_msiexec_cambia_a_desinstalar():
    p = des.Programa("X", desinstalar="MsiExec.exe /I{1234-ABCD}")
    assert des.comando_desinstalar(p) == "MsiExec.exe /X{1234-ABCD}"


def test_claves_no_marcan_editores_genericos():
    raiz, sub, editores = des._claves_busqueda(des.Programa("Google Chrome", editor="Google LLC"))
    assert "googlechrome" in raiz and "chrome" in sub
    assert "google" not in raiz            # nunca se borra la carpeta «Google» entera
    assert "google" in editores            # pero si se busca dentro de ella
    _, _, ed = des._claves_busqueda(des.Programa("Microsoft Teams", editor="Microsoft Corporation"))
    assert "microsoft" not in ed


def test_limpieza_borra_viejos_y_respeta_recientes(tmp_path, monkeypatch):
    # la edad cuenta tambien la fecha de creacion, que aqui no se puede atrasar: se finge que
    # todo se creo hace un dia y la de modificacion decide (el «nuevo» se modifico ahora)
    monkeypatch.setattr(limpieza, "_creado", lambda st: time.time() - 86400)
    viejo = tmp_path / "sub" / "viejo.tmp"
    viejo.parent.mkdir()
    viejo.write_bytes(b"x" * 100)
    hace_un_dia = time.time() - 86400
    os.utime(viejo, (hace_un_dia, hace_un_dia))
    nuevo = tmp_path / "nuevo.tmp"
    nuevo.write_bytes(b"y" * 50)
    c = limpieza.Categoria("prueba", "Prueba", "", [(str(tmp_path), "contenido")], edad_minima_horas=2)
    a = c.analizar()
    assert a.bytes == 100 and a.elementos == 1
    r = c.limpiar(a)
    assert r.liberado == 100 and r.borrados == 1
    assert not viejo.exists() and not viejo.parent.exists()     # la subcarpeta vacia se va
    assert nuevo.exists() and tmp_path.exists()                  # la base nunca se borra


def test_memoria_tiene_sentido():
    m = rendimiento.memoria()
    assert m.total > 0 and 0 <= m.porcentaje <= 100


def test_perfiles_por_defecto():
    claves = [p.clave for p in rendimiento.perfiles_por_defecto()]
    assert claves == ["normal", "trabajo", "gamer"]


def test_ruta_de_comando():
    from nightkeeper.core import rastreo
    assert rastreo.ruta_de_comando(r'"C:\Program Files\X\a.exe" --b') == r"c:\program files\x\a.exe"
    assert rastreo.ruta_de_comando(r"C:\Program Files\X\b.exe /s") == r"c:\program files\x\b.exe"
    assert rastreo.ruta_de_comando("rundll32.exe algo") == ""          # sin ruta completa
    assert rastreo.dentro_de(r"c:\program files\x\a.exe", [r"C:\Program Files\X"])
    assert not rastreo.dentro_de(r"c:\program files\xy\a.exe", [r"C:\Program Files\X"])


def test_quitar_anidados():
    r = [des.Resto("carpeta", r"C:\A"), des.Resto("carpeta", r"C:\A\B"), des.Resto("carpeta", r"C:\AB"),
         des.Resto("registro", r"HKCU\Software\X"), des.Resto("registro", r"HKCU\Software\X\Y")]
    assert [x.ruta for x in des._quitar_anidados(r)] == [r"C:\A", r"C:\AB", r"HKCU\Software\X"]


def test_tabla_de_winget():
    from nightkeeper.core import actualizador
    salida = ("\r   - \r   | \r\n"
              "Nombre               Id                 Versión  Disponible Origen\r\n"
              "---------------------------------------------------------------------\r\n"
              "7-Zip 26.03 (x64)    7zip.7zip          26.03    26.06      winget\r\n"
              "Podman               RedHat.Podman      5.8.3    6.0.1      winget\r\n"
              "2 actualizaciones disponibles.\r\n")
    filas = actualizador._tabla(salida)
    assert filas[0] == ["7-Zip 26.03 (x64)", "7zip.7zip", "26.03", "26.06", "winget"]
    assert filas[1][1] == "RedHat.Podman" and len(filas) == 2


def test_proyectos_encuentra_node_modules(tmp_path, monkeypatch):
    from nightkeeper.core import historial, proyectos
    monkeypatch.setattr(historial, "conservados", lambda: {})
    p = tmp_path / "app"
    (p / "node_modules" / "x").mkdir(parents=True)
    (p / "package.json").write_text("{}")
    (p / "node_modules" / "x" / "grande.bin").write_bytes(b"0" * (21 * 1024 * 1024))
    (tmp_path / "otro" / "node_modules").mkdir(parents=True)      # sin package.json: no se toca
    encontrados = proyectos.buscar([tmp_path])
    assert [c.ruta for c in encontrados] == [str(p / "node_modules")]
    assert encontrados[0].dias == 0 and not encontrados[0].marcado   # proyecto reciente


def test_historial_y_conservar(tmp_path, monkeypatch):
    from nightkeeper.core import historial, sistema
    monkeypatch.setattr(sistema, "carpeta_datos", lambda: tmp_path)
    historial.registrar("Prueba", 1000, 5000, ["a"])
    historial.registrar("Prueba", 500, 5000, ["b"])
    total, n, _ = historial.resumen()
    assert (total, n) == (1500, 2) and historial.registros()[0].detalle == ["b"]
    historial.conservar([("Resto|X", "texto", "aqui")])
    assert historial.es_conservado("resto|x")
    historial.olvidar(["RESTO|X"])
    assert not historial.conservados()


def test_ruta_reg_sin_cambio_de_perfil():
    from nightkeeper.core import perfil
    assert perfil.ruta_reg(r"HKCU\Software\X") == r"HKCU\Software\X"
    perfil.SID_REAL = "S-1-5-21-1"
    try:
        assert perfil.ruta_reg(r"HKCU\Software\X") == r"HKU\S-1-5-21-1\Software\X"
        assert perfil.ruta_reg(r"HKLM\Software\X") == r"HKLM\Software\X"
    finally:
        perfil.SID_REAL = None


def test_inicio_retrasado_partir_y_tiempos():
    from nightkeeper.core import inicio
    assert inicio.segundos_iso("PT1M30S") == 90 and inicio.segundos_iso("PT30S") == 30
    assert inicio.partir('"C:|X|a.exe" -silent'.replace("|", "\\")) == (r"C:\X\a.exe", "-silent")
    assert inicio._nombre_tarea('a/b:c') == "a_b_c"
    assert inicio.texto_retraso(60) == "1 minuto"


def test_visual_cpp_detecta_2015_a_2022():
    from nightkeeper.core import arreglos
    n = ["microsoft visual c++ 2022 x64 minimum runtime - 14.40", "microsoft visual c++ 2010  x86 redistributable"]
    assert arreglos._vc(n, "2015+", "x64") and not arreglos._vc(n, "2015+", "x86")
    assert arreglos._vc(n, "2010", "x86") and not arreglos._vc(n, "2005", "x86")


def test_privacidad_navegadores_no_marcada():
    from nightkeeper.core import limpieza
    cats = limpieza.categorias_privacidad()
    assert cats and not any(c.marcada for c in cats)
    assert all(c.procesos for c in cats)


def test_escalonado_voraz_separa_los_pesados_solo_si_hace_falta():
    from nightkeeper.core import escalonado
    pesado = {"cpu": [1.5] * 30, "disco": [60.0] * 30}
    ligero = {"cpu": [0.01] * 30, "disco": [0.0] * 30}
    perf = {"A": pesado, "B": dict(pesado), "C": ligero}
    sobrada = escalonado.voraz(perf, {"cpu": 16, "disco": 1500})
    assert set(sobrada.values()) == {0}                 # PC sobrada: nada se retrasa
    vieja = escalonado.voraz(perf, {"cpu": 2, "disco": 80})
    assert vieja["C"] == 0 and abs(vieja["A"] - vieja["B"]) >= 25   # los pesados, separados


def test_driverstore_solo_quita_versiones_viejas_sin_uso():
    from nightkeeper.core import drivers
    p = [{"I": "oem1.inf", "O": "nv.inf", "P": "NVIDIA", "C": "Display", "V": "31.0.15.5222", "F": "2024-03-01"},
         {"I": "oem7.inf", "O": "nv.inf", "P": "NVIDIA", "C": "Display", "V": "32.0.15.6094", "F": "2024-09-01"},
         {"I": "oem9.inf", "O": "nv.inf", "P": "NVIDIA", "C": "Display", "V": "9.18.13.4000", "F": "2015-01-01"},
         {"I": "oem3.inf", "O": "bt.inf", "P": "MTK", "C": "Bluetooth", "V": "1.9", "F": "2022-01-01"},
         {"I": "oem4.inf", "O": "hp.inf", "P": "HP", "C": "Printer", "V": "1.0", "F": "2020-01-01"},
         {"I": "oem5.inf", "O": "hp.inf", "P": "HP", "C": "Printer", "V": "2.0", "F": "2021-01-01"}]
    # oem9 esta en uso aunque sea vieja; la mas nueva (oem7, 32 > 9 numericamente) se queda
    viejos = drivers.elegir_viejos(p, usados={"oem9.inf"})
    assert [v["I"] for v in viejos] == ["oem1.inf"]
    assert viejos[0]["queda"] == "32.0.15.6094"


def test_smart_crudo_y_umbrales():
    from nightkeeper.core import salud
    datos, umb = bytearray(512), bytearray(512)
    def atributo(k, ident, actual, crudo, umbral):
        o = 2 + 12 * k
        datos[o], datos[o + 3], datos[o + 4] = ident, actual, actual
        datos[o + 5:o + 11] = crudo.to_bytes(6, "little")
        umb[o], umb[o + 1] = ident, umbral
    atributo(0, 5, 100, 8, 36)
    atributo(1, 194, 35, 35 | (60 << 16), 0)     # temperatura con min/max en bytes altos
    atributo(2, 197, 5, 1, 10)                   # actual 5 <= umbral 10: bajo el umbral
    t = salud.parsear_smart(bytes(datos), bytes(umb))
    assert t[5]["crudo"] == 8 and t[194]["crudo"] == 35
    assert t[197]["actual"] <= t[197]["umbral"]


def test_salud_alerta_cuando_sube_un_atributo_grave():
    from nightkeeper.core import salud
    previa = {"fecha": "2026-11-01T10:00:00", "discos": {"SN1": {"salud": "Sano", "errores": 0,
                                                                 "smart": {"5": 0, "199": 2}}}}
    d = salud.Disco("SN1", "Seagate", "Disco duro", 0, "Sano", smart={5: 0, 199: 2})
    salud.evaluar(d, [previa])
    assert not d.alerta and not d.cambios
    d = salud.Disco("SN1", "Seagate", "Disco duro", 0, "Sano", smart={5: 8, 199: 3})
    salud.evaluar(d, [previa])
    assert d.alerta
    assert any("(sectores reasignados): 0 → 8" in c for c in d.cambios)
    assert any("CRC" in c for c in d.cambios)


def test_politicas_del_actualizador():
    from nightkeeper.core import actualizador as ac
    A = ac.Actualizacion
    lista = [A("Zed", "ZedIndustries.Zed", "1.28", "1.31"), A("Podman", "RedHat.Podman", "5.8", "5.9"),
             A("Options+", "Logitech.OptionsPlus", "2.9", "3.0"), A("7-Zip", "7zip.7zip", "26.03", "26.06")]
    pol = {**ac.POLITICAS, "bloquear": ["redhat.*"], "saltar": {"7zip.7zip": "26.06"}}
    assert [a.id for a in ac.filtrar(lista, pol)] == ["ZedIndustries.Zed", "Logitech.OptionsPlus"]
    # en automatico: nunca versiones mayores (2.x -> 3.x); con «solo», solo esos
    auto = ac.automaticas([A("QqqXyzApp", "Nadie.QqqXyz", "1.0", "1.1"),
                           A("QqqMayor", "Nadie.QqqMayor", "2.9", "3.0")], ac.POLITICAS)
    assert [a.id for a in auto] == ["Nadie.QqqXyz"]
    assert ac.automaticas(auto, {**ac.POLITICAS, "solo": ["*otra*"]}) == []


def test_confianza_de_los_restos():
    from nightkeeper.core.desinstalador import Resto
    assert Resto("carpeta", r"C:\Program Files\7-Zip", motivo="Carpeta donde estaba instalado").confianza == 3
    assert Resto("registro", r"HKCU\Software\7-Zip", motivo="El nombre coincide con el programa").confianza == 2
    assert Resto("carpeta", r"C:\Program Files\Go", motivo="El nombre coincide con el programa").confianza == 1
    assert Resto("servicio", "XService", motivo="Servicio con su nombre").confianza == 1
    assert Resto("carpeta", r"C:\Program Files\Algo",
                 motivo="Ningún programa instalado usa esta carpeta (revísala antes)").confianza == 0


def test_kit_red_elige_el_mas_nuevo_de_red_para_windows_10():
    from nightkeeper.core import kit_red as k
    fila = ('<tr id="{g}_R{n}" style=""><td id="{g}_C1_R{n}"><a>{t}</a></td><td id="{g}_C2_R{n}">{p}</td>'
            '<td id="{g}_C3_R{n}">{c}</td><td id="{g}_C4_R{n}">{f}</td><td id="{g}_C5_R{n}">{v}</td>'
            '<td id="{g}_C6_R{n}">1.1 MB 1172824</td></tr>')
    datos = [("Realtek Driver Update (10.9)", "Windows 11 Client, version 24H2", "Drivers (Networking)", "10/2/2025", "10.9"),
             ("Realtek Driver Update (10.8)", "Windows 10, version 1809 and later", "Drivers (Networking)", "1/2/2025", "10.8"),
             ("Realtek Driver Update (10.75)", "Windows 10, version 1809 and later", "Drivers (Networking)", "5/2/2025", "10.75"),
             ("Realtek Bluetooth (99.0)", "Windows 10, version 1809 and later", "Drivers (Other Hardware)", "6/2/2026", "99.0")]
    html = "".join(fila.format(g=f"0000000{i}-0000-0000-0000-000000000000", n=i, t=t, p=p, c=c, f=f, v=v)
                   for i, (t, p, c, f, v) in enumerate(datos))
    paquetes = k.parsear_busqueda(html)
    assert len(paquetes) == 4 and paquetes[0].tamano == 1172824 and paquetes[1].fecha == "2025-01-02"
    # de red, con Windows 10, version numerica (10.75 > 10.8): no el Bluetooth ni el solo de Windows 11
    assert k.elegir(paquetes).version == "10.75"


def test_winapp2_detecta_recorta_y_respeta_rutas_peligrosas(tmp_path, monkeypatch):
    from nightkeeper.core import limpiadores as L
    app = tmp_path / "AppData" / "Roaming" / "MiApp"
    (app / "cache" / "sub").mkdir(parents=True)
    (app / "cache" / "a.bin").write_bytes(b"x" * 10)
    (app / "cache" / "sub" / "b.bin").write_bytes(b"x" * 20)
    (app / "cache" / "guardar.bin").write_bytes(b"x" * 5)
    (app / "log.txt").write_bytes(b"x" * 3)
    (app / "config.json").write_bytes(b"{}")
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData" / "Roaming"))
    ini = r"""
; Version: 1
[MiApp *]
DetectFile=%AppData%\MiApp
FileKey1=%AppData%\MiApp|*.txt
FileKey2=%AppData%\MiApp\cache|*|REMOVESELF
ExcludeKey1=FILE|%AppData%\MiApp\cache|guardar.bin
RegKey1=HKCU\Software\MiApp
[No instalada *]
DetectFile=%AppData%\NoExiste
FileKey1=%AppData%\NoExiste|*
[Peligrosa *]
FileKey1=%UserProfile%|*.*|RECURSE
FileKey2=%WinDir%\System32\LogFiles|*
[Zen Saved Usernames & Passwords *]
FileKey1=%AppData%\MiApp|key4.db;logins.json
[Perfil *]
DetectFile=%AppData%\MiApp
FileKey1=%AppData%\MiApp|logins.json;*.tmp
[Solo registro *]
RegKey1=HKCU\Software\Algo
[Con aviso *]
Warning=Borra tus partidas guardadas.
DetectFile=%AppData%\MiApp
FileKey1=%AppData%\MiApp\cache|*.bin
"""
    cats = L.desde_winapp2(ini, existe_reg=lambda k: False, version=(10, 0))
    nombres = [c.nombre for c in cats]
    assert nombres == ["Con aviso ⚠", "MiApp", "Perfil"]
    assert cats[2].claves_archivo[0][1] == ["*.tmp"]          # logins.json nunca
    mi = cats[1]
    assert not mi.marcada and not mi.requiere_admin
    a = mi.analizar()
    assert sorted(f.name for f in a.archivos) == ["a.bin", "b.bin", "log.txt"] and a.bytes == 33
    mi.limpiar(a)
    assert not (app / "cache" / "sub").exists() and (app / "cache" / "guardar.bin").exists()
    assert (app / "config.json").exists()
    assert cats[0].advertencia
    # lo que ya limpia una categoria integrada no se cuenta dos veces
    (app / "cache" / "c.bin").write_bytes(b"x")
    for c in cats:
        c.cubiertas = (str(app / "cache").lower() + "\\",)
    assert cats[0].analizar().elementos == 0
    assert L._os_coincide("6.2|", (10, 0)) and not L._os_coincide("|6.1", (10, 0))


def test_lista_de_programas_desmarca_dependencias_y_valida_ids():
    from nightkeeper.core import programas as pr
    datos = {"Sources": [
        {"SourceDetails": {"Name": "winget"}, "Packages": [
            {"PackageIdentifier": "7zip.7zip"}, {"PackageIdentifier": "Microsoft.VCRedist.2015+.x64"},
            {"PackageIdentifier": "Microsoft.WindowsAppRuntime.1.8"}, {"PackageIdentifier": "7zip.7zip"}]},
        {"SourceDetails": {"Name": "msstore"}, "Packages": [{"PackageIdentifier": "9NBLGGH4LS1F"}]}]}
    lista = pr.parsear_export(datos)
    assert [(p.id, p.marcado) for p in lista] == [("7zip.7zip", True), ("Microsoft.VCRedist.2015+.x64", False),
                                                  ("Microsoft.WindowsAppRuntime.1.8", False), ("9NBLGGH4LS1F", True)]
    assert lista[3].fuente == "msstore"
    # lo que llega de un archivo: ids raros (comillas, espacios, «&») no pasan a la linea de comandos
    leidos = pr.desde_json([p.dict() for p in lista] + [{"id": "x & del *"}, {"id": "a\"b"}, {"nombre": "sin id"},
                                                        {"id": "Ok.App", "fuente": "otra"}])
    assert [p.id for p in leidos][-1] == "Ok.App" and leidos[-1].fuente == "winget" and len(leidos) == 5


def test_version_nueva_compara_numeros_y_elige_el_instalador():
    from nightkeeper.core import version_nueva as vn
    assert vn.mas_nueva("1.10.0", "1.9.3") and not vn.mas_nueva("v1.4.0", "1.4.0") and vn.mas_nueva("2", "1.9")
    rel = {"assets": [{"name": "NightkeeperPC.exe", "browser_download_url": "x", "size": 1},
                      {"name": "Instalar.NightkeeperPC.1.5.0.exe", "browser_download_url": "y", "size": 2}]}
    assert vn.elegir_instalador(rel) == ("Instalar.NightkeeperPC.1.5.0.exe", "y", 2)


def test_informe_de_la_corrida_cuenta_problemas_y_lee_corridas_viejas(tmp_path, monkeypatch):
    from nightkeeper.core import informe
    monkeypatch.setattr(sistema, "carpeta_datos", lambda: tmp_path)
    informe.registrar({"inicio": "2026-12-01T03:00:00", "duracion_s": 4, "liberado": 10})   # formato viejo
    informe.registrar({"inicio": "2026-12-02T03:00:00", "pospuesta": "batería baja", "con_corriente": False,
                       "bateria_pct": 20})
    informe.registrar({"inicio": "2026-12-03T03:00:00", "version": "1.6.0", "liberado": 3 * 1024**2,
                       "limpiadas": [["Temporales", 3 * 1024**2]], "saltadas": [["Caché de Chrome", "estaba abierto: chrome"]],
                       "fallidas": [["Miniaturas", "acceso denegado"]],
                       "actualizacion": {"actualizados": ["7zip.7zip"], "fallidos": {"Git.Git": "código 1"}},
                       "discos": ["SSD: 61 °C"]})
    cs = informe.corridas()
    assert [c["inicio"][8:10] for c in cs] == ["03", "02", "01"] and informe.ultima() == cs[0]
    assert len(informe.problemas(cs[0])) == 3 and informe.problemas(cs[2]) == []
    assert informe.resumen(cs[0]) == "Hecho: 3.0 MB liberados · 1 programa actualizado · ⚠ 3 problemas"
    assert informe.resumen(cs[1]) == "Pospuesto: batería baja"
    t = informe.texto(cs[0])
    assert "✓ Temporales: 3.0 MB" in t and "estaba abierto: chrome" in t and "✗ Git.Git: código 1" in t
    assert "sin detalle" in informe.texto(cs[2]) and "con batería (20 %)" in informe.texto(cs[1])


def test_firmas_windows_firmado_y_patrones_de_malware(tmp_path):
    from nightkeeper.core import firmas as fi
    windir = os.environ.get("WINDIR", r"C:\Windows")
    f = fi.firma(os.path.join(windir, "System32", "notepad.exe"))     # firmado por catalogo
    assert f.estado == "valida" and f.microsoft
    propio = tmp_path / "propio.ini"        # win.ini viene en el catalogo de algunas imagenes (CI)
    propio.write_text("[x]\n")
    assert fi.firma(str(propio)).estado == "sin firma"
    assert fi.firma(r"C:\no\existe.exe").estado == "no existe"
    ps = os.path.join(windir, "System32", "WindowsPowerShell", "v1.0", "powershell.exe").lower()
    mala = fi.Elemento("Tarea", r"\Actualizador", r"\Actualizador", ps,
                       r'powershell.exe -w hidden -File "C:\Users\ana\AppData\Roaming\x\run.ps1"')
    assert fi.aviso(mala) and fi.objetivo_real(mala) == r"C:\Users\ana\AppData\Roaming\x\run.ps1"
    buena = fi.Elemento("Tarea", r"\Microsoft\X", r"\Microsoft\X", ps, "powershell.exe -NoProfile Get-Date")
    assert not fi.aviso(buena) and not fi.objetivo_real(buena)
    mala.firma, mala.aviso = fi.Firma("no existe"), fi.aviso(mala)
    assert mala.gravedad == 2
    vieja = fi.Elemento("Tarea", r"\Microsoft\Windows\Y", r"\Microsoft\Windows\Y",
                        os.path.join(windir, "System32", "quitado.exe").lower(), firma=fi.Firma("no existe"))
    assert vieja.gravedad == 0 and "sin efecto" in fi.describir(vieja)


def test_duplicados_agrupa_por_contenido_y_nunca_borra_todas_las_copias(tmp_path, monkeypatch):
    from nightkeeper.core import duplicados as du
    datos = os.urandom(300_000)
    (tmp_path / "Fotos").mkdir()
    (tmp_path / "Downloads").mkdir()
    (tmp_path / "Juego").mkdir()
    original = tmp_path / "Fotos" / "a.jpg"
    original.write_bytes(datos)
    os.utime(original, (time.time() - 9999, time.time() - 9999))
    (tmp_path / "Downloads" / "a (1).jpg").write_bytes(datos)
    (tmp_path / "Fotos" / "casi.jpg").write_bytes(datos[:-1] + b"x")          # mismo tamano, otro final
    os.link(original, tmp_path / "Fotos" / "enlace.jpg")                       # enlace duro: no cuenta
    (tmp_path / "Juego" / "motor.dll").write_bytes(b"x")                       # carpeta de programa
    (tmp_path / "Juego" / "a.jpg").write_bytes(datos)
    grupos = du.buscar([tmp_path], minimo=1024)
    assert len(grupos) == 1 and len(grupos[0].archivos) == 2
    g = grupos[0]
    queda = [a for a in g.archivos if not a.marcado]
    assert len(queda) == 1 and queda[0].ruta.endswith("a.jpg") and "Fotos" in queda[0].ruta
    # aunque se marquen todas, una copia se queda
    mandadas = []
    monkeypatch.setattr(sistema, "a_la_papelera", lambda rutas: mandadas.extend(rutas) or True)
    n, _, errores = du.a_la_papelera(grupos, g.archivos)
    assert mandadas == [str(tmp_path / "Downloads" / "a (1).jpg")] and errores


def test_drivers_catalogo_compara_por_fecha_y_extensiones_sin_version_base():
    from nightkeeper.core import drivers as d
    from nightkeeper.core.kit_red import Paquete
    disp = d.Dispositivo("Realtek(R) Audio", "MEDIA", "Realtek", "6.0.9980.1", "2026-04-20", "oem9.inf",
                         ["HDAUDIO\\FUNC_01&VEN_10EC&DEV_0897&SUBSYS_14629C95&REV_1004",
                          "HDAUDIO\\FUNC_01&VEN_10EC&DEV_0897&SUBSYS_14629C95"])
    assert d.clave_busqueda(disp.ids) == "HDAUDIO\\FUNC_01&VEN_10EC&DEV_0897"
    viejo = Paquete("a", "Realtek - MEDIA - 6.0.9492.1", "Windows 11 Client", "Drivers (Sound)",
                    "2023-03-13", "n/a", 1)
    nuevo = Paquete("b", "Realtek MEDIA Driver Update (6.0.10029.1)", "Windows 10, version 1903",
                    "Drivers (Sound)", "2026-08-10", "6.0.10029.1", 2)
    otro_so = Paquete("c", "x (9.9.9.9)", "Windows Server 2025", "Drivers (Sound)", "2027-01-01", "9.9.9.9", 3)
    assert d.mejor_del_catalogo(disp, [viejo]) is None              # lo instalado es mas nuevo
    a = d.mejor_del_catalogo(disp, [viejo, nuevo, otro_so])
    assert a and a.id == "b" and a.tiene_version == "6.0.9980.1" and a.version == "6.0.10029.1"
    # Realtek LAN: 1168.x (su pagina) vs 10.x (Windows Update): manda la fecha, no la version
    lan = d.Dispositivo("GbE", "NET", "Realtek", "1168.31.603.2026", "2026-03-05", "", ["PCI\\VEN_10EC&DEV_8168"])
    assert d.mejor_del_catalogo(lan, [Paquete("x", "t", "Windows 11", "Drivers (Networking)",
                                              "2025-10-02", "10.79.50.1003", 1)]) is None
    # extension: no se muestra la version del driver base del monitor
    mon = d.Dispositivo("Monitor LG", "Monitor", "Microsoft", "10.0.26100.1", "2006-06-20", "", ["MONITOR\\GSM5C91"])
    ext = d.Actualizacion("e", "LG - Extension - 1.1.2025.226", fabricante="LG Electronics Inc.",
                          clase="Extension", hwid="monitor\\gsm5c91")
    d.completar([ext], [mon], ext={})
    assert ext.dispositivo == "Monitor LG" and ext.tiene_version == ""
    assert d.version_del_titulo(ext.titulo) == "1.1.2025.226"
