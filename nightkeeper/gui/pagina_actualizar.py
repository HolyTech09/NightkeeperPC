"""Actualizar programas con winget."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel

from ..core import actualizador, historial, perfil
from . import tema
from .comunes import Pagina, boton, celda, en_fondo, informar, preguntar, tabla


class PaginaActualizar(Pagina):
    def __init__(self):
        super().__init__("Actualizar programas",
                         "Busca versiones nuevas de tus programas con winget, el gestor de paquetes "
                         "de Windows, y las instala sin ventanas ni asistentes.")
        self.lista: list[actualizador.Actualizacion] = []
        barra = QHBoxLayout()
        self.b_buscar = boton("Buscar actualizaciones")
        self.b_conservar = boton("Nunca actualizar")
        self.b_conservar.setToolTip("No se volverán a proponer. Se devuelven desde Herramientas → "
                                    "Lo que decidí conservar.")
        self.b_saltar = boton("Saltar versión")
        self.b_saltar.setToolTip("Los desmarcados no se proponen hasta que salga una versión más "
                                 "nueva que la de ahora.")
        self.b_reglas = boton("Reglas…")
        self.b_reglas.setToolTip("Programas que nunca se actualizan, actualización automática en el "
                                 "mantenimiento y conexión medida.")
        self.b_actualizar = boton("Actualizar", principal=True)
        self.b_actualizar.setToolTip("Actualiza los marcados.")
        self.cuenta = QLabel("")
        self.cuenta.setObjectName("total")
        barra.addWidget(self.b_buscar)
        barra.addWidget(self.b_reglas)
        barra.addSpacing(12)
        barra.addWidget(self.cuenta)
        barra.addStretch(1)
        barra.addWidget(self.b_saltar)
        barra.addWidget(self.b_conservar)
        barra.addWidget(self.b_actualizar)
        self.capa.addLayout(barra)
        self.t = tabla(["Programa", "Tienes", "Nueva", "Resultado / aviso"], estirar=0)
        self.capa.addWidget(self.t, 1)
        nota = QLabel("Algunos programas se cierran solos mientras se actualizan. Lo marcado con aviso "
                      "viene desmarcado: léelo antes de actualizarlo. «Saltar versión» y «Nunca "
                      "actualizar» se aplican a los desmarcados."
                      + ("\nNightkeeperPC se abrió con otra cuenta de administrador: winget solo ve los "
                         "programas instalados para todos los usuarios." if perfil.USUARIO_REAL else ""))
        nota.setObjectName("tenue")
        nota.setWordWrap(True)
        self.capa.addWidget(nota)
        self.terminar_capa()
        self.b_buscar.clicked.connect(self.buscar)
        self.b_actualizar.clicked.connect(self.actualizar)
        self.b_conservar.clicked.connect(self.conservar)
        self.b_saltar.clicked.connect(self.saltar)
        self.b_reglas.clicked.connect(self.reglas)
        self.t.itemChanged.connect(lambda *_: self._contar())
        self._bloquear(False)
        if not actualizador.disponible():
            self.b_buscar.setEnabled(False)
            self.libre("Este Windows no tiene winget: instala «Instalador de aplicación» desde la "
                       "Microsoft Store.")
        self.primera = True

    def showEvent(self, e):
        super().showEvent(e)
        if self.primera and actualizador.disponible():
            self.primera = False
            self.buscar()

    def _bloquear(self, si: bool):
        self.b_buscar.setEnabled(not si)
        hay = bool(self.lista) and not si
        self.b_actualizar.setEnabled(hay)
        self.b_conservar.setEnabled(hay)
        self.b_saltar.setEnabled(hay)
        self.b_reglas.setEnabled(not si)

    def _marcados(self):
        return [a for i, a in enumerate(self.lista) if self.t.item(i, 0).checkState() == Qt.Checked]

    def _contar(self):
        if self.lista:
            self.cuenta.setText(f"{len(self._marcados())} de {len(self.lista)} marcadas")

    def buscar(self):
        self._bloquear(True)
        self.ocupado("Preguntando a winget… (tarda unos segundos)")
        en_fondo(lambda _: actualizador.buscar(), self._llenar, self._fallo)

    def _llenar(self, lista):
        self.lista = lista
        self.t.blockSignals(True)
        self.t.setRowCount(len(lista))
        for i, a in enumerate(lista):
            self.t.setItem(i, 0, celda(a.nombre, check=a.marcado, tooltip=a.id))
            self.t.setItem(i, 1, celda(a.version))
            self.t.setItem(i, 2, celda(a.disponible, color=tema.ACENTO))
            self.t.setItem(i, 3, celda(a.aviso, tooltip=a.aviso, color=tema.AMBAR))
        self.t.blockSignals(False)
        self._bloquear(False)
        self.cuenta.setText("")
        self._contar()
        self.libre("Todo está al día." if not lista else
                   f"{len(lista)} programas tienen versión nueva.")

    def conservar(self):
        marcados = {id(a) for a in self._marcados()}
        resto = [a for a in self.lista if id(a) not in marcados]
        if not resto:
            return
        historial.conservar([(a.clave, f"No actualizar: {a.nombre}", "Actualizar programas") for a in resto])
        self._llenar([a for a in self.lista if id(a) in marcados])

    def saltar(self):
        marcados = {id(a) for a in self._marcados()}
        resto = [a for a in self.lista if id(a) not in marcados]
        if not resto:
            informar(self, "Saltar esta versión", "Desmarca los programas cuya versión nueva quieras "
                     "saltar.")
            return
        actualizador.saltar_version(resto)
        self._llenar([a for a in self.lista if id(a) in marcados])

    def reglas(self):
        from .dialogos import DialogoReglasActualizar
        if DialogoReglasActualizar(self).exec():
            pol = actualizador.politicas()
            self._llenar(actualizador.filtrar(self.lista, pol))
            if pol.get("automatico"):
                from ..core import programada
                if not programada.frecuencia():
                    informar(self, "Reglas", "Guardado. Para que se actualicen solos, enciende también "
                             "la limpieza automática (Limpieza → arriba a la derecha).")

    def actualizar(self):
        elegidos = self._marcados()
        if not elegidos or not preguntar(
                self, "Actualizar", f"Se van a actualizar {len(elegidos)} programas. Guarda tu trabajo "
                "en ellos, porque algunos se cierran solos.\n\n¿Continuar?", si="Actualizar"):
            return
        self._bloquear(True)
        self.ocupado("Actualizando…")
        en_fondo(lambda avisar: actualizador.actualizar(elegidos, avisar), self._hecho, self._fallo,
                 lambda t: self.estado.setText(t))

    def _hecho(self, resultados):
        filas = {id(a): i for i, a in enumerate(self.lista)}
        bien = 0
        for a, ok, texto in resultados:
            bien += ok
            i = filas.get(id(a))
            if i is not None:
                it = self.t.item(i, 3)
                it.setText("Actualizado" if ok else texto)
                it.setToolTip(texto)
                from PySide6.QtGui import QColor
                it.setForeground(QColor(tema.VERDE if ok else tema.ROJO))
        self._bloquear(False)
        self.libre(f"{bien} de {len(resultados)} programas actualizados.")
        if bien < len(resultados):
            informar(self, "Actualizar", "Algunos no se pudieron actualizar: pasa el ratón sobre el "
                     "resultado para ver por qué. Suele pasar si el programa estaba abierto.")

    def _fallo(self, texto):
        self._bloquear(False)
        self.mostrar_fallo(texto)
