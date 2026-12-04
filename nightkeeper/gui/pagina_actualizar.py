"""Actualizar programas con winget."""
from __future__ import annotations

import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QAbstractItemView, QFrame, QHBoxLayout, QLabel, QStackedWidget, QVBoxLayout, QWidget

from ..core import actualizador, historial, perfil
from . import efectos, tema
from .comunes import Pagina, boton, celda, en_fondo, informar, preguntar, tabla

SECCION = "actualizar"


def _salto_grande(a) -> bool:
    """Cambia el primer numero de la version (de la 2.x a la 3.x): se propone desmarcado.
    Es la misma regla que usa el mantenimiento automatico para no instalarlo solo."""
    return actualizador.salto_grande(a)


class PaginaActualizar(Pagina):
    def __init__(self):
        super().__init__("Actualizar programas",
                         "Busca versiones nuevas de tus programas con winget, el gestor de paquetes "
                         "de Windows, y las instala sin ventanas ni asistentes.", seccion=SECCION)
        self.c1, self.c2, _ = tema.seccion(SECCION)
        self.lista: list[actualizador.Actualizacion] = []
        self.ultima = ""     # hora de la ultima busqueda de esta sesion
        self.hechos: set[int] = set()     # id() de los ya actualizados en esta lista
        barra = QHBoxLayout()
        barra.setSpacing(10)
        self.b_buscar = boton("Buscar actualizaciones")
        self.b_buscar.setIcon(efectos.icono("actualizar", self.c1, 16))
        self.b_conservar = boton("Nunca actualizar")
        self.b_conservar.setToolTip("Los programas seleccionados en la lista no se volverán a "
                                    "proponer. Se devuelven desde Herramientas → Lo que decidí "
                                    "conservar.")
        self.b_saltar = boton("Saltar versión")
        self.b_saltar.setToolTip("Los programas seleccionados en la lista no se proponen hasta que "
                                 "salga una versión más nueva que la de ahora.")
        self.b_reglas = boton("Reglas…")
        self.b_reglas.setToolTip("Programas que nunca se actualizan, actualización automática en el "
                                 "mantenimiento y conexión medida.")
        self.b_actualizar = boton("Actualizar", principal=True)
        self.b_actualizar.setToolTip("Actualiza los marcados.")
        barra.addWidget(self.b_buscar)
        barra.addWidget(self.b_reglas)
        barra.addStretch(1)
        barra.addWidget(self.b_saltar)
        barra.addWidget(self.b_conservar)
        barra.addWidget(self.b_actualizar)
        self.capa.addLayout(barra)

        # Tabla o, si no hay nada que mostrar, un aviso grande en su lugar
        self.pila = QStackedWidget()
        self.t = tabla(["Programa", "Tienes", "", "Nueva", "Resultado / aviso"], estirar=0)
        self.t.horizontalHeaderItem(2).setToolTip("Pasa de la versión que tienes a la nueva.")
        # «Saltar versión» y «Nunca actualizar» van sobre las filas seleccionadas (Ctrl+clic: varias)
        self.t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.pila.addWidget(self.t)
        self.pila.addWidget(self._vacio())
        self.capa.addWidget(self.pila, 1)

        self.capa.addWidget(self._nota())
        self.terminar_capa()
        self.b_buscar.clicked.connect(self.buscar)
        self.b_actualizar.clicked.connect(self.actualizar)
        self.b_conservar.clicked.connect(self.conservar)
        self.b_saltar.clicked.connect(self.saltar)
        self.b_reglas.clicked.connect(self.reglas)
        self.t.itemChanged.connect(lambda *_: self._contar())
        self._bloquear(False)
        self._datos()
        if not actualizador.disponible():
            self.b_buscar.setEnabled(False)
            self._mostrar_vacio("Falta winget", "Este Windows no tiene winget. Instala «Instalador de "
                                "aplicación» desde la Microsoft Store y vuelve a abrir NightkeeperPC.")
            self.libre("Este Windows no tiene winget: instala «Instalador de aplicación» desde la "
                       "Microsoft Store.")
        else:
            self._mostrar_vacio("Aún no se busca", "Pulsa «Buscar actualizaciones» para preguntarle a "
                                "winget qué programas tienen versión nueva. Al hacerlo se aceptan los "
                                "acuerdos de los orígenes de winget (winget y Microsoft Store).")

    # ------------------------------------------------------------ piezas de la vista
    def _vacio(self) -> QWidget:
        caja = QFrame()
        caja.setObjectName("tarjeta")
        v = QVBoxLayout(caja)
        v.setContentsMargins(60, 24, 60, 24)
        v.setSpacing(10)
        v.addStretch(1)
        self.v_icono = QLabel()
        self.v_icono.setPixmap(efectos.mosaico("actualizar", self.c1, self.c2, 64))
        self.v_icono.setFixedSize(64, 64)
        v.addWidget(self.v_icono, 0, Qt.AlignHCenter)
        self.v_titulo = QLabel("")
        self.v_titulo.setObjectName("titulo")
        self.v_titulo.setAlignment(Qt.AlignHCenter)
        self.v_texto = QLabel("")
        self.v_texto.setObjectName("subtitulo")
        self.v_texto.setAlignment(Qt.AlignHCenter)
        self.v_texto.setWordWrap(True)
        v.addWidget(self.v_titulo)
        v.addWidget(self.v_texto)
        v.addStretch(1)
        return caja

    def _nota(self) -> QFrame:
        banda = QFrame()
        banda.setObjectName("banda")
        fila = QHBoxLayout(banda)
        fila.setContentsMargins(14, 9, 14, 9)
        fila.setSpacing(12)
        ico = QLabel()
        ico.setPixmap(efectos.icono("escudo", self.c1, 20).pixmap(20, 20))
        ico.setFixedSize(20, 20)
        fila.addWidget(ico, 0, Qt.AlignTop)
        nota = QLabel("Algunos programas se cierran solos mientras se actualizan. Lo marcado con aviso "
                      "o con cambio grande de versión viene desmarcado: léelo antes de actualizarlo. "
                      "«Saltar versión» y «Nunca actualizar» se aplican a las filas que selecciones "
                      "(Ctrl+clic para varias)."
                      + ("\nNightkeeperPC se abrió con otra cuenta de administrador: winget solo ve los "
                         "programas instalados para todos los usuarios." if perfil.USUARIO_REAL else ""))
        nota.setObjectName("tenue")
        nota.setWordWrap(True)
        fila.addWidget(nota, 1)
        return banda

    def _mostrar_vacio(self, titulo: str, texto: str):
        self.v_titulo.setText(titulo)
        self.v_texto.setText(texto)
        self.pila.setCurrentIndex(1)

    def _datos(self):
        """Datos clave de la cabecera."""
        cab = self.cabecera
        pendientes = len(self.lista) - len(self.hechos)
        if self.lista:
            cab.dato("hay", str(pendientes), "nuevas",
                     color="" if pendientes else tema.VERDE,
                     tooltip="Programas para los que winget encontró una versión más nueva.")
            cab.dato("marcadas", f"{len(self._marcados())}/{len(self.lista)}", "marcadas",
                     color=tema.TEXTO, tooltip="Se actualizan solo los marcados.")
        else:
            cab.dato("hay", "0" if self.ultima else "—", "nuevas",
                     color=tema.VERDE if self.ultima else tema.TENUE,
                     tooltip="Programas para los que winget encontró una versión más nueva.")
            cab.dato("marcadas", "—", "marcadas", color=tema.TENUE,
                     tooltip="Se actualizan solo los marcados.")
        cab.dato("ultima", self.ultima or "—", "revisado",
                 color=tema.SUAVE if self.ultima else tema.TENUE,
                 tooltip="Hora de la última vez que se le preguntó a winget.")

    # ------------------------------------------------------------ logica
    def _bloquear(self, si: bool):
        self.b_buscar.setEnabled(not si)
        hay = any(id(a) not in self.hechos for a in self.lista) and not si     # quedan pendientes
        self.b_actualizar.setEnabled(hay)
        self.b_conservar.setEnabled(hay)
        self.b_saltar.setEnabled(hay)
        self.b_reglas.setEnabled(not si)

    def _marcados(self):
        """Los marcados que faltan por actualizar (los ya actualizados no cuentan)."""
        return [a for i, a in enumerate(self.lista)
                if id(a) not in self.hechos and self.t.item(i, 0).checkState() == Qt.Checked]

    def _resto(self):
        """Las filas seleccionadas que faltan por actualizar: a ellas se aplica «Saltar» y «Nunca»."""
        filas = {i.row() for i in self.t.selectionModel().selectedRows()}
        return [a for i, a in enumerate(self.lista) if i in filas and id(a) not in self.hechos]

    def _fijar_hecho(self, i: int):
        """Fila ya actualizada: sin marca y sin casilla, para que no se vuelva a mandar."""
        it = self.t.item(i, 0)
        it.setCheckState(Qt.Unchecked)
        it.setFlags(it.flags() & ~Qt.ItemIsUserCheckable)

    def _contar(self):
        if self.lista:
            n = len(self._marcados())
            self.b_actualizar.setText(f"Actualizar {n}" if n else "Actualizar")
            self.cabecera.dato("marcadas", f"{n}/{len(self.lista)}", "marcadas",
                               color=tema.TEXTO, tooltip="Se actualizan solo los marcados.")

    def buscar(self):
        self._bloquear(True)
        if not self.lista:
            self._mostrar_vacio("Buscando versiones nuevas…", "Le estamos preguntando a winget. Tarda "
                                "unos segundos.")
        self.ocupado("Preguntando a winget… (tarda unos segundos)")
        en_fondo(lambda _: actualizador.buscar(), self._buscado, self._fallo)

    def _buscado(self, lista):
        self.ultima = time.strftime("%H:%M")
        self._llenar(lista)

    def _llenar(self, lista):
        self.lista = lista
        self.hechos &= {id(a) for a in lista}
        negrita = QFont()
        negrita.setBold(True)
        self.t.blockSignals(True)
        self.t.clearSelection()     # la seleccion era por numero de fila: con otra lista no vale
        self.t.setRowCount(len(lista))
        for i, a in enumerate(lista):
            grande = _salto_grande(a)
            self.t.setItem(i, 0, celda(a.nombre, check=a.marcado and not grande, tooltip=a.id))
            self.t.setItem(i, 1, celda(a.version, color=tema.TENUE))
            flecha = celda("→", color=self.c1)
            flecha.setTextAlignment(Qt.AlignCenter)
            self.t.setItem(i, 2, flecha)
            nueva = celda(a.disponible, color=self.c1,
                          tooltip=f"Pasa de {a.version} a {a.disponible}."
                          + (" Cambio grande de versión: puede traer cambios visibles." if grande else ""))
            nueva.setFont(negrita)
            self.t.setItem(i, 3, nueva)
            if id(a) in self.hechos:
                self.t.setItem(i, 4, celda("✓ Actualizado", color=tema.VERDE))
                self._fijar_hecho(i)
            else:
                aviso = a.aviso or ("⚠ Cambio grande de versión: puede traer cambios visibles. Viene "
                                    "desmarcado." if grande else "")
                self.t.setItem(i, 4, celda(aviso, tooltip=aviso, color=tema.AMBAR))
        self.t.blockSignals(False)
        self._bloquear(False)
        self.b_actualizar.setText("Actualizar")
        self._datos()
        self._contar()
        if lista:
            self.pila.setCurrentIndex(0)
        else:
            self._mostrar_vacio("Todo está al día", "Ninguno de tus programas tiene versión nueva "
                                "en winget." + (f" Revisado a las {self.ultima}." if self.ultima else ""))
        self.libre("Todo está al día." if not lista else
                   f"{len(lista)} programas tienen versión nueva.")

    def _elegir(self, titulo: str, pregunta: str, si: str) -> list:
        """Las filas seleccionadas, tras confirmar con sus nombres. Vacio si no hay o se cancela."""
        elegidos = self._resto()
        if not elegidos:
            informar(self, titulo, "Primero selecciona en la lista los programas (clic en la fila; "
                     "Ctrl+clic para elegir varios).")
            return []
        nombres = "\n".join(f"•  {a.nombre}" for a in elegidos)
        return elegidos if preguntar(self, titulo, f"{pregunta}\n\n{nombres}", si=si) else []

    def _quitar(self, quitados: list):
        """Rehace la lista sin los quitados, conservando las marcas de los demas."""
        fuera = {id(a) for a in quitados}
        marcas = {id(a): self.t.item(i, 0).checkState() for i, a in enumerate(self.lista)}
        quedan = [a for a in self.lista if id(a) not in fuera]
        self._llenar(quedan)
        self.t.blockSignals(True)
        for i, a in enumerate(quedan):
            if id(a) not in self.hechos and id(a) in marcas:
                self.t.item(i, 0).setCheckState(marcas[id(a)])
        self.t.blockSignals(False)
        self._contar()

    def conservar(self):
        elegidos = self._elegir("Nunca actualizar", "Estos programas no se volverán a proponer. "
                                "Puedes devolverlos desde Herramientas → Lo que decidí conservar.",
                                "Nunca actualizar")
        if not elegidos:
            return
        historial.conservar([(a.clave, f"No actualizar: {a.nombre}", "Actualizar programas")
                             for a in elegidos])
        self._quitar(elegidos)
        self.libre(f"{len(elegidos)} programas no se volverán a proponer.")

    def saltar(self):
        elegidos = self._elegir("Saltar versión", "No se propondrá la versión nueva de estos "
                                "programas hasta que salga otra más nueva.", "Saltar versión")
        if not elegidos:
            return
        actualizador.saltar_version(elegidos)
        self._quitar(elegidos)
        self.libre(f"Se saltó la versión nueva de {len(elegidos)} programas.")

    def reglas(self):
        from .dialogos import DialogoReglasActualizar
        if DialogoReglasActualizar(self).exec():
            pol = actualizador.politicas()
            self._llenar(actualizador.filtrar(self.lista, pol))
            if pol.get("automatico"):
                from ..core import programada
                if not programada.frecuencia():
                    informar(self, "Reglas", "Guardado. Para que se actualicen solos, enciende también "
                             "el mantenimiento automático (Limpieza → arriba a la derecha).")

    def actualizar(self):
        elegidos = self._marcados()
        if not elegidos or not preguntar(
                self, "Actualizar", f"Se van a actualizar {len(elegidos)} programas. Guarda tu trabajo "
                "en ellos, porque algunos se cierran solos.\n\n¿Continuar?", si="Actualizar"):
            return
        self._bloquear(True)
        self.ocupado("Actualizando…")
        en_fondo(lambda avisar: actualizador.actualizar(elegidos, avisar), self._hecho, self._fallo,
                 lambda t: self.estado.setText(t), ocupado="Actualización de programas")

    def _hecho(self, resultados):
        filas = {id(a): i for i, a in enumerate(self.lista)}
        bien = 0
        self.t.blockSignals(True)
        for a, ok, texto in resultados:
            bien += ok
            i = filas.get(id(a))
            if ok:
                self.hechos.add(id(a))
            if i is not None:
                it = self.t.item(i, 4)
                it.setText("✓ Actualizado" if ok else texto)
                it.setToolTip(texto)
                it.setForeground(QColor(tema.VERDE if ok else tema.ROJO))
                if ok:
                    self._fijar_hecho(i)
        self.t.blockSignals(False)
        self._bloquear(False)
        self._datos()
        self._contar()
        self.libre(f"{bien} de {len(resultados)} programas actualizados.")
        if bien < len(resultados):
            informar(self, "Actualizar", "Algunos no se pudieron actualizar: pasa el ratón sobre el "
                     "resultado para ver por qué. Suele pasar si el programa estaba abierto.")

    def _fallo(self, texto):
        self._bloquear(False)
        if not self.lista:
            self._mostrar_vacio("No se pudo preguntar a winget", "Prueba otra vez con «Buscar "
                                "actualizaciones».")
        self.mostrar_fallo(texto)
