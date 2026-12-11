"""Actualizar programas con winget."""
from __future__ import annotations

import re
import time

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QProgressBar, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from ..core import actualizador, historial, perfil
from . import efectos, iconos_app, tema
from .comunes import (Cifra, EstadoVacio, Pagina, Tarjeta, boton, celda, en_fondo, en_frase, fecha, informar,
                      preguntar, sin_marco, tabla)

SECCION = "actualizar"
CLAVE_ULTIMA = "actualizar_ultima_busqueda"   # ultima lista de versiones nuevas (preferencias.json)
REGLAS = "Excluidos y automático"
LETRA_CHICA = "Al buscar se aceptan las condiciones de uso de winget y Microsoft Store."
VACIO_SIN_BUSCAR = ("Versiones nuevas", "Aparecen aquí al pulsar «Buscar actualizaciones». No se "
                    "instala nada sin preguntarte.")


def leer_ultima() -> tuple[str, list]:
    """(fecha «2026-12-08 21:48», lista de Actualizacion) de la ultima busqueda guardada; ("", []) si
    no hay. Solo lee Documentos\\NightkeeperPC\\preferencias.json."""
    try:
        from ..core import configuracion
        dato = configuracion.preferencias().get(CLAVE_ULTIMA) or {}
        campos = set(actualizador.Actualizacion.__dataclass_fields__)
        lista = [actualizador.Actualizacion(**{k: v for k, v in d.items() if k in campos})
                 for d in dato.get("lista", []) if isinstance(d, dict)]
        return str(dato.get("fecha") or ""), lista
    except Exception:       # noqa: BLE001 - sin lo guardado la pagina funciona igual
        return "", []


def guardar_ultima(fecha: str, lista: list) -> None:
    from dataclasses import asdict
    try:
        from ..core import configuracion
        configuracion.guardar_preferencia(CLAVE_ULTIMA, {"fecha": fecha,
                                                         "lista": [asdict(a) for a in lista]})
    except Exception:       # noqa: BLE001
        pass


TAM_ICONO = 20      # icono del programa en la columna «Programa»


def _plano(texto: str) -> str:
    return re.sub(r"[^0-9a-z]+", "", (texto or "").lower())


def con_iconos(lista: list, programas=None) -> list:
    """Pone `icono` a cada actualización con el programa instalado que le corresponde: primero por
    nombre (actualizador.asignar_iconos) y, a los que no salen, por el Id de winget («Mozilla.Firefox»
    -> un programa que se llame «Firefox…»). Solo lee el registro; ante cualquier fallo deja la lista
    como está (la fila lleva el mosaico con la inicial)."""
    try:
        if programas is None:
            from ..core import desinstalador
            programas = desinstalador.listar_programas()
        actualizador.asignar_iconos(lista, programas)
        por_nombre: dict[str, str] = {}
        for p in programas:
            fuentes = getattr(p, "fuentes_icono", ())
            n = _plano(getattr(p, "nombre", ""))
            if fuentes and n:
                por_nombre.setdefault(n, actualizador.unir_fuentes(fuentes))
        for a in lista:
            if a.icono or not a.id:
                continue
            for parte in reversed(a.id.split(".")[1:] or [a.id]):
                n = _plano(parte)
                if len(n) < 4:
                    continue
                parecidos = sorted((k for k in por_nombre if k.startswith(n)), key=len)
                if parecidos:
                    a.icono = por_nombre[parecidos[0]]
                    break
    except Exception:       # noqa: BLE001 - sin icono la lista funciona igual
        pass
    return lista


def _salto_grande(a) -> bool:
    """Cambia el primer numero de la version (de la 2.x a la 3.x): se propone desmarcado.
    Es la misma regla que usa el mantenimiento automatico para no instalarlo solo."""
    return actualizador.salto_grande(a)


class PaginaActualizar(Pagina):
    # (versiones nuevas que faltan, cuando se busco): al buscar, al actualizar o al cambiar la lista.
    # La ventana lo conecta a la ficha «Actualizaciones» del Panel.
    buscadas = Signal(int, str)

    def __init__(self):
        super().__init__("Actualizar programas", "",
                         seccion=SECCION)
        self.lista: list[actualizador.Actualizacion] = []
        self.ultima = ""     # cuando se busco por ultima vez, con comunes.fecha («hoy, 21:48», «8 dic»)
        self._fecha = ""     # la misma fecha en «2026-12-08 21:48», para guardarla
        self._guardar = False    # la lista viene de una busqueda (o de lo guardado): se guarda al cambiar
        self.hechos: set[int] = set()     # id() de los ya actualizados en esta lista
        self._bajo = None
        self.capa.setSpacing(0)          # las tarjetas traen su propio margen para la sombra

        # ---- tarjeta protagonista: cuantos programas tienen version nueva y las acciones
        self.b_buscar = boton("Buscar actualizaciones")
        self.b_reglas = boton(REGLAS, fantasma=True)
        self.b_reglas.setToolTip("Elegir qué programas no se actualizan, si se actualizan solos en el "
                                 "mantenimiento y si se espera cuando hay datos limitados.")
        self.b_actualizar = boton("Actualizar", principal=True)
        self.b_actualizar.setToolTip("Instala sin ventanas ni preguntas con winget, el instalador de "
                                     "programas de Windows. Algunos programas se cierran mientras "
                                     "se actualizan.")
        self.capa.addWidget(self._protagonista())

        # ---- tarjeta con la lista o, si no hay nada que mostrar, el buho con un aviso
        self.b_saltar = boton("Saltar versión")
        self.b_saltar.setToolTip("Los programas seleccionados no se proponen hasta que salga una "
                                 "versión posterior.")
        self.b_conservar = boton("Nunca actualizar")
        self.b_conservar.setToolTip("Los programas seleccionados no se vuelven a proponer. Se "
                                    "restauran en Herramientas > Elementos conservados.")
        self.capa.addWidget(self._tarjeta_lista(), 1)
        self.terminar_capa()

        self.b_buscar.clicked.connect(self.buscar)
        self.b_actualizar.clicked.connect(self.actualizar)
        self.b_conservar.clicked.connect(self.conservar)
        self.b_saltar.clicked.connect(self.saltar)
        self.b_reglas.clicked.connect(self.reglas)
        self.vacio.accion.connect(self.buscar)
        self.t.itemChanged.connect(lambda *_: self._contar())
        self._bloquear(False)
        self._datos()
        if not actualizador.disponible():
            self.b_buscar.setEnabled(False)
            self._mostrar_vacio("Falta winget", "winget es el instalador de programas de Windows. "
                                "Se obtiene gratis en Microsoft Store como «Instalador de "
                                "aplicación»; después, vuelve a abrir NightkeeperPC.")
            self._poner_cifra("", "Falta winget, el instalador de programas de Windows.")
            self.letra_chica.hide()
            self._fuente_cifra()
            self.libre("winget no está instalado.")
        else:
            self._mostrar_vacio(*VACIO_SIN_BUSCAR)
            cuando, guardada = leer_ultima()
            if cuando:
                # la ultima lista guardada, con su fecha: no se busca solo (usa la red y acepta
                # condiciones de uso)
                self._guardar = True
                self._fecha = cuando
                self.ultima = fecha(cuando)
                self._de_otra_sesion = True
                self._llenar(actualizador.filtrar(guardada, actualizador.politicas()))
                if any(not a.icono for a in self.lista):
                    # listas guardadas antes de que hubiera iconos: se buscan en otro hilo
                    en_fondo(lambda _, l=list(self.lista): con_iconos(l), self._iconos_listos,
                             lambda _t: None)

    # ------------------------------------------------------------ piezas de la vista
    def _protagonista(self) -> Tarjeta:
        self.grande = Tarjeta(relleno=24)
        fila = QHBoxLayout()
        fila.setSpacing(24)
        izq = QVBoxLayout()
        izq.setSpacing(4)
        self.cifra = Cifra("", "", tema.T_CIFRA_XL)
        izq.addWidget(self.cifra)
        self.detalle = QLabel("")
        self.detalle.setObjectName("tenue")
        self.detalle.setWordWrap(True)
        izq.addWidget(self.detalle)
        # letra chica: solo antes de la primera busqueda
        self.letra_chica = QLabel(LETRA_CHICA)
        self.letra_chica.setObjectName("caption")
        self.letra_chica.setWordWrap(True)
        izq.addWidget(self.letra_chica)
        fila.addLayout(izq, 1)

        der = QVBoxLayout()
        der.setSpacing(10)
        der.addStretch(1)
        self.progreso = QProgressBar()
        self.progreso.setTextVisible(False)
        self.progreso.setFixedWidth(320)
        self.progreso.hide()
        self.progreso_texto = QLabel("")
        self.progreso_texto.setObjectName("tenue")
        self.progreso_texto.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.progreso_texto.hide()
        der.addWidget(self.progreso_texto, 0, Qt.AlignRight)
        der.addWidget(self.progreso, 0, Qt.AlignRight)
        botones = QHBoxLayout()
        botones.setSpacing(10)
        botones.addStretch(1)
        botones.addWidget(self.b_reglas)
        botones.addWidget(self.b_buscar)
        botones.addWidget(self.b_actualizar)
        der.addLayout(botones)
        fila.addLayout(der)
        self.grande.capa.addLayout(fila)
        return self.grande

    def _tarjeta_lista(self) -> Tarjeta:
        caja = Tarjeta(relleno=0)
        caja.capa.setSpacing(0)
        self.barra_lista = QWidget()
        barra = QHBoxLayout(self.barra_lista)
        barra.setContentsMargins(20, 14, 16, 10)
        barra.setSpacing(10)
        textos = QVBoxLayout()
        textos.setSpacing(0)
        titulo = QLabel("Versiones nuevas")
        titulo.setObjectName("encabezado")
        # solo queda a la vista lo que cambia una decision: la sesion de otro administrador
        self.ayuda = QLabel("NightkeeperPC se abrió con otra cuenta de administrador: puede que "
                            "falten programas instalados solo para tu usuario."
                            if perfil.USUARIO_REAL else "")
        self.ayuda.setObjectName("tenue")
        self.ayuda.setWordWrap(True)
        self.ayuda.setVisible(bool(self.ayuda.text()))
        titulo.setToolTip("Los que traen aviso o un salto grande de versión (de la 2.x a la 3.x) "
                          "vienen sin marcar.\n"
                          "Ctrl+clic para seleccionar varias filas."
                          + (f"\n{self.ayuda.text()}" if self.ayuda.text() else ""))
        textos.addWidget(titulo)
        textos.addWidget(self.ayuda)
        barra.addLayout(textos, 1)
        barra.addWidget(self.b_saltar, 0, Qt.AlignVCenter)
        barra.addWidget(self.b_conservar, 0, Qt.AlignVCenter)
        caja.capa.addWidget(self.barra_lista)

        self.pila = QStackedWidget()
        self.t = tabla(["Programa", "Instalada", "", "Nueva", "Resultado o aviso"], estirar=0)
        # la tabla ya es una tarjeta: dentro de esta va sin filo ni esquinas propias
        self.t.setFrameShape(QFrame.NoFrame)
        sin_marco(self.t)
        # «Saltar versión» y «Nunca actualizar» van sobre las filas seleccionadas (Ctrl+clic: varias)
        self.t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        # el nombre y el aviso se reparten el ancho; el aviso largo se corta con «…» (entero en el tooltip)
        cab = self.t.horizontalHeader()
        cab.setSectionResizeMode(4, QHeaderView.Stretch)
        cab.setSectionResizeMode(2, QHeaderView.Fixed)
        cab.resizeSection(2, 36)
        self.t.setTextElideMode(Qt.ElideRight)
        self.t.setIconSize(QSize(TAM_ICONO, TAM_ICONO))    # los avisos de 16 px se quedan en 16
        envoltura = QWidget()
        ce = QVBoxLayout(envoltura)
        ce.setContentsMargins(8, 0, 8, 10)
        ce.addWidget(self.t)
        self.pila.addWidget(envoltura)
        self.vacio = EstadoVacio("", "", mascota=88)
        self.v_titulo, self.v_texto = self.vacio.titulo, self.vacio.texto
        self.pila.addWidget(self.vacio)
        self.pila.currentChanged.connect(lambda i: self.barra_lista.setVisible(i == 0))
        caja.capa.addWidget(self.pila, 1)
        return caja

    def _mostrar_vacio(self, titulo: str, texto: str, accion: str = ""):
        self.vacio.poner(titulo, texto, accion)
        self.pila.setCurrentIndex(1)
        self.barra_lista.hide()

    def _principal(self, b: QPushButton, si: bool, icono: str = ""):
        """Solo un boton principal en la tarjeta: el que toca ahora."""
        if bool(b.property("principal")) != si:
            b.setProperty("principal", si)
            b.style().unpolish(b)
            b.style().polish(b)
        if icono:
            b.setIcon(efectos.icono(icono, tema.SOBRE_ACENTO if si else tema.TEXTO, 16))

    def _poner_cifra(self, valor: str, texto: str, color: str = ""):
        """La cifra grande solo cuando hay un resultado; sin el, queda solo la linea discreta."""
        self.cifra.poner(valor, texto, color)
        self.cifra.valor.setVisible(bool(valor))

    def _datos(self):
        """La cifra protagonista, su explicacion y el dato de la cabecera."""
        pendientes = len(self.lista) - len(self.hechos)
        grandes = sum(1 for a in self.lista if id(a) not in self.hechos and _salto_grande(a))
        if self.lista:
            marcados = len(self._marcados())
            if pendientes:
                texto = ("programa con versión nueva" if pendientes == 1
                         else "programas con versión nueva")
                partes = [f"{marcados} marcado{'s' if marcados != 1 else ''}"]
                if grandes:
                    partes.append(f"{grandes} con salto grande de versión, sin marcar")
                if self.hechos:
                    partes.append(f"{len(self.hechos)} ya actualizado{'s' if len(self.hechos) != 1 else ''}")
                if self._es_guardada():
                    partes.append(f"Lista {en_frase(self.ultima, de=True)}. Busca otra vez para confirmarla")
                self._poner_cifra(str(pendientes), texto)
                self.detalle.setText(" · ".join(partes))
            else:
                self._poner_cifra("0", "Programas actualizados", tema.VERDE)
                self.detalle.setText("")
        elif self.ultima:
            self._poner_cifra("0", "Programas al día", tema.VERDE)
            self.detalle.setText(f"Revisado {en_frase(self.ultima)}" if self._es_guardada() else "")
        else:
            self._poner_cifra("", "Revisa si tus programas tienen versión nueva.")
            self.detalle.setText("")
        self.detalle.setVisible(bool(self.detalle.text()))
        self.letra_chica.setVisible(not self.ultima and actualizador.disponible())
        self._fuente_cifra()
        hay = pendientes > 0
        self._principal(self.b_buscar, not hay, "actualizar")
        self.b_buscar.setText("Buscar otra vez" if self.ultima else "Buscar actualizaciones")
        self.b_actualizar.setVisible(hay)
        if self.ultima:      # sin busqueda no hay dato: una raya sola arriba se ve rota
            self.cabecera.dato("ultima", self.ultima, "Revisado", color="",
                               tooltip="Hora de la última búsqueda.")
        else:
            self.cabecera.quitar_dato("ultima")

    def _es_guardada(self) -> bool:
        """La lista en pantalla es la guardada de otra sesion (no la de una busqueda de ahora)."""
        return bool(self.ultima) and getattr(self, "_de_otra_sesion", False)

    def _acomodar_alto(self):
        """En ventanas bajas la tarjeta de arriba se encoge para que la lista tenga sitio. Se mira el
        visor de la pagina (dentro de Desplazable), no la pagina, que crece hasta su minimo."""
        padre = self.parentWidget()
        if padre is not None and not getattr(self, "_mirando_padre", False):
            self._mirando_padre = True
            padre.installEventFilter(self)
        bajo = (padre.height() if padre is not None else self.height()) < 700
        if bajo != self._bajo:
            self._bajo = bajo
            self.grande.relleno(16 if bajo else 24)
            self._fuente_cifra()
            self.vacio.mascota.setVisible(not bajo)
            self.ayuda.setVisible(not bajo and bool(self.ayuda.text()))   # en ventanas bajas: tooltip del titulo
            m = self.vacio.layout().contentsMargins()
            self.vacio.layout().setContentsMargins(m.left(), 8 if bajo else 24, m.right(), 8 if bajo else 24)

    def _fuente_cifra(self):
        """La cifra va a 64 px como en las demas paginas; 40 en ventanas bajas."""
        tam = tema.T_CIFRA_L if self._bajo else tema.T_CIFRA_XL
        self.cifra.valor.setFont(tema.fuente(tam, 600, -1.5))

    def showEvent(self, e):
        super().showEvent(e)
        self._acomodar_alto()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._acomodar_alto()
        # el texto del estado vacio no pasa de unos 640 px de ancho, centrado
        lado = max(64, (self.pila.width() - 640) // 2)
        m = self.vacio.layout().contentsMargins()
        self.vacio.layout().setContentsMargins(lado, m.top(), lado, m.bottom())

    def eventFilter(self, obj, e):
        from PySide6.QtCore import QEvent
        if obj is self.parentWidget() and e.type() == QEvent.Resize:
            self._acomodar_alto()
        return super().eventFilter(obj, e)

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
            self._datos()

    def buscar(self):
        self._bloquear(True)
        if not self.lista:
            self._mostrar_vacio("Buscando versiones nuevas…", "")
        self.ocupado("Buscando versiones nuevas…")
        self._avance("Buscando versiones nuevas…")
        en_fondo(lambda _: con_iconos(actualizador.buscar()), self._buscado, self._fallo)

    def _avance(self, texto: str = "", hecho: int = 0, total: int = 0):
        """Avance real en la tarjeta de arriba. total 0 = no se sabe cuanto falta: solo el texto, sin
        barra inventada (la barra del pie ya dice que se trabaja). texto vacio = se acabo."""
        self.progreso_texto.setText(texto)
        self.progreso_texto.setVisible(bool(texto))
        self.progreso.setVisible(bool(texto) and total > 0)
        if total:
            self.avance.hide()       # el avance real ya va arriba: sin una segunda barra que gira
        self.progreso.setRange(0, max(total, 1))
        self.progreso.setValue(hecho if total else 0)

    def _paso(self, texto: str):
        """Lo que avisa actualizador.actualizar: «Actualizando X (2 de 5)…»."""
        self.estado.setText(texto)
        m = re.search(r"\((\d+) de (\d+)\)", texto or "")
        if m:
            n, total = int(m.group(1)), int(m.group(2))
            self._avance(texto, n - 1, total)
        else:
            self.progreso_texto.setText(texto)

    def _buscado(self, lista):
        self._avance()
        self.ultima = fecha(time.strftime("%Y-%m-%d %H:%M"))      # «hoy, 21:48»
        self._de_otra_sesion = False
        self._fecha = time.strftime("%Y-%m-%d %H:%M")
        self._guardar = True
        self._llenar(lista)
        self._guardar_lista()

    def resumen(self) -> tuple[int, str] | None:
        """(versiones nuevas que faltan, cuando se busco) si la lista salio de una busqueda o de lo
        guardado; None si nunca se ha buscado."""
        if not (self._guardar and self._fecha):
            return None
        return len([a for a in self.lista if id(a) not in self.hechos]), self.ultima

    def _guardar_lista(self):
        """Guarda lo que falta por actualizar, para mostrarlo al volver a abrir la app. Solo si la
        lista salio de una busqueda (o de lo ya guardado)."""
        if self._guardar and self._fecha:
            pendientes = [a for a in self.lista if id(a) not in self.hechos]
            guardar_ultima(self._fecha, pendientes)
            self.buscadas.emit(len(pendientes), self.ultima)

    def _llenar(self, lista):
        self.lista = lista
        self.hechos &= {id(a) for a in lista}
        self.t.blockSignals(True)
        self.t.clearSelection()     # la seleccion era por numero de fila: con otra lista no vale
        self.t.setRowCount(len(lista))
        for i, a in enumerate(lista):
            grande = _salto_grande(a)
            nombre = celda(a.nombre, check=a.marcado and not grande, tooltip=a.id)
            # el mosaico con la inicial ya, el icono del programa cuando se lea (en otro hilo)
            iconos_app.pedir(nombre, a.icono, a.nombre, TAM_ICONO)
            self.t.setItem(i, 0, nombre)
            self.t.setItem(i, 1, celda(a.version, color=tema.SECUNDARIO))
            flecha = celda("→", color=tema.SECUNDARIO)
            flecha.setTextAlignment(Qt.AlignCenter)
            self.t.setItem(i, 2, flecha)
            nueva = celda(a.disponible, color=tema.TEXTO,
                          tooltip=f"{a.version} → {a.disponible}"
                          + (". Salto grande de versión." if grande else ""))
            nueva.setFont(tema.fuente(tema.T_CUERPO, 600))
            self.t.setItem(i, 3, nueva)
            if id(a) in self.hechos:
                self.t.setItem(i, 4, self._celda_resultado(True, "Actualizado"))
                self._fijar_hecho(i)
            else:
                aviso = a.aviso or ("Cambio grande de versión: puede cambiar el aspecto o las "
                                    "opciones del programa." if grande else "")
                it = celda(aviso, tooltip=aviso, color=tema.AMBAR)
                if aviso:
                    it.setIcon(efectos.icono("aviso", tema.AVISO, 16))
                self.t.setItem(i, 4, it)
        self.t.blockSignals(False)
        self._bloquear(False)
        self.b_actualizar.setText("Actualizar")
        self._datos()
        self._contar()
        if lista:
            self.pila.setCurrentIndex(0)
            self.barra_lista.show()
        else:
            self._mostrar_vacio("Programas al día", "")
        self.libre("")       # la tarjeta de arriba ya da la cifra

    def _iconos_listos(self, lista):
        """Llegaron los iconos de la lista guardada: se ponen en las filas que siguen en pantalla."""
        llegados = {id(a) for a in lista}
        try:
            for i, a in enumerate(self.lista):
                it = self.t.item(i, 0)
                if a.icono and it is not None and id(a) in llegados:
                    iconos_app.pedir(it, a.icono, a.nombre, TAM_ICONO)
        except RuntimeError:        # la pagina ya se cerro
            pass

    @staticmethod
    def _celda_resultado(ok: bool, texto: str):
        it = celda(texto, tooltip=texto, color=tema.VERDE if ok else tema.ROJO)
        it.setIcon(efectos.icono("palomita" if ok else "aviso", tema.OK if ok else tema.ERROR, 16))
        return it

    def _elegir(self, titulo: str, pregunta: str, si: str) -> list:
        """Las filas seleccionadas, tras confirmar con sus nombres. Vacio si no hay o se cancela."""
        elegidos = self._resto()
        if not elegidos:
            informar(self, titulo, "Selecciona los programas en la lista (Ctrl+clic para "
                     "varios).")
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
                                "Se restauran en Herramientas > Elementos conservados.",
                                "Nunca actualizar")
        if not elegidos:
            return
        historial.conservar([(a.clave, f"No actualizar: {a.nombre}", "Actualizar programas")
                             for a in elegidos])
        self._quitar(elegidos)
        self._guardar_lista()
        self.libre(f"{len(elegidos)} programas ya no se proponen.")

    def saltar(self):
        elegidos = self._elegir("Saltar versión", "Estos programas no se proponen hasta que salga "
                                "una versión posterior.", "Saltar versión")
        if not elegidos:
            return
        actualizador.saltar_version(elegidos)
        self._quitar(elegidos)
        self._guardar_lista()
        self.libre(f"Versión omitida en {len(elegidos)} programas.")

    def reglas(self):
        from .dialogos import DialogoReglasActualizar
        if DialogoReglasActualizar(self).exec():
            pol = actualizador.politicas()
            self._llenar(actualizador.filtrar(self.lista, pol))
            self._guardar_lista()
            if pol.get("automatico"):
                from ..core import programada
                if not programada.frecuencia():
                    informar(self, REGLAS, "Cambios guardados. Para que se actualicen solos, falta "
                             "activar el mantenimiento automático.")

    def actualizar(self):
        elegidos = self._marcados()
        if not elegidos or not preguntar(
                self, "Actualizar", f"Se van a actualizar {len(elegidos)} programas. Algunos se "
                "cierran durante la instalación. Guarda tu trabajo antes.", si="Actualizar"):
            return
        self._bloquear(True)
        self.ocupado("Actualizando…")
        self._avance(f"Actualizando 1 de {len(elegidos)}…", 0, len(elegidos))
        en_fondo(lambda avisar: actualizador.actualizar(elegidos, avisar), self._hecho, self._fallo,
                 self._paso, ocupado="Actualización de programas")

    def _hecho(self, resultados):
        self._avance()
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
                it.setText("Actualizado" if ok else texto)
                it.setToolTip(texto)
                it.setForeground(QColor(tema.VERDE if ok else tema.ROJO))
                it.setIcon(efectos.icono("palomita" if ok else "aviso", tema.OK if ok else tema.ERROR, 16))
                if ok:
                    self._fijar_hecho(i)
        self.t.blockSignals(False)
        self._bloquear(False)
        self._datos()
        self._contar()
        self._guardar_lista()
        self.libre(f"{bien} de {len(resultados)} programas actualizados.")
        if bien < len(resultados):
            informar(self, "Actualizar", "Algunos no se actualizaron. El motivo está en la columna "
                     "«Resultado o aviso». Lo más común: el programa estaba abierto.")

    def _fallo(self, texto):
        self._avance()
        self._bloquear(False)
        if not self.lista:
            self._mostrar_vacio("winget no respondió", "Revisa tu conexión a internet o vuelve a "
                                "intentar en unos minutos; winget puede estar ocupado.")
        self._datos()
        self.mostrar_fallo(texto)
