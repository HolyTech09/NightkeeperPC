"""Ronda 2 (desinstalador, drivers, kit de red, inicio): logica pura, sin tocar el sistema."""
import io
import urllib.error

import pytest

from nightkeeper.core import desinstalador as des
from nightkeeper.core import drivers as d
from nightkeeper.core import escalonado, inicio, kit_red, perfil, sistema

IDS = ["PCI\\VEN_10EC&DEV_8168&SUBSYS_86771043&REV_15", "PCI\\VEN_10EC&DEV_8168&SUBSYS_86771043",
       "PCI\\VEN_10EC&DEV_8168&CC_020000"]


# ---------------------------------------------------------------- desinstalador
def test_tienda_usa_la_cuenta_de_la_sesion(monkeypatch):
    scripts = []
    monkeypatch.setattr(sistema, "powershell", lambda s, tiempo=None: scripts.append(s) or "")
    app = des.Programa("App", tipo="tienda", paquete="Fam.App_1.0_x64__abc")
    monkeypatch.setattr(perfil, "SID_REAL", None)
    des.desinstalar(app)
    assert "-User" not in scripts[-1]
    monkeypatch.setattr(perfil, "SID_REAL", "S-1-5-21-1-2-3-1001")
    des.desinstalar(app)
    assert scripts[-1].endswith("-User 'S-1-5-21-1-2-3-1001'")


def test_listar_tienda_con_otra_cuenta_pasa_el_sid(monkeypatch):
    scripts = []
    monkeypatch.setattr(sistema, "powershell_json", lambda s, tiempo=None: scripts.append(s) or [])
    monkeypatch.setattr(perfil, "SID_REAL", "S-1-5-21-9")
    des.listar_apps_tienda()
    des.paquetes_tienda()
    assert all("Get-AppxPackage -User 'S-1-5-21-9'" in s for s in scripts)
    assert "__USUARIO__" not in scripts[0]


def test_sigue_instalado_tienda_con_un_solo_powershell(monkeypatch):
    llamadas = []
    monkeypatch.setattr(sistema, "powershell_json",
                        lambda s, tiempo=None: llamadas.append(s) or ["Fam.A_1_x64__z", "Fam.B_2_x64__z"])
    tienda = des.paquetes_tienda()
    a = des.Programa("A", tipo="tienda", paquete="Fam.A_1_x64__z")
    c = des.Programa("C", tipo="tienda", paquete="Fam.C_1_x64__z")
    assert des.sigue_instalado(a, tienda) and not des.sigue_instalado(c, tienda)
    assert len(llamadas) == 1


def test_paquetes_tienda_si_falla_no_inventa(monkeypatch):
    def falla(*_a, **_k):
        raise sistema.ErrorPowerShell("x")
    monkeypatch.setattr(sistema, "powershell_json", falla)
    assert des.paquetes_tienda() is None
    assert not des.sigue_instalado(des.Programa("A", tipo="tienda", paquete="p"))


def _sin_sistema(monkeypatch, tmp_path, ejecutar):
    monkeypatch.setattr(sistema, "carpeta_datos", lambda: tmp_path)
    monkeypatch.setattr(sistema, "ejecutar", ejecutar)


def test_carpeta_sin_papelera_lo_dice_y_no_dice_en_uso(monkeypatch, tmp_path):
    _sin_sistema(monkeypatch, tmp_path, lambda *a, **k: (0, ""))
    carpeta = tmp_path / "Programa"
    carpeta.mkdir()
    monkeypatch.setattr(sistema, "a_la_papelera",
                        lambda rutas: sistema.ResultadoPapelera(True, [str(r) for r in rutas]))
    r = des.eliminar_restos([des.Resto("carpeta", str(carpeta))], "X")
    assert r.borrados == 0
    assert "no cabe en la Papelera" in r.fallidos[0] and "en uso" not in r.fallidos[0]


def test_firewall_sin_respaldo_no_se_borra(monkeypatch, tmp_path):
    _sin_sistema(monkeypatch, tmp_path, lambda *a, **k: (1, "error"))
    borradas = []
    monkeypatch.setattr(sistema, "powershell", lambda s, t=None: borradas.append(s) or "")
    r = des.eliminar_restos([des.Resto("firewall", "{id}", extra="Regla")], "X")
    assert not borradas and r.borrados == 0 and "respaldar" in r.fallidos[0]


def test_firewall_se_respalda_antes_de_borrar(monkeypatch, tmp_path):
    orden = []

    def ejecutar(cmd, *a, **k):
        if cmd[:3] == ["netsh", "advfirewall", "export"]:
            orden.append("respaldo")
            open(cmd[3], "w").close()
        return 0, ""
    _sin_sistema(monkeypatch, tmp_path, ejecutar)
    monkeypatch.setattr(sistema, "powershell", lambda s, t=None: orden.append("borrar") or "")
    r = des.eliminar_restos([des.Resto("firewall", "{id}", extra="Regla")], "X")
    assert orden == ["respaldo", "borrar"] and r.borrados == 1
    assert r.respaldo_firewall.endswith(".wfw")


def test_cerrar_procesos_solo_los_que_se_vieron(monkeypatch):
    scripts = []
    monkeypatch.setattr(sistema, "powershell_json", lambda s, t=None: scripts.append(s) or [])
    assert des.cerrar_procesos(["C:\\App"], set()) == []
    assert not scripts                     # nada que cerrar: ni siquiera corre PowerShell
    des.cerrar_procesos(["C:\\App"], {12, 34})
    assert "$ids = @(12,34)" in scripts[0] or "$ids = @(34,12)" in scripts[0]
    assert "$ids -contains $p.Id" in scripts[0]


def test_procesos_en_no_cierra_nada(monkeypatch):
    scripts = []
    monkeypatch.setattr(sistema, "powershell_json",
                        lambda s, t=None: scripts.append(s) or [{"I": 5, "N": "app"}])
    assert des.procesos_en(["C:\\App"]) == [(5, "app")]
    assert "Stop-Process" not in scripts[0]


# ---------------------------------------------------------------- kit de red: descargas
def test_url_permitida_solo_microsoft_y_https():
    assert kit_red.url_permitida("https://catalog.s.download.windowsupdate.com/d/x.cab")
    assert kit_red.url_permitida("https://download.windowsupdate.com/x.cab")
    assert not kit_red.url_permitida("http://catalog.s.download.windowsupdate.com/x.cab")
    assert not kit_red.url_permitida("https://download.windowsupdate.com.malo.com/x.cab")
    assert not kit_red.url_permitida("https://ejemplo.com/x.cab")


def test_enlaces_fuerza_https_y_descarta_otros_hosts(monkeypatch):
    html = ("x.url = 'http://download.windowsupdate.com/a.cab'; "
            "y.url = 'https://otro.ejemplo.com/b.cab';")
    monkeypatch.setattr(kit_red, "_get", lambda *a, **k: html)
    p = kit_red.Paquete("id", "t", "", "", "", "", 0)
    assert kit_red.enlaces(p) == ["https://download.windowsupdate.com/a.cab"]


class _Resp(io.BytesIO):
    def __init__(self, datos, url, largo=None):
        super().__init__(datos)
        self._url = url
        self.headers = {"Content-Length": str(len(datos) if largo is None else largo)}

    def geturl(self):
        return self._url


def test_descargar_corta_si_es_mas_grande_que_el_catalogo(monkeypatch, tmp_path):
    url = "https://catalog.s.download.windowsupdate.com/x.cab"
    monkeypatch.setattr(kit_red.urllib.request, "urlopen",
                        lambda *a, **k: _Resp(b"x" * (3 * 1024 ** 2), url, largo=0))
    destino = tmp_path / "p.cab"
    with pytest.raises(kit_red.DescargaMala):
        kit_red.descargar(url, destino, tamano=1000)
    assert not destino.exists()


def test_descargar_no_sigue_redirecciones_a_otro_host(monkeypatch, tmp_path):
    url = "https://catalog.s.download.windowsupdate.com/x.cab"
    monkeypatch.setattr(kit_red.urllib.request, "urlopen",
                        lambda *a, **k: _Resp(b"x", "https://malo.com/x.cab"))
    with pytest.raises(kit_red.DescargaMala):
        kit_red.descargar(url, tmp_path / "p.cab")


def test_descargar_bien(monkeypatch, tmp_path):
    url = "https://catalog.s.download.windowsupdate.com/x.cab"
    monkeypatch.setattr(kit_red.urllib.request, "urlopen", lambda *a, **k: _Resp(b"abc", url))
    kit_red.descargar(url, tmp_path / "p.cab", tamano=3)
    assert (tmp_path / "p.cab").read_bytes() == b"abc"


def test_expandir_revisa_el_resultado(monkeypatch, tmp_path):
    monkeypatch.setattr(sistema, "ejecutar", lambda *a, **k: (1, "Can't open input file"))
    with pytest.raises(kit_red.DescargaMala, match="dañado"):
        kit_red.expandir(tmp_path / "p.cab", tmp_path)
    monkeypatch.setattr(sistema, "ejecutar", lambda *a, **k: (0, ""))
    with pytest.raises(kit_red.DescargaMala):            # salio bien pero no trae .inf
        kit_red.expandir(tmp_path / "p.cab", tmp_path)
    (tmp_path / "a.inf").write_text("x")
    kit_red.expandir(tmp_path / "p.cab", tmp_path)


# ---------------------------------------------------------------- drivers: catalogo
def _disp(nombre, ids, version="1.0", fecha="2020-01-01"):
    return d.Dispositivo(nombre, "Net", "Realtek", version, fecha, "", ids)


def test_catalogo_avisa_los_que_no_pudo_revisar(monkeypatch):
    otro = ["PCI\\VEN_8086&DEV_15BC&REV_10"]
    monkeypatch.setattr(d, "dispositivos", lambda: [_disp("LAN", IDS), _disp("Wi-Fi", otro)])

    def buscar(texto):
        if "8086" in texto:
            raise ValueError("el HTML cambió")
        return []
    monkeypatch.setattr(kit_red, "buscar", buscar)
    r = d.buscar_en_catalogo()
    assert list(r) == [] and r.sin_revisar == ["Wi-Fi"]


def test_catalogo_reintenta_los_tiempos_agotados(monkeypatch):
    monkeypatch.setattr(d, "dispositivos", lambda: [_disp("LAN", ["PCI\\VEN_10EC&DEV_8168"])])
    monkeypatch.setattr(d.time, "sleep", lambda _: None)
    veces = []

    def buscar(texto):
        veces.append(texto)
        if len(veces) == 1:
            raise urllib.error.URLError(TimeoutError("timed out"))
        return []
    monkeypatch.setattr(kit_red, "buscar", buscar)
    r = d.buscar_en_catalogo()
    assert len(veces) == 2 and r.sin_revisar == []


def test_es_pasajero():
    assert d.es_pasajero(TimeoutError())
    assert d.es_pasajero(urllib.error.HTTPError("u", 503, "x", {}, None))
    assert not d.es_pasajero(urllib.error.HTTPError("u", 404, "x", {}, None))
    assert not d.es_pasajero(ValueError())


def test_driver_cambio():
    a = d.Actualizacion("id", "t", hwid=d.clave_busqueda(IDS), hwid_exacto=d.id_exacto(IDS),
                        tiene_version="1.0", tiene_fecha="2020-01-01")
    assert d.driver_cambio(a, [_disp("LAN", IDS)]) is False                  # sigue igual
    assert d.driver_cambio(a, [_disp("LAN", IDS, "2.0", "2026-01-01")]) is True
    assert d.driver_cambio(a, [_disp("Otro", ["USB\\VID_1&PID_2"])]) is None  # no aparece
    a.tiene_version = a.tiene_fecha = ""
    assert d.driver_cambio(a, [_disp("LAN", IDS)]) is None                   # nada que comparar


def test_instalar_de_catalogo_sin_enlace_da_mensaje_claro(monkeypatch):
    monkeypatch.setattr(kit_red, "enlaces", lambda p: [])
    ok, nota = d.instalar_de_catalogo(d.Actualizacion("id", "t", origen="catalogo"))
    assert not ok and "enlace" in nota and "index" not in nota


def test_instalar_reporta_lo_que_solo_quedo_en_el_almacen(monkeypatch):
    monkeypatch.setattr(d, "instalar_de_catalogo", lambda a, avisar=None: (True, "almacen"))
    r = d.instalar([d.Actualizacion("id", "Paquete", origen="catalogo")])
    assert r.instaladas == [] and r.solo_en_almacen == ["Paquete"]


# ---------------------------------------------------------------- inicio
def test_candidatos_reusa_la_lista_ya_leida(monkeypatch):
    def no(*_a, **_k):
        raise AssertionError("no debe volver a leer el inicio")
    monkeypatch.setattr(inicio, "listar", no)
    e = inicio.Elemento("App", '"C:\\Apps\\app.exe"', "Registro", True, 0, "Run")
    apagado = inicio.Elemento("Otra", '"C:\\Apps\\otra.exe"', "Registro", False, 0, "Run")
    assert escalonado.candidatos([e, apagado]) == [e]
