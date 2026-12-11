"""Pruebas de core/equipo.py: logica pura, sin tocar Windows (PowerShell se sustituye)."""
from datetime import datetime

import pytest

from nightkeeper.core import equipo, sistema

AHORA = datetime(2026, 12, 4, 7, 0, 0)

# Lo que devolvio SCRIPT_FICHA en una PC real (recortado), mas una bateria de prueba
DATOS = {
    "Os": {"N": "Microsoft Windows 11 Pro", "V": "10.0.26200", "A": "64-bit", "Ar": "2026-12-02T22:45:30",
           "T": 68641968128, "L": 56961871872},
    "Cv": {"D": "25H2", "U": "8655", "B": "26200", "R": "2009"},
    "Cs": {"F": "Micro-Star International Co., Ltd.", "M": "MS-7C95", "P": 1, "T": 68641968128},
    "Cpu": [{"N": "AMD Ryzen 7 3700X 8-Core Processor   ", "C": 8, "H": 16, "M": 3600}],
    "Ram": [{"C": 17179869184, "V": 2667, "T": 26, "S": "DIMM 0", "F": "Hynix"}] * 2,
    "Ranuras": 4,
    "Gpu": {"N": "NVIDIA GeForce GTX 1650", "D": "32.0.16.2140", "F": "2026-11-20T18:00:00"},
    "Placa": "Micro-Star International Co., Ltd. B550M PRO-VDH WIFI (MS-7C95)",
    "Bios": {"F": "American Megatrends International, LLC.", "V": "2.C0", "D": "2022-08-04T19:00:00"},
    "Discos": [{"N": "ST1000DM010-2EP102", "M": "HDD", "B": "SATA", "T": 1000204886016, "S": "Healthy"},
               {"N": "MTFDKBA512QFM", "M": "Unspecified", "B": "NVMe", "T": 512110190592, "S": "Warning"}],
    "Bat": {"N": "DELL 1", "P": 76, "D": 47520, "C": 33100, "Y": 412, "O": "powercfg"},
    "Wu": {"R": True, "PE": "2077-01-01T10:38:56Z", "PQ": "", "PF": "", "NA": 0, "S": "Manual",
           "UI": "2026-12-03T21:44:56", "UB": "2026-12-04T06:39:19",
           "Pend": {"T": "Security Intelligence Update for Microsoft Defender Antivirus - KB2267602",
                    "K": "2267602", "C": "Definition Updates|Microsoft Defender Antivirus",
                    "B": 1553800400, "S": "", "D": False}},
}


def test_interpretar_pc_real():
    f = equipo.interpretar(DATOS, AHORA)
    assert f.windows == "Windows 11 Pro"
    assert f.version == "25H2" and f.build == "26200.8655"
    assert f.cpu == "AMD Ryzen 7 3700X 8-Core Processor" and f.nucleos == 8 and f.hilos == 16
    assert f.ram_total == 2 * 17179869184
    assert len(f.graficas) == 1 and f.graficas[0].fecha_driver == "2026-11-20"   # un objeto solo, no lista
    assert [d.tipo for d in f.discos] == ["HDD", "SSD"]      # NVMe sin MediaType cuenta como SSD
    assert f.bateria.salud == 70 and f.bateria.ciclos == 412
    assert f.wu.reinicio and f.wu.pausa_de == "todas" and f.wu.pausa_hasta.year == 2077
    assert len(f.pendientes) == 1 and f.pendientes[0].categoria == "Antivirus"
    assert f.encendido_desde == datetime(2026, 12, 2, 22, 45, 30)


def test_interpretar_vacio_no_truena():
    f = equipo.interpretar({}, AHORA)
    assert f.windows == "" and f.discos == [] and f.bateria is None
    assert f.pendientes is None      # sin «Pend»: no se pudo leer, distinto de «0 pendientes»
    assert "Ficha del equipo" in equipo.ficha_texto(f)


def test_pendientes_vacios_son_lista():
    f = equipo.interpretar({"Wu": {"Pend": []}}, AHORA)
    assert f.pendientes == []


def test_textos_de_la_ficha():
    f = equipo.interpretar(DATOS, AHORA)
    assert equipo.texto_ram(f) == "32 GB DDR4 a 2667 MT/s · 2 × 16 GB, 4 ranuras (2 libres)"
    assert equipo.texto_cpu(f).endswith("8 núcleos, 16 hilos, 3.6 GHz")
    assert equipo.texto_disco(f.discos[0]) == "ST1000DM010-2EP102 · 1 TB HDD SATA"
    assert "estado: advertencia" in equipo.texto_disco(f.discos[1])
    t = equipo.ficha_texto(f)
    for trozo in ("Windows 11 Pro 25H2 (compilación 26200.8655)", "Disco 2:", "Batería: 70 %",
                  "reinicio pendiente: sí", "pendientes: 1", "Encendida: 1 d 8 h"):
        assert trozo in t


@pytest.mark.parametrize("diseno,completa,esperado", [
    (50000, 40000, 80), (50000, 52000, 100), (0, 40000, None), (50000, 0, None), ("x", 1, None)])
def test_salud_bateria(diseno, completa, esperado):
    assert equipo.salud_bateria(diseno, completa) == esperado


@pytest.mark.parametrize("salud,nivel", [(100, "bien"), (80, "bien"), (79, "gastada"), (50, "gastada"),
                                         (49, "cambiar"), (None, "")])
def test_nivel_bateria(salud, nivel):
    assert equipo.nivel_bateria(salud) == nivel


def test_bateria_wmi_con_cero_ciclos_es_desconocido():
    d = {"Bat": {"D": 100, "C": 90, "Y": 0, "O": "wmi"}}
    assert equipo.interpretar(d, AHORA).bateria.ciclos is None


@pytest.mark.parametrize("media,bus,tipo", [("SSD", "", "SSD"), ("4", "", "SSD"), ("HDD", "SATA", "HDD"),
                                            ("3", "", "HDD"), ("Unspecified", "NVMe", "SSD"),
                                            ("0", "17", "SSD"), ("Unspecified", "USB", "")])
def test_tipo_disco(media, bus, tipo):
    assert equipo.tipo_disco(media, bus) == tipo


def test_pausa_vencida_no_cuenta_y_gana_la_mas_larga():
    assert equipo.pausa({"PE": "2026-01-01T00:00:00Z"}, AHORA) == (None, "", None)
    hasta, de, solo_f = equipo.pausa({"PE": "2026-12-10T00:00:00", "PQ": "2026-12-20T00:00:00"}, AHORA)
    assert (hasta, de, solo_f) == (datetime(2026, 12, 20), "calidad", None)
    hasta, de, solo_f = equipo.pausa({"PF": "2027-06-01T00:00:00"}, AHORA)
    assert hasta is None and solo_f == datetime(2027, 6, 1)


def test_texto_pausa():
    assert equipo.texto_pausa(None, AHORA) == "No"
    assert equipo.texto_pausa(datetime(2026, 12, 20), AHORA) == "Sí, hasta el 20 dic"
    assert equipo.texto_pausa(datetime(2027, 1, 3), AHORA) == "Sí, hasta el 3 ene 2027"
    assert equipo.texto_pausa(datetime(2077, 1, 1), AHORA) == "Sí, sin fecha de fin (hasta 2077)"


def test_avisos_wu():
    w = equipo.EstadoWU()
    assert equipo.avisos_wu(w, AHORA) == []
    w = equipo.EstadoWU(reinicio=True, pausa_hasta=datetime(2077, 1, 1), pausa_de="todas",
                        politica_apagado=True, servicio="Disabled")
    textos = " ".join(t for _, t in equipo.avisos_wu(w, AHORA))
    assert "reinicio" in textos and "2077" in textos and "NoAutoUpdate" in textos and "desactivado" in textos
    viejo = equipo.EstadoWU(ultima_instalacion=datetime(2026, 6, 1))
    assert any("última actualización" in t for _, t in equipo.avisos_wu(viejo, AHORA))
    corta = equipo.EstadoWU(pausa_hasta=datetime(2026, 12, 20), pausa_de="calidad")
    assert equipo.avisos_wu(corta, AHORA)[0][0] == "info"


def test_fechas_y_tiempos():
    assert equipo.fecha("") is None and equipo.fecha("basura") is None
    assert equipo.fecha("2026-12-04T06:39:19") == datetime(2026, 12, 4, 6, 39, 19)
    assert equipo.fecha("2026-12-04T06:39:19Z").tzinfo is None      # se pasa a hora local
    assert equipo.tiempo_encendido(datetime(2026, 12, 4, 6, 52), AHORA) == "8 min"
    assert equipo.tiempo_encendido(datetime(2026, 12, 4, 1, 30), AHORA) == "5 h 30 min"
    assert equipo.tiempo_encendido(datetime(2026, 11, 30, 3, 0), AHORA) == "4 d 4 h"
    assert equipo.hace(datetime(2026, 12, 4), AHORA) == "hoy"
    assert equipo.hace(datetime(2026, 12, 3), AHORA) == "ayer"
    assert equipo.hace(datetime(2026, 11, 24), AHORA) == "hace 10 días"
    assert equipo.hace(datetime(2026, 6, 4), AHORA) == "hace 6 meses"
    assert equipo.fecha_corta(datetime(2026, 1, 5), AHORA) == "5 ene"
    assert equipo.fecha_corta(datetime(2025, 1, 5), AHORA) == "5 ene 2025"
    assert equipo.fecha_corta(datetime(2026, 12, 3, 23, 0), AHORA) == "ayer"
    assert equipo.fecha_absoluta(datetime(2026, 1, 5)) == "5 ene 2026"


def test_tamanos():
    assert equipo.tamano_ram(17179869184) == "16 GB"
    assert equipo.tamano_ram(68641968128) == "64 GB"
    assert equipo.tamano_disco(1000204886016) == "1 TB"
    assert equipo.tamano_disco(512110190592) == "512 GB"
    assert equipo.tamano_disco(2000398934016) == "2 TB"


def test_categoria():
    assert equipo.categoria("Security Updates|Windows 11") == "Seguridad"
    assert equipo.categoria("Windows 11|Update Rollups") == "Acumulativa"
    assert equipo.categoria("") == "Actualización"


def test_leer_ficha_usa_una_sola_llamada(monkeypatch):
    llamadas = []

    def falso(script, tiempo=None):
        llamadas.append(script)
        return [DATOS]
    monkeypatch.setattr(sistema, "powershell_json", falso)
    f = equipo.leer_ficha()
    assert len(llamadas) == 1 and f.windows == "Windows 11 Pro"


def test_leer_ficha_error_legible(monkeypatch):
    def mal(script, tiempo=None):
        raise sistema.ErrorPowerShell("acceso denegado")
    monkeypatch.setattr(sistema, "powershell_json", mal)
    with pytest.raises(RuntimeError, match="No se pudieron leer"):
        equipo.leer_ficha()


def test_buscar_pendientes(monkeypatch):
    monkeypatch.setattr(sistema, "powershell_json", lambda s, tiempo=None: [
        {"T": "2026-12 Actualización acumulativa (KB5099999)", "K": "5099999", "C": "Security Updates",
         "B": 900, "S": "Critical", "D": True}])
    avisos = []
    lista = equipo.buscar_pendientes(avisos.append)
    assert avisos and lista[0].categoria == "Seguridad" and lista[0].severidad == "crítica"
    assert lista[0].descargada


def test_scripts_solo_leen():
    """Nada de pausar, instalar, borrar ni escribir el registro (el unico archivo es el temporal
    del informe de bateria, que se borra)."""
    for s in (equipo.SCRIPT_FICHA, equipo.SCRIPT_PENDIENTES):
        bajo = s.lower()
        for prohibido in ("set-itemproperty", "new-itemproperty", "remove-itemproperty", "reg add",
                          "reg delete", ".install(", ".download(", "createupdateinstaller",
                          "createupdatedownloader", "set-service", "stop-service", "pauseupdates("):
            assert prohibido not in bajo, prohibido
    assert "remove-item -literalpath $tmp" in equipo.SCRIPT_FICHA.lower()
