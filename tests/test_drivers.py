"""Pruebas de logica pura de drivers (no instalan nada)."""
from nightkeeper.core import drivers as d
from nightkeeper.core.kit_red import Paquete

IDS = ["PCI\\VEN_10EC&DEV_8168&SUBSYS_86771043&REV_15", "PCI\\VEN_10EC&DEV_8168&SUBSYS_86771043",
       "PCI\\VEN_10EC&DEV_8168&CC_020000"]


def test_id_exacto_quita_rev_y_deja_subsys():
    assert d.id_exacto(IDS) == "PCI\\VEN_10EC&DEV_8168&SUBSYS_86771043"
    assert d.id_exacto(["USB\\VID_0BDA&PID_8153&REV_3000"]) == "USB\\VID_0BDA&PID_8153"
    assert d.id_exacto([]) == ""


def test_inf_acepta_exige_subsys_si_el_paquete_es_de_un_oem():
    exacto, clave = d.id_exacto(IDS), d.clave_busqueda(IDS)
    propio = "%n% = inst, PCI\\VEN_10EC&DEV_8168&SUBSYS_86771043"
    otro_oem = "%n% = inst, PCI\\VEN_10EC&DEV_8168&SUBSYS_0A6B1028"
    generico = "%n% = inst, PCI\\VEN_10EC&DEV_8168"
    assert d.inf_acepta([propio], exacto, clave)
    assert not d.inf_acepta([otro_oem], exacto, clave)            # hecho para Dell
    assert d.inf_acepta([generico], exacto, clave)
    assert not d.inf_acepta([generico + "\n" + otro_oem], exacto, clave)   # especifico de otro
    assert d.inf_acepta([otro_oem, propio], exacto, clave)
    assert not d.inf_acepta(["nada que ver"], exacto, clave)


def test_catalogo_prefiere_los_paquetes_de_la_busqueda_con_subsys():
    disp = d.Dispositivo("GbE", "NET", "Realtek", "10.1", "2024-01-01", "", IDS)
    de_otro = Paquete("otro", "Dell LAN (10.9)", "Windows 11", "Drivers (Networking)", "2026-05-01", "10.9", 1)
    propio = Paquete("propio", "ASUS LAN (10.5)", "Windows 11", "Drivers (Networking)", "2025-02-01", "10.5", 1)
    a = d.mejor_del_catalogo(disp, [de_otro, propio], {"propio"})
    assert a and a.id == "propio" and a.hwid_exacto == "PCI\\VEN_10EC&DEV_8168&SUBSYS_86771043"
    assert a.hwid == "PCI\\VEN_10EC&DEV_8168"
    # sin busqueda exacta, como antes: el mas nuevo
    assert d.mejor_del_catalogo(disp, [de_otro, propio]).id == "otro"


def test_restaurar_cuenta_los_agregados_de_pnputil():
    assert d.paquetes_agregados("Total driver packages:  5\nAdded driver packages:  0") == 0
    assert d.paquetes_agregados("Total de paquetes de controladores: 4\n"
                                "Paquetes de controladores agregados: 3") == 3
    assert d.paquetes_agregados("Access is denied.") is None


def test_restaurar_no_dice_exito_si_no_agrego_nada(monkeypatch, tmp_path):
    salidas = iter([(0, "Total driver packages: 5\nAdded driver packages: 0"),
                    (1, "Total driver packages: 5\nAdded driver packages: 2"),
                    (0, "algo sin resumen"), (5, "Access is denied.")])
    monkeypatch.setattr(d.sistema, "ejecutar", lambda *a, **k: next(salidas))
    assert [d.restaurar(tmp_path)[0] for _ in range(4)] == [False, True, True, False]
