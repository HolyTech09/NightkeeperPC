"""Panel: que «Arreglar todo» limpie lo marcado en Limpieza y nunca la papelera."""
from types import SimpleNamespace as N

from nightkeeper.gui.pagina_panel import elegir_categorias


def _cat(clave, marcada=True, requiere_admin=False, **extra):
    return N(clave=clave, marcada=marcada, requiere_admin=requiere_admin, **extra)


def _claves(cats):
    return [c.clave for c in cats]


def test_usa_lo_de_fabrica_si_no_hay_marcas():
    todas = [_cat("temp_usuario"), _cat("hist_chrome", marcada=False)]
    assert _claves(elegir_categorias(todas, {}, True)) == ["temp_usuario"]


def test_respeta_lo_desmarcado_y_lo_marcado_en_limpieza():
    todas = [_cat("temp_usuario"), _cat("sombreadores", marcada=False)]
    marcas = {"temp_usuario": False, "sombreadores": True}
    assert _claves(elegir_categorias(todas, marcas, True)) == ["sombreadores"]


def test_nunca_la_papelera_aunque_este_marcada():
    todas = [_cat("papelera"), _cat("temp_usuario")]
    assert _claves(elegir_categorias(todas, {"papelera": True}, True)) == ["temp_usuario"]


def test_ni_cookies_ni_lo_que_lleva_advertencia():
    todas = [_cat("cookies_chrome"), _cat("rara", advertencia="Ojo"), _cat("temp_usuario")]
    marcas = {"cookies_chrome": True, "rara": True}
    assert _claves(elegir_categorias(todas, marcas, True)) == ["temp_usuario"]


def test_salta_lo_de_administrador_sin_permisos():
    todas = [_cat("temp_windows", requiere_admin=True), _cat("temp_usuario")]
    assert _claves(elegir_categorias(todas, {}, False)) == ["temp_usuario"]
    assert _claves(elegir_categorias(todas, {}, True)) == ["temp_windows", "temp_usuario"]
