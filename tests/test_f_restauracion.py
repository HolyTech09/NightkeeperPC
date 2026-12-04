"""Puntos de restauracion: fechas de WMI, lectura, cual se borra y cual se conserva. No tocan el
sistema: PowerShell, el registro y los permisos se reemplazan con monkeypatch."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from nightkeeper.core import restauracion as r
from nightkeeper.core import sistema

VOL = "\\\\?\\Volume{45671a40-86ff-4d98-ad4c-7378156dbd7d}\\"
OTRO = "\\\\?\\Volume{11111111-2222-3333-4444-555555555555}\\"


def _id(n: int) -> str:
    return "{%08X-0000-0000-0000-000000000000}" % n


def _inst(n: int, dias: int, vol: str = VOL) -> r.Instantanea:
    base = datetime(2026, 12, 4, tzinfo=timezone.utc)
    return r.Instantanea(_id(n), base - timedelta(days=dias), vol)


# ---------------------------------------------------------------- fechas
def test_fecha_wmi_respeta_la_zona():
    f = r.fecha_wmi("20261202052429.291840-000")
    assert f == datetime(2026, 12, 2, 5, 24, 29, 291840, tzinfo=timezone.utc)
    g = r.fecha_wmi("20261202052429.000000-360")      # UTC-6
    assert g.astimezone(timezone.utc) == datetime(2026, 12, 2, 11, 24, 29, tzinfo=timezone.utc)
    assert r.fecha_wmi("") is None and r.fecha_wmi("basura") is None


def test_fecha_utc_y_local():
    assert r.fecha_utc("20261204002246") == datetime(2026, 12, 4, 0, 22, 46, tzinfo=timezone.utc)
    assert r.fecha_utc("") is None
    assert r.fecha_local(None) == "—"


# ---------------------------------------------------------------- interpretar
def test_interpretar_ordena_del_mas_nuevo_y_filtra():
    datos = {
        "volumen": VOL,
        "puntos": [
            {"numero": 63, "fecha": "20261202052429.291840-000", "descripcion": "SDK", "tipo": 0},
            {"numero": 65, "fecha": "20261204002859.814742-000", "descripcion": "drivers", "tipo": 12},
            {"numero": 64, "fecha": "20261204002246.919091-000", "descripcion": "", "tipo": 99},
        ],
        "almacen": [{"volumen": VOL, "usado": 100, "reservado": 200, "maximo": 1000},
                    {"volumen": OTRO, "usado": 5, "reservado": 5, "maximo": 5}],
        "copias": [{"id": _id(1), "fecha": "20261202052439", "volumen": VOL, "cliente": True},
                   {"id": _id(2), "fecha": "20261203000000", "volumen": VOL, "cliente": False}],
    }
    e = r.interpretar(datos)
    assert [p.numero for p in e.puntos] == [65, 64, 63]
    assert e.puntos[1].descripcion == "(sin descripción)" and e.puntos[1].tipo_texto == "Tipo 99"
    assert e.puntos[0].tipo_texto == "Cambio de configuración"
    assert (e.usado, e.reservado, e.maximo) == (100, 200, 1000)       # solo el almacen de C:
    assert [i.id for i in e.instantaneas] == [_id(1)]                  # la no accesible se ignora


def test_interpretar_acepta_objetos_sueltos_y_vacios():
    e = r.interpretar({"volumen": VOL, "puntos": {"numero": 1, "fecha": "", "descripcion": "x", "tipo": 7},
                       "copias": None, "almacen": None, "error_puntos": " sin permiso "})
    assert len(e.puntos) == 1 and e.puntos[0].fecha is None and e.error_puntos == "sin permiso"
    assert r.interpretar({}).puntos == []


# ---------------------------------------------------------------- plan de borrado
def test_plan_borrado_conserva_la_mas_nueva_y_solo_de_c():
    insts = [_inst(1, 5), _inst(2, 0), _inst(3, 2), _inst(4, 9, OTRO)]
    plan = r.plan_borrado(insts, VOL)
    assert {i.id for i in plan} == {_id(1), _id(3)}
    assert _id(2) not in {i.id for i in plan}           # la mas reciente nunca
    assert _id(4) not in {i.id for i in plan}           # otro disco nunca


def test_plan_borrado_vacio_con_una_o_sin_fecha():
    assert r.plan_borrado([_inst(1, 0)], VOL) == []
    sin_fecha = r.Instantanea(_id(9), None, VOL)
    assert r.plan_borrado([_inst(1, 0), _inst(2, 3), sin_fecha], VOL) == []


def test_plan_borrado_ignora_ids_raros():
    raro = r.Instantanea("'; Remove-Item C:\\ -Recurse; '", datetime(2020, 1, 1, tzinfo=timezone.utc), VOL)
    plan = r.plan_borrado([raro, _inst(1, 3), _inst(2, 0)], VOL)
    assert [i.id for i in plan] == [_id(1)]


def test_mismo_volumen_sin_importar_mayusculas_ni_diagonal():
    assert r._mismo_volumen(VOL.upper(), VOL.rstrip("\\"))
    assert not r._mismo_volumen("", VOL)


# ---------------------------------------------------------------- proteccion
def test_protegido_en():
    entrada = "\\\\?\\Volume{45671a40-86ff-4d98-ad4c-7378156dbd7d}\\:(C%3A)"
    assert r.protegido_en([entrada], VOL)
    assert r.protegido_en(["\\\\?\\Volume{aaaaaaaa-0000-0000-0000-000000000000}\\:(C%3A)"], "")
    assert not r.protegido_en(["\\\\?\\Volume{aaaaaaaa-0000-0000-0000-000000000000}\\:(D%3A)"], VOL)
    assert not r.protegido_en([], VOL)


def test_proteccion_desconocida_si_no_se_lee_el_registro(monkeypatch):
    monkeypatch.setattr(r, "_entradas_spp", lambda: None)
    assert r.proteccion(VOL) is None
    monkeypatch.setattr(r, "_entradas_spp", lambda: [])
    assert r.proteccion(VOL) is False


# ---------------------------------------------------------------- leer
def test_leer_con_powershell_simulado(monkeypatch):
    salida = json.dumps({"volumen": VOL, "puntos": [], "almacen": [], "copias": [],
                         "error_puntos": "", "error_espacio": ""})
    monkeypatch.setattr(sistema, "powershell", lambda script, tiempo=None: salida)
    monkeypatch.setattr(r, "proteccion", lambda v: v == VOL)
    e = r.leer()
    assert e.volumen == VOL and e.protegido is True and e.puntos == []


# ---------------------------------------------------------------- textos
def test_textos():
    e = r.Estado(usado=2 * 1024**3, maximo=10 * 1024**3)
    assert r.texto_espacio(e) == "Ocupan 2.0 GB de los 10.0 GB que Windows les deja usar."
    assert "sin tope" in r.texto_espacio(r.Estado(usado=1, maximo=2**63 - 1))
    assert r.texto_espacio(r.Estado(error_espacio="x")).startswith("No se pudo")
    assert r.texto_cantidad(1) == "1 punto" and r.texto_cantidad(3) == "3 puntos"


def _estado_con(n_puntos: int, n_inst: int) -> r.Estado:
    base = datetime(2026, 12, 4, tzinfo=timezone.utc)
    puntos = [r.Punto(100 - i, base - timedelta(days=i), f"P{i}", 12) for i in range(n_puntos)]
    return r.Estado(puntos=puntos, instantaneas=[_inst(i, i) for i in range(n_inst)], volumen=VOL)


def test_confirmacion_dice_cuantos_y_cual_queda():
    t = r.texto_confirmar_borrado(_estado_con(3, 3))
    assert "los 2 puntos" in t and "«P0»" in t and "no se puede deshacer" in t
    t = r.texto_confirmar_borrado(_estado_con(2, 2))
    assert "el punto de restauración viejo" in t
    t = r.texto_confirmar_borrado(_estado_con(2, 4))        # hay instantaneas que no son puntos
    assert "3 instantáneas" in t and "el punto de restauración anterior" in t


# ---------------------------------------------------------------- borrar
def test_borrar_sin_admin_no_hace_nada(monkeypatch):
    monkeypatch.setattr(sistema, "es_admin", lambda: False)
    monkeypatch.setattr(r, "leer", lambda: pytest.fail("no debia leer"))
    with pytest.raises(PermissionError):
        r.borrar_viejos([_id(1)])


def test_borrar_si_la_lista_cambio_no_borra(monkeypatch):
    monkeypatch.setattr(sistema, "es_admin", lambda: True)
    # se creo un punto nuevo: ahora la que se vio como «la mas nueva» tambien entraria al plan
    monkeypatch.setattr(r, "leer", lambda: r.Estado(volumen=VOL,
                                                     instantaneas=[_inst(1, 5), _inst(2, 1), _inst(3, 0)]))
    monkeypatch.setattr(sistema, "powershell", lambda *a, **k: pytest.fail("no debia borrar"))
    with pytest.raises(RuntimeError):
        r.borrar_viejos([_id(1)])


def test_borrar_solo_las_viejas(monkeypatch):
    monkeypatch.setattr(sistema, "es_admin", lambda: True)
    monkeypatch.setattr(r, "leer", lambda: r.Estado(volumen=VOL,
                                                     instantaneas=[_inst(1, 5), _inst(2, 0), _inst(3, 2)]))
    scripts = []
    monkeypatch.setattr(sistema, "powershell", lambda s, tiempo=None: scripts.append(s) or "")
    avisos = []
    borradas, errores = r.borrar_viejos([_id(1).lower(), _id(3)], avisos.append)
    assert (borradas, errores) == (2, [])
    assert len(scripts) == 2 and all("Remove-CimInstance" in s for s in scripts)
    assert not any(_id(2) in s for s in scripts)
    assert len(avisos) == 2


def test_borrar_cuenta_los_errores(monkeypatch):
    monkeypatch.setattr(sistema, "es_admin", lambda: True)
    monkeypatch.setattr(r, "leer", lambda: r.Estado(volumen=VOL,
                                                     instantaneas=[_inst(1, 5), _inst(2, 0), _inst(3, 2)]))

    def ps(s, tiempo=None):
        if _id(1) in s:
            raise sistema.ErrorPowerShell("ocupado")
        return ""
    monkeypatch.setattr(sistema, "powershell", ps)
    borradas, errores = r.borrar_viejos([_id(1), _id(3)])
    assert borradas == 1 and len(errores) == 1 and "ocupado" in errores[0]


# ---------------------------------------------------------------- crear y encender
def test_crear_detecta_el_limite_de_24_horas(monkeypatch):
    numeros = iter([65, 65])
    monkeypatch.setattr(r, "_ultimo_numero", lambda: next(numeros))
    monkeypatch.setattr(sistema, "crear_punto_restauracion", lambda d: (True, "ok"))
    ok, msg = r.crear_ahora()
    assert ok and "24 horas" in msg


def test_crear_nuevo_y_fallo(monkeypatch):
    numeros = iter([65, 66])
    monkeypatch.setattr(r, "_ultimo_numero", lambda: next(numeros))
    monkeypatch.setattr(sistema, "crear_punto_restauracion", lambda d: (True, "ok"))
    assert r.crear_ahora() == (True, "Listo: se creó un punto de restauración nuevo.")
    monkeypatch.setattr(r, "_ultimo_numero", lambda: 1)
    monkeypatch.setattr(sistema, "crear_punto_restauracion", lambda d: (False, "apagada"))
    assert r.crear_ahora() == (False, "apagada")


def test_activar_proteccion_usa_la_unidad_de_windows(monkeypatch):
    scripts = []
    monkeypatch.setenv("SystemDrive", "C:")
    monkeypatch.setattr(sistema, "powershell", lambda s, tiempo=None: scripts.append(s) or "")
    ok, msg = r.activar_proteccion()
    assert ok and scripts == ["Enable-ComputerRestore -Drive 'C:\\'"]
