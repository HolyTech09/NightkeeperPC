"""Paleta verde azulado en modo claro y oscuro: tokens, hoja de estilo, contraste, preferencia
guardada y cambio en caliente (sin tocar el sistema)."""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

RAIZ = Path(__file__).resolve().parents[1]
INDIGO_VIEJO = ("#4F5BD5", "#3B45A8", "#333C93", "#E8ECFF", "#DCE2FF", "#E4E6F6", "#8C91B5")
CALIDOS_VIEJOS = ("#F6F5F2", "#FAF9F7", "#F1EFEB", "#EEECE8", "#E2DFD9", "#CFCBC4", "#1F2328",
                  "#6B7075", "#454A50", "#A4A8AC", "#E9E7E3", "#ECEAE6", "#F8F7F5", "#C9C5BE",
                  "#D6D3CD", "#BDB9B2", "#F3F2EF", "#FCF9F8")


def _lum(color: str) -> float:
    c = color.lstrip("#")
    def canal(v: int) -> float:
        s = v / 255
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4
    r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * canal(r) + 0.7152 * canal(g) + 0.0722 * canal(b)


def contraste(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.fixture
def tema_claro():
    """Cada prueba deja el modulo en claro, como lo esperan las demas pruebas."""
    from nightkeeper.gui import tema
    yield tema
    tema.usar("claro")


@pytest.fixture
def app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_usar_cambia_los_tokens(tema_claro):
    tema = tema_claro
    tema.usar("oscuro")
    assert tema.MODO == "oscuro" and tema.oscuro()
    assert (tema.FONDO, tema.SUPERFICIE, tema.TEXTO, tema.ACENTO) == ("#0F1416", "#182024", "#E6ECEE", "#3CC1C9")
    assert tema.ACENTO_TINTE == "#12363A" and tema.SOBRE_ACENTO == "#0B1F22"
    assert tema.VERDE == tema.OK_TEXTO and tema.TENUE == tema.SECUNDARIO     # alias al dia
    assert tema.SECCIONES["drivers"] == tema.LILA == tema.OSCURO["LILA"]
    assert tema.SOMBRA_FUERZA == 0 and tema.TARJETA_BORDE
    tema.usar("claro")
    assert (tema.FONDO, tema.SUPERFICIE, tema.TEXTO, tema.ACENTO) == ("#F3F6F6", "#FFFFFF", "#172024", "#0E7C86")
    assert tema.ACENTO_TINTE == "#DDF1F2" and tema.SOBRE_ACENTO == "#FFFFFF"
    assert tema.SECCIONES["drivers"] == tema.CLARO["LILA"]
    tema.usar("cualquiera")
    assert tema.MODO == "claro"


def test_los_dos_modos_tienen_los_mismos_tokens(tema_claro):
    assert set(tema_claro.CLARO) == set(tema_claro.OSCURO)


def test_mapa_de_colores_al_cambiar(tema_claro):
    tema = tema_claro
    mapa = tema.usar("oscuro")
    assert mapa["#FFFFFF"] == "#182024"          # blanco = tarjeta (no letra sobre el acento)
    assert mapa["#0E7C86"] == "#3CC1C9"
    assert mapa["#172024"] == "#E6ECEE"          # tinta (no la sombra)
    vuelta = tema.usar("claro")
    assert vuelta["#182024"] == "#FFFFFF" and vuelta["#3CC1C9"] == "#0E7C86"


@pytest.mark.parametrize("modo", ["claro", "oscuro"])
def test_la_hoja_sale_solo_de_tokens(tema_claro, app, modo):
    tema = tema_claro
    tema.usar(modo)
    hoja = tema._qss("Segoe UI", "Segoe UI") + tema._qss_foco()
    usados = {h.upper() for h in re.findall(r"#[0-9A-Fa-f]{6}(?![0-9A-Za-z_])", hoja)}
    for viejo in INDIGO_VIEJO + CALIDOS_VIEJOS:
        assert viejo not in usados, viejo
    tokens = {v.upper() for v in tema.colores().values() if v}
    assert usados <= tokens, usados - tokens


def test_sin_indigo_en_el_codigo_ni_en_los_svg_de_la_ui():
    archivos = list((RAIZ / "nightkeeper").rglob("*.py")) + [
        p for p in (RAIZ / "recursos").glob("*.svg") if p.name not in ("nightkeeper.svg", "nightkeeper_chico.svg")]
    for p in archivos:
        texto = p.read_text(encoding="utf-8").upper()
        for viejo in INDIGO_VIEJO:
            assert viejo not in texto, f"{p.name}: {viejo}"


@pytest.mark.parametrize("modo", ["claro", "oscuro"])
def test_contraste_aa(tema_claro, modo):
    t = tema_claro.MODOS[modo]
    for letra in ("TEXTO", "SECUNDARIO", "SUAVE"):
        for fondo in ("FONDO", "SUPERFICIE", "SUPERFICIE_SUAVE"):
            assert contraste(t[letra], t[fondo]) >= 4.5, (modo, letra, fondo)
    assert contraste(t["SOBRE_ACENTO"], t["ACENTO"]) >= 4.5
    assert contraste(t["SOBRE_ACENTO"], t["ACENTO_HOVER"]) >= 4.5
    assert contraste(t["SOBRE_ACENTO"], t["ACENTO_PULSADO"]) >= 4.5
    assert contraste(t["ACENTO_HOVER"], t["ACENTO_TINTE"]) >= 4.5      # chips y pastillas marcadas
    assert contraste(t["ACENTO"], t["SUPERFICIE"]) >= 4.5               # enlaces y botones fantasma
    assert contraste(t["TOOLTIP_TEXTO"], t["TOOLTIP_FONDO"]) >= 4.5
    for estado in ("OK", "AVISO", "ERROR"):
        texto = t[f"{estado}_TEXTO"]
        assert contraste(texto, t[f"{estado}_TINTE"]) >= 4.5, (modo, estado)
        assert contraste(texto, t["SUPERFICIE"]) >= 4.5, (modo, estado)
    for nombre in ("MAR", "MENTA", "MIEL", "LILA", "ROSA"):
        tinte, trazo = t[nombre]
        assert trazo.upper() != t["ACENTO"].upper()
        assert contraste(trazo, tinte) >= 3, (modo, nombre)         # icono (no texto): 3:1


def test_el_blanco_no_sirve_sobre_el_acento_oscuro(tema_claro):
    """Por eso SOBRE_ACENTO en oscuro es una tinta oscura."""
    assert contraste("#FFFFFF", tema_claro.OSCURO["ACENTO"]) < 4.5
    assert tema_claro.OSCURO["SOBRE_ACENTO"] != "#FFFFFF"


def test_la_preferencia_se_guarda_y_se_lee(monkeypatch, tmp_path):
    from nightkeeper.core import configuracion, sistema
    monkeypatch.setattr(sistema, "carpeta_datos", lambda: tmp_path)
    assert configuracion.modo_tema() == "auto"              # por defecto
    configuracion.guardar_modo_tema("oscuro")
    assert configuracion.modo_tema() == "oscuro"
    configuracion.guardar_modo_tema("claro")
    assert configuracion.modo_tema() == "claro"
    configuracion.guardar_modo_tema("morado")                # invalido: auto
    assert configuracion.modo_tema() == "auto"
    (tmp_path / "preferencias.json").write_text("{roto", encoding="utf-8")
    assert configuracion.modo_tema() == "auto"
    configuracion.guardar_preferencia("otra", 1)
    configuracion.guardar_modo_tema("oscuro")
    assert configuracion.preferencias() == {"otra": 1, "tema": "oscuro"}


def test_resolver_y_windows(monkeypatch, app):
    from nightkeeper.gui import modo
    assert modo.resolver("claro") == "claro" and modo.resolver("oscuro") == "oscuro"
    monkeypatch.setattr(modo, "windows_oscuro", lambda: True)
    assert modo.resolver("auto") == "oscuro"
    monkeypatch.setattr(modo, "windows_oscuro", lambda: False)
    assert modo.resolver("auto") == "claro"
    assert modo.siguiente("auto") == "claro" and modo.siguiente("oscuro") == "auto"


def test_windows_oscuro_no_truena(app):
    from nightkeeper.gui import modo
    assert modo.windows_oscuro() in (True, False)


def test_cambio_en_caliente_recolorea(tema_claro, app, monkeypatch, tmp_path):
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QLabel, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget
    from nightkeeper.core import sistema
    from nightkeeper.gui import comunes, efectos, modo
    tema = tema_claro
    monkeypatch.setattr(sistema, "carpeta_datos", lambda: tmp_path)
    modo.iniciar(app, "claro")
    raiz = QWidget()
    capa = QVBoxLayout(raiz)
    b = QPushButton("x")
    b.setIcon(efectos.icono("carpeta", tema.SECUNDARIO, 16))
    l = QLabel("y")
    l.setStyleSheet(f"color: {tema.OK_TEXTO}; background: {tema.ACENTO_TINTE};")
    m = QLabel()
    efectos.poner_imagen(m, efectos.mosaico("drivers"))
    t = QTableWidget(1, 1)
    it = QTableWidgetItem("z")
    it.setForeground(QColor(tema.SECUNDARIO))
    t.setItem(0, 0, it)
    tarjeta = comunes.Tarjeta(tinte=tema.ACENTO_TINTE)
    med = efectos.Medidor()
    for w in (b, l, m, t, tarjeta, med):
        capa.addWidget(w)
    llamado = []

    class Oyente:
        def avisame(self):
            llamado.append(tema.MODO)
    oyente = Oyente()
    tema.al_cambiar(oyente.avisame)
    assert efectos.rehacer(b.icon(), {}) is not None         # se sabe como rehacerlos
    icono_antes, pix_antes = b.icon().cacheKey(), m.property("nkReceta")
    assert pix_antes

    assert modo.poner("oscuro") == "oscuro"
    from nightkeeper.core import configuracion
    assert configuracion.modo_tema() == "oscuro"
    assert tema.MODO == "oscuro"
    assert l.styleSheet() == f"color: {tema.OK_TEXTO}; background: {tema.ACENTO_TINTE};"
    assert b.icon().cacheKey() != icono_antes
    assert m.property("nkReceta") and m.property("nkReceta") != pix_antes      # mosaico rehecho
    assert t.item(0, 0).foreground().color().name().upper() == tema.SECUNDARIO.upper()
    assert tarjeta.tinte == tema.ACENTO_TINTE
    assert med.colores == (tema.ACENTO, tema.ACENTO_HOVER)
    assert app.palette().window().color().name().upper() == tema.FONDO
    assert tema.FONDO in app.styleSheet() or tema.SUPERFICIE in app.styleSheet()
    assert llamado == ["oscuro"]
    modo.poner("claro", guardar=False)
    assert l.styleSheet() == f"color: {tema.OK_TEXTO}; background: {tema.ACENTO_TINTE};"
    assert llamado == ["oscuro", "claro"]
    raiz.deleteLater()
    app.processEvents()


def test_cambio_en_caliente_texto_enriquecido_y_acciones(tema_claro, app):
    """Los colores en linea de un QLabel con HTML (los puntos de aviso de Mi equipo, las pastillas
    del panel) y los iconos de acciones (la lupa dentro del buscador) tambien cambian de modo."""
    from PySide6.QtWidgets import QLabel, QLineEdit, QVBoxLayout, QWidget
    from nightkeeper.gui import efectos, modo
    tema = tema_claro
    modo.iniciar(app, "claro")
    raiz = QWidget()
    capa = QVBoxLayout(raiz)
    l = QLabel(f"<span style='color:{tema.AVISO}'>●</span>&nbsp; Aviso")
    campo = QLineEdit()
    accion = campo.addAction(efectos.icono("lupa", tema.SECUNDARIO, 16), QLineEdit.LeadingPosition)
    capa.addWidget(l)
    capa.addWidget(campo)
    antes = accion.icon().cacheKey()
    modo.poner("oscuro", guardar=False)
    assert tema.OSCURO["AVISO"] in l.text() and tema.CLARO["AVISO"] not in l.text()
    assert accion.icon().cacheKey() != antes
    modo.poner("claro", guardar=False)
    assert tema.CLARO["AVISO"] in l.text()
    raiz.deleteLater()
    app.processEvents()


def test_cambio_en_caliente_no_le_cambia_la_letra(tema_claro, app):
    """Repulir con la hoja nueva no devuelve la letra de antes (la cifra de Inicio pasaba de 64 a 40)."""
    from PySide6.QtWidgets import QLabel
    from nightkeeper.gui import modo
    tema = tema_claro
    modo.iniciar(app, "claro")
    l = QLabel("5 programas")
    l.setFont(tema.fuente(tema.T_CIFRA_L, 600))
    l.show()
    app.processEvents()                       # se pule con la letra de 40 px
    l.setFont(tema.fuente(tema.T_CIFRA_XL, 600))
    tema.aplicar(app)                         # sin el arreglo, Qt la regresa a 40
    regresa = l.font().pixelSize()
    l.setFont(tema.fuente(tema.T_CIFRA_XL, 600))
    modo.poner("oscuro", guardar=False)
    assert l.font().pixelSize() == tema.T_CIFRA_XL, f"sin arreglo seria {regresa}"
    modo.poner("claro", guardar=False)
    assert l.font().pixelSize() == tema.T_CIFRA_XL
    l.deleteLater()
    app.processEvents()
