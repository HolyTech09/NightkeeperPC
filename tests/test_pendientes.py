"""Pruebas de los arreglos entre archivos (sin tocar el sistema)."""
import pytest

from nightkeeper.core import actualizador as ac


def test_salto_grande_y_misma_mayor_comparten_regla():
    A = ac.Actualizacion
    assert ac.salto_grande(A("X", "x", "2.9", "3.0"))
    assert not ac.salto_grande(A("X", "x", "1.0", "1.1"))
    assert not ac.salto_grande(A("X", "x", "Unknown", "3.0"))   # no se sabe: no se avisa
    assert ac.misma_mayor(A("X", "x", "v1.0", "1.1"))
    assert not ac.misma_mayor(A("X", "x", "Unknown", "3.0"))    # sin nadie mirando, no se arriesga
    assert not ac.misma_mayor(A("X", "x", "< 1.2", "1.3"))


def test_automatico_no_instala_saltos_grandes(monkeypatch):
    A = ac.Actualizacion
    monkeypatch.setattr(ac, "_abierto", lambda a, programas=None: False)
    lista = [A("Menor", "N.Menor", "1.0", "1.1"), A("Mayor", "N.Mayor", "2.9", "3.0"),
             A("Raro", "N.Raro", "Unknown", "3.0")]
    assert [a.id for a in ac.automaticas(lista, ac.POLITICAS)] == ["N.Menor"]


def test_tarea_que_falla_queda_en_el_registro(monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    from nightkeeper.core import autoregistro
    from nightkeeper.gui import comunes
    anotados, fallos = [], []
    monkeypatch.setattr(autoregistro, "anotar_error", lambda texto, *a: anotados.append(texto))
    s = comunes._Senales()
    s.fallo.connect(fallos.append)

    def falla(_):
        raise ValueError("se rompió")

    comunes._Tarea(falla, s).run()
    assert anotados and fallos == ["se rompió"]
