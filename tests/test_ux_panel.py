"""Panel y Limpieza tras el informe UX: tarjeta «Revisión de tu PC», «Limpiar y liberar memoria»,
pendientes, Windows Update en pausa, fichas Protección y Automático, y el diálogo del mantenimiento
automático. Nada toca el sistema: la tarea programada y las políticas se sustituyen."""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from types import SimpleNamespace as N

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

AHORA = datetime(2026, 12, 10, 12, 0)


@pytest.fixture
def app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def datos(monkeypatch, tmp_path):
    """Carpeta de datos vacía y sin tarea programada real."""
    from nightkeeper.core import programada, sistema
    monkeypatch.setattr(sistema, "carpeta_datos", lambda: tmp_path)
    monkeypatch.setattr(programada, "frecuencia", lambda: "semanal")
    monkeypatch.setattr(programada, "programar", lambda frec: pytest.fail("no debe programar"))
    return tmp_path


def _d(basura=0, ram=40, inicio=3, restos=0, drivers=0):
    return {"basura": {"x": N(bytes=basura, elementos=1)}, "ram": N(porcentaje=ram, en_uso=4 * 1024 ** 3,
                                                                 total=16 * 1024 ** 3),
            "inicio": inicio, "restos": restos, "drivers": drivers, "cats": [], "dispositivos": 50,
            "espacio": None}


# ---------------------------------------------------------------- funciones puras
def test_puntuacion_explica_cada_resta():
    from nightkeeper.gui.pagina_panel import ayuda_puntuacion, puntuacion
    puntos, lineas = puntuacion(_d(basura=int(1.2 * 1024 ** 3), ram=76, inicio=7, restos=1, drivers=1))
    assert puntos == 100 - 11 - 8 - 6 - 2 - 10          # int(1,2 GB x 10) = 11, igual que antes
    assert lineas[0].startswith("−11 por 1,2 GB")
    texto = ayuda_puntuacion(puntos, lineas)
    assert "0 a 100" in texto and f"Resultado: {puntos}." in texto
    assert puntuacion(_d())[1] == []


def test_pendientes_y_su_texto():
    from nightkeeper.gui.pagina_panel import pendientes, texto_pendientes
    lista = pendientes(_d(inicio=11, restos=4, drivers=2))
    assert [c for c, *_ in lista] == ["drivers", "inicio", "restos"]
    assert pendientes(_d(inicio=8)) == []
    assert texto_pendientes(3, True) == "Quedan 3 cosas por revisar"
    assert texto_pendientes(1, True) == "Queda 1 cosa por revisar"
    assert "por revisar a mano" in texto_pendientes(2, False)


def test_aviso_de_pausa_solo_si_es_anormal():
    from nightkeeper.gui.pagina_panel import aviso_pausa
    assert aviso_pausa(None, "", AHORA) == ""
    assert aviso_pausa(AHORA + timedelta(days=7), "todas", AHORA) == ""      # pausa normal de Configuración
    t = aviso_pausa(datetime(2077, 1, 1), "todas", AHORA)
    assert t.startswith("Windows Update está en pausa hasta 2077") and "seguridad" in t
    assert "mensuales" in aviso_pausa(AHORA + timedelta(days=90), "calidad", AHORA)


def test_pausa_de_windows_update_reutiliza_equipo(monkeypatch):
    from nightkeeper.core import equipo
    from nightkeeper.gui import pagina_panel
    vistos = {}

    def pausa(ux, ahora):
        vistos.update(ux)
        return None, "", None
    monkeypatch.setattr(equipo, "pausa", pausa)
    assert pagina_panel.pausa_windows_update(AHORA) == (None, "")


def test_texto_proteccion():
    from nightkeeper.gui.pagina_panel import texto_proteccion
    v, c, n = texto_proteccion(AHORA - timedelta(days=5), True, "", [], 2, AHORA)
    assert (v, n) == ("Hace 5 días", "bien") and c == "Punto de restauración · Discos sanos"
    assert texto_proteccion(AHORA - timedelta(days=60), True, "", [], 2, AHORA)[2] == "ojo"
    assert texto_proteccion(None, False, "", [], 1, AHORA)[:1] == ("Apagada",)
    v, c, n = texto_proteccion(AHORA, True, "", ["Disco X"], 1, AHORA)
    assert n == "mal" and "falla" in c
    assert texto_proteccion(None, None, "acceso denegado", None, None, AHORA)[0] == "Sin datos"


def test_texto_automatico():
    from nightkeeper.gui.pagina_panel import texto_automatico
    assert texto_automatico("", False, None)[0] == "Apagado"
    v, c, n = texto_automatico("semanal", True, {"inicio": "2026-12-06T12:00:00", "liberado": 1024 ** 3})
    assert v == "Cada domingo" and c.startswith("Limpia y actualiza · Último: 6 dic") and "1,0 GB" in c
    assert texto_automatico("diaria", False, None)[1] == "Limpia · Aún no se ha hecho"
    assert texto_automatico("mensual", False, {"inicio": "2026-12-01T12:00:00"}, 2)[2] == "ojo"


def test_revision_guardada(datos):
    from nightkeeper.gui import pagina_panel as pp
    assert pp.texto_revision(None) == (pp.INVITACION, "")
    pp.guardar_revision(int(2.1 * 1024 ** 3), 80, _d())
    rev = pp.leer_revision()
    assert rev["puntos"] == 80
    valor, texto = pp.texto_revision(rev)
    assert valor == "2,1 GB" and texto.startswith("Último análisis: hoy")
    assert pp.texto_revision({"fecha": "2026-12-07T10:00:00", "basura": 0}, AHORA) == \
        ("Sin basura", "Último análisis: hace 3 días")


def test_linea_veredicto_lleva_punto_de_color():
    from nightkeeper.gui import tema
    from nightkeeper.gui.pagina_panel import linea_veredicto
    assert linea_veredicto("Bien", "bien") == f"<span style='color:{tema.VERDE};'>●</span>&nbsp;Bien"
    assert linea_veredicto("a < b") == "a &lt; b"


# ---------------------------------------------------------------- el Panel
def test_panel_primer_uso(app, datos):
    from nightkeeper.gui import pagina_panel as pp
    p = pp.PaginaPanel()
    assert not hasattr(p, "b_historial") and not hasattr(p, "f_restos")
    assert [f.titulo for f in p.chicas] == ["Espacio libre", "Actualizaciones", "Memoria en uso",
                                            "Al iniciar Windows", "Protección", "Drivers", "Automático",
                                            "Liberado"]
    assert p.cifra.valor.text() == pp.INVITACION            # nada de «Sin analizar» gigante
    assert p.f_drivers.valor.text() == "Sin revisar"         # nada de «—»
    assert p.b_arreglar.text() == "Limpiar y liberar memoria"
    assert p.f_liberado.valor.text() == "0 B"
    p.deleteLater()


def test_panel_muestra_la_ultima_revision(app, datos):
    from nightkeeper.gui import pagina_panel as pp
    pp.guardar_revision(int(2.1 * 1024 ** 3), 80, _d())
    p = pp.PaginaPanel()
    assert p.cifra.valor.text() == "2,1 GB"
    assert "Último análisis" in p.cifra.texto.text()
    p.deleteLater()


def test_panel_windows_update_en_pausa(app, datos):
    from nightkeeper.gui import pagina_panel as pp
    p = pp.PaginaPanel()
    p.poner_windows_update(datetime(2077, 1, 1), "todas")
    assert not p.fila_wu.isHidden() and "2077" in p.aviso_wu.text()
    assert "Windows Update en pausa" in p.f_actualizar.detalle.text()
    destinos = []
    p.ir_a.connect(destinos.append)
    p.b_wu.click()
    assert destinos == ["Mi equipo"]
    p.poner_windows_update(None)
    assert p.fila_wu.isHidden() and "activo" in p.f_actualizar.detalle.text()
    p.poner_actualizaciones(3, "10:15")
    assert p.f_actualizar.valor.text() == "3 pendientes"
    p.deleteLater()


def test_panel_resultado_y_pendientes(app, datos):
    from nightkeeper.gui import pagina_panel as pp
    p = pp.PaginaPanel()
    p._limpio = True
    p._resultado(_d(basura=10 * 1024 ** 2, inicio=11, restos=4, drivers=2))
    assert not p.zona_pendientes.isHidden()
    assert p.l_pendientes.text() == "Quedan 3 cosas por revisar:"
    assert p.enlaces["inicio"].text() == "Arranque (11)" and not p.enlaces["restos"].isHidden()
    assert "−" in p.medidor.toolTip()
    assert pp.leer_revision()["drivers"] == 2
    destinos = []
    p.ir_a.connect(destinos.append)
    p.enlaces["drivers"].click()
    assert destinos == ["Drivers"]
    assert "Bien" not in p.f_drivers.detalle.text() and "con fallas" in p.f_drivers.valor.text()
    p.deleteLater()


def test_panel_proteccion_y_automatico(app, datos, monkeypatch):
    from nightkeeper.core import actualizador
    from nightkeeper.gui import pagina_panel as pp
    monkeypatch.setattr(actualizador, "politicas", lambda: {"automatico": True})
    p = pp.PaginaPanel()
    p._poner_proteccion({"punto": datetime.now() - timedelta(days=5), "protegido": True, "error": "",
                         "alertas": [], "discos": 2})
    assert p.f_proteccion.valor.text() == "Hace 5 días"
    assert "Discos sanos" in p.f_proteccion.detalle.text()
    p._poner_auto("semanal")
    assert p.f_auto.valor.text() == "Cada domingo"
    assert "Limpia y actualiza" in p.f_auto.detalle.text()
    assert "actualiza programas" in p.f_auto.toolTip()
    p.deleteLater()


# ---------------------------------------------------------------- Limpieza
def test_limpieza_sin_tarjeta_automatica(app, datos, monkeypatch):
    from nightkeeper.core import limpieza
    monkeypatch.setattr(limpieza, "todas", lambda: [])
    from nightkeeper.gui import pagina_limpieza as pl
    p = pl.PaginaLimpieza()
    assert not hasattr(p, "tarjeta_auto") and not hasattr(p, "c_auto")
    p.fase = "listo"
    p._heroe()
    assert p.cifra.valor.text() == pl.ANTES_DE_ANALIZAR            # nada de «Sin analizar»
    p._frecuencia_leida("semanal")
    assert p.l_auto.text() == "Automático: cada domingo ·" and p.b_auto.text() == "Cambiar"
    assert p.b_auto.isEnabled()
    p.deleteLater()


def test_limpieza_textos():
    from nightkeeper.gui import pagina_limpieza as pl
    assert pl.texto_automatico(None) == "Automático: …"
    assert pl.texto_automatico("") == "Automático: apagado"
    assert pl.texto_ultima_limpieza(2, "2026-12-08 21:48", 1024 ** 3).startswith("Última limpieza: 8 dic")
    assert "Nada se borra" in pl.texto_ultima_limpieza(0, "", 0)


# ---------------------------------------------------------------- diálogo del mantenimiento automático
def test_dialogo_automatico_muestra_casillas(app, datos):
    from nightkeeper.gui.dialogos import DialogoAutomatico
    d = DialogoAutomatico(None, "semanal", actualiza=True)
    assert d.frecuencia() == "semanal" and d.actualiza()
    assert d.c_limpiar.isChecked() and not d.c_limpiar.isEnabled()
    assert d.c_discos.isChecked()
    d.c_frec.setCurrentIndex(d.c_frec.findData(""))
    assert not d.c_actualizar.isEnabled() and "no hará nada" in d.nota.text()
    d.deleteLater()


def test_aplicar_automatico_programa_en_otro_hilo(app, datos, monkeypatch):
    from PySide6.QtCore import QThreadPool
    from nightkeeper.core import actualizador, programada
    from nightkeeper.gui import dialogos
    pol = {"automatico": False}
    guardadas, programadas, avisos, fin = [], [], [], []
    monkeypatch.setattr(actualizador, "politicas", lambda: dict(pol))
    monkeypatch.setattr(actualizador, "guardar_politicas", guardadas.append)
    monkeypatch.setattr(programada, "programar", lambda frec: programadas.append(frec) or "listo")
    dialogos.aviso_automatico.cambiado.connect(avisos.append)
    try:
        assert dialogos.aplicar_automatico("semanal", "diaria", True, fin.append) is True
        QThreadPool.globalInstance().waitForDone(5000)
        for _ in range(20):
            app.processEvents()
        assert programadas == ["diaria"] and fin == ["listo"] and avisos == ["diaria"]
        assert guardadas == [{"automatico": True}]
        # misma frecuencia: no se toca la tarea
        assert dialogos.aplicar_automatico("diaria", "diaria", True) is False
        assert programadas == ["diaria"]
    finally:
        dialogos.aviso_automatico.cambiado.disconnect(avisos.append)
