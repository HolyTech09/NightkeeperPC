"""Mi equipo: ficha de la PC, salud de la bateria y estado de Windows Update (solo lectura).

Aspecto «Bento amable»: arriba una fila de tarjetas (la protagonista con la RAM y un resumen amable,
y tres chicas: encendida, por instalar y almacenamiento), luego la bateria si la hay, la ficha en
filas de 44 px y Windows Update con su lista o un estado vacio con el buho."""
from __future__ import annotations

import os
import re
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QSizePolicy,
                               QVBoxLayout, QWidget)

from ..core import equipo, sistema
from . import efectos, tema
from .comunes import (Cifra, EstadoVacio, MosaicoIcono, Pagina, Tarjeta, boton, celda, en_fondo, informar,
                      tabla)

# color de letra (titulos, cifras) y de relleno (anillo, puntos) segun equipo.nivel_bateria
_TEXTO_NIVEL = {"bien": tema.OK_TEXTO, "gastada": tema.AVISO_TEXTO, "cambiar": tema.ERROR_TEXTO}
_RELLENO_NIVEL = {"bien": tema.OK, "gastada": tema.AVISO, "cambiar": tema.ERROR}


def _coma(texto: str) -> str:
    """«1.5 TB» -> «1,5 TB»: los numeros se escriben con coma decimal, como en el Panel."""
    return texto.replace(".", ",")


class _Dato(QWidget):
    """Un dato de la ficha: etiqueta tenue y su valor (se puede seleccionar y copiar).
    `vertical=False`: fila de 44 px con la etiqueta a la izquierda y una raya fina debajo.
    `vertical=True`: etiqueta arriba y valor abajo (los datos de Windows Update)."""

    def __init__(self, etiqueta: str, vertical: bool = False):
        super().__init__()
        self.ultima = False
        self.vertical = vertical
        c = QVBoxLayout(self) if vertical else QHBoxLayout(self)
        c.setContentsMargins(0, 0, 0, 0) if vertical else c.setContentsMargins(0, 11, 0, 11)
        c.setSpacing(2 if vertical else 16)
        self.etiqueta = QLabel(etiqueta)
        self.etiqueta.setObjectName("tenue")
        self.valor = QLabel("—")
        self.valor.setWordWrap(True)
        self.valor.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.valor.setCursor(Qt.IBeamCursor)
        self.valor.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.valor.setMinimumWidth(10)
        if vertical:
            self.valor.setObjectName("fuerte")
        else:
            self.setMinimumHeight(44)
            self.etiqueta.setFixedWidth(118)
        c.addWidget(self.etiqueta, 0, Qt.AlignTop)
        c.addWidget(self.valor, 1)

    def poner(self, texto: str, color: str = "", tooltip: str = "") -> None:
        self.valor.setText(texto or "—")
        self.valor.setStyleSheet(f"color: {color};" if color else "")
        self.valor.setToolTip(tooltip)

    def paintEvent(self, _):
        if self.vertical or self.ultima:
            return
        p = QPainter(self)
        p.setPen(QColor(tema.LINEA))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)


class _Mini(Tarjeta):
    """Tarjeta chica del bento: mosaico pastel, que es y la cifra con su explicacion."""

    def __init__(self, icono: str, seccion: str, titulo: str, tooltip: str = ""):
        super().__init__(relleno=18)
        self.capa.setSpacing(4)
        self.mosaico = MosaicoIcono(icono, seccion, 40)
        self.capa.addWidget(self.mosaico)
        self.capa.addSpacing(6)
        self.titulo = QLabel(titulo)
        self.titulo.setObjectName("tenue")
        self.capa.addWidget(self.titulo)
        self.cifra = Cifra("—", "", tema.T_CIFRA_M)
        self.cifra.texto.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.capa.addWidget(self.cifra)
        self.capa.addStretch(1)
        self.setToolTip(tooltip)


class _MedidorBateria(efectos.Medidor):
    """El anillo toma el color del nivel de equipo.nivel_bateria (80 % y 50 %), no los cortes de
    Medidor (70 % y 40 %), para que coincida con el titulo y la tarjeta."""

    def color(self) -> str:
        return _RELLENO_NIVEL.get(equipo.nivel_bateria(round(self.valor)), tema.ACENTO)


class PaginaEquipo(Pagina):
    def __init__(self):
        super().__init__("Mi equipo",
                         "Lo que tiene tu PC por dentro y cómo va Windows Update. "
                         "Aquí solo miro: no cambio nada.",
                         seccion="equipo")
        self.ficha: equipo.Ficha | None = None
        self.cargado = False
        self._leyendo = False
        self._buscando = False
        self._pend_en_linea = False      # la lista viene de preguntar a Windows Update ahora

        # ---------------- bento de arriba: la protagonista y tres chicas
        bento = QHBoxLayout()
        bento.setSpacing(0)                 # el hueco de 16 px lo dejan las sombras de las tarjetas
        self.heroe = Tarjeta(relleno=22)
        self.heroe.capa.setSpacing(2)
        self.h_caption = QLabel("Tu PC")
        self.h_caption.setObjectName("rotulo")
        self.h_modelo = QLabel("Leyendo los datos de tu PC…")
        self.h_modelo.setObjectName("fuerte")
        self.h_modelo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.h_cifra = Cifra("—", "", tema.T_CIFRA_L)
        self.h_cifra.texto.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.h_partes = QLabel("")
        self.h_partes.setObjectName("tenue")
        self.h_partes.setWordWrap(True)
        self.h_partes.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.h_partes.hide()
        self.h_resumen = QLabel("Un momento, en unos segundos te digo cómo está.")
        self.h_resumen.setTextFormat(Qt.RichText)
        self.h_resumen.setWordWrap(True)
        self.h_resumen.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.heroe.capa.addWidget(self.h_caption)
        self.heroe.capa.addWidget(self.h_modelo)
        self.heroe.capa.addSpacing(4)
        self.heroe.capa.addWidget(self.h_cifra)
        self.heroe.capa.addWidget(self.h_partes)
        self.heroe.capa.addSpacing(8)
        self.heroe.capa.addWidget(self.h_resumen)
        self.heroe.capa.addStretch(1)
        bento.addWidget(self.heroe, 2)

        self.m_encendida = _Mini("reloj", "equipo", "Encendida",
                                 "Tiempo desde que se prendió o reinició la PC.")
        self.m_wu = _Mini("actualizar", "actualizar", "Por instalar",
                          "Actualizaciones de Windows que faltan por instalar.")
        self.m_discos = _Mini("espacio", "espacio", "Almacenamiento",
                              "Lo que suman tus discos, como lo dice el fabricante.")
        for m in (self.m_encendida, self.m_wu, self.m_discos):
            bento.addWidget(m, 1)
        self.capa.addLayout(bento)

        # ---------------- bateria (solo si hay)
        self.caja_bat = Tarjeta(relleno=20)
        fila = QHBoxLayout()
        fila.setSpacing(20)
        self.medidor = _MedidorBateria(96, 7, alto_es_bueno=True)
        fila.addWidget(self.medidor, 0, Qt.AlignVCenter)
        textos = QVBoxLayout()
        textos.setSpacing(4)
        self.bat_caption = QLabel("Batería")
        self.bat_caption.setObjectName("tenue")
        self.bat_titulo = QLabel("")
        self.bat_titulo.setObjectName("encabezado")
        self.bat_titulo.setWordWrap(True)
        self.bat_detalle = QLabel("")
        self.bat_detalle.setWordWrap(True)
        self.bat_nota = QLabel("")
        self.bat_nota.setObjectName("tenue")
        self.bat_nota.setWordWrap(True)
        textos.addStretch(1)
        for w in (self.bat_caption, self.bat_titulo, self.bat_detalle, self.bat_nota):
            w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            textos.addWidget(w)
        textos.addStretch(1)
        fila.addLayout(textos, 1)
        self.caja_bat.capa.addLayout(fila)
        self.caja_bat.hide()
        self.capa.addWidget(self.caja_bat)

        # ---------------- Windows Update
        caja_wu = Tarjeta(relleno=20)
        caja_wu.capa.setSpacing(10)
        caja_wu.setStyleSheet(f"QFrame#mini {{ background: {tema.SUPERFICIE_SUAVE}; border: none; "
                              f"border-radius: {tema.RADIO}px; }}")
        self.b_buscar = boton("Buscar ahora", principal=True, icono="lupa")
        self.b_buscar.setToolTip("Pregunta a los servidores de Microsoft qué falta instalar. Tarda de "
                                 "medio minuto a unos minutos. Solo busca: no descarga ni instala nada.")
        self.b_buscar.setEnabled(False)
        self.b_abrir_wu = boton("Abrir Windows Update")
        self.b_abrir_wu.setToolTip("Abre Windows Update en Configuración, para instalar, pausar o reanudar.")
        caja_wu.capa.addLayout(self._titulo("Windows Update", self.b_buscar, self.b_abrir_wu))
        estado = QGridLayout()
        estado.setHorizontalSpacing(10)
        estado.setVerticalSpacing(10)
        self.w: dict[str, _Dato] = {}
        for i, (clave, etiqueta) in enumerate((("reinicio", "Reinicio pendiente"), ("pausa", "En pausa"),
                                                ("instalada", "Última instalación"),
                                                ("revisada", "Última búsqueda"))):
            mini = QFrame()
            mini.setObjectName("mini")
            cm = QVBoxLayout(mini)
            cm.setContentsMargins(14, 10, 14, 10)
            self.w[clave] = _Dato(etiqueta, vertical=True)
            cm.addWidget(self.w[clave])
            estado.addWidget(mini, 0, i)
            estado.setColumnStretch(i, 1)
        self.w["revisada"].setToolTip("La última vez que Windows buscó actualizaciones por su cuenta.")
        caja_wu.capa.addLayout(estado)

        self.caja_avisos = QFrame()
        self.caja_avisos.setObjectName("aviso")
        ca = QVBoxLayout(self.caja_avisos)
        ca.setContentsMargins(16, 10, 16, 10)
        self.avisos = QLabel("")
        self.avisos.setWordWrap(True)
        self.avisos.setTextFormat(Qt.RichText)
        self.avisos.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        ca.addWidget(self.avisos)
        self.caja_avisos.hide()
        caja_wu.capa.addWidget(self.caja_avisos)

        self.origen_pend = QLabel("")
        self.origen_pend.setObjectName("tenue")
        self.origen_pend.setWordWrap(True)
        self.origen_pend.hide()
        caja_wu.capa.addWidget(self.origen_pend)
        self.t = tabla(["Actualización pendiente", "Tipo", "Descarga"], estirar=0)
        self.t.setSortingEnabled(True)
        self.t.setMinimumHeight(140)
        self.t.hide()
        caja_wu.capa.addWidget(self.t, 1)
        self.vacio = EstadoVacio("Revisando Windows Update…", "Un momento: estoy leyendo lo que sabe Windows.",
                                 mascota=64)
        self.vacio.layout().setContentsMargins(16, 8, 16, 8)
        self.vacio.setMinimumHeight(150)
        self.vacio.accion.connect(self._buscar)
        caja_wu.capa.addWidget(self.vacio, 1)
        self.capa.addWidget(caja_wu, 1)

        # ---------------- ficha
        caja = Tarjeta(relleno=20)
        caja.capa.setSpacing(6)
        self.b_copiar = boton("Copiar ficha")
        self.b_copiar.setToolTip("Copia la ficha como texto, para pegarla en un foro o un correo de soporte.")
        self.b_copiar.setEnabled(False)
        self.b_releer = boton("Volver a leer", fantasma=True, icono="actualizar")
        self.b_releer.setToolTip("Lee otra vez los datos del equipo y de Windows Update.")
        caja.capa.addLayout(self._titulo("Ficha del equipo", self.b_copiar, self.b_releer))
        self.msg_ficha = QLabel("Leyendo los datos del equipo… tarda unos segundos.")
        self.msg_ficha.setObjectName("tenue")
        self.msg_ficha.setWordWrap(True)
        self.msg_ficha.setMinimumHeight(44)
        caja.capa.addWidget(self.msg_ficha)
        self.rejilla = QWidget()
        g = QHBoxLayout(self.rejilla)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(32)
        self.d: dict[str, _Dato] = {}
        izquierda = (("equipo", "Equipo"), ("windows", "Windows"), ("cpu", "Procesador"),
                     ("ram", "Memoria RAM"), ("gpu", "Gráfica"))
        derecha = (("placa", "Placa base"), ("bios", "BIOS"), ("discos", "Discos"),
                   ("encendida", "Encendida desde"))
        for lista in (izquierda, derecha):
            columna = QVBoxLayout()
            columna.setSpacing(0)
            for clave, etiqueta in lista:
                self.d[clave] = _Dato(etiqueta)
                columna.addWidget(self.d[clave])
            self.d[lista[-1][0]].ultima = True
            columna.addStretch(1)
            g.addLayout(columna, 1)
        self.rejilla.hide()
        caja.capa.addWidget(self.rejilla)
        self.capa.addWidget(caja)
        self.terminar_capa()

        self._bajo = False
        self._mirando_padre = False

        self.b_releer.clicked.connect(self.cargar)
        self.b_copiar.clicked.connect(self._copiar)
        self.b_buscar.clicked.connect(self._buscar)
        self.b_abrir_wu.clicked.connect(self._abrir_wu)

    @staticmethod
    def _titulo(texto: str, *derecha) -> QHBoxLayout:
        """Titulo de tarjeta (19 px, minusculas normales) con sus botones a la derecha."""
        fila = QHBoxLayout()
        fila.setSpacing(8)
        t = QLabel(texto)
        t.setObjectName("encabezado")
        fila.addWidget(t)
        fila.addStretch(1)
        for w in derecha:
            fila.addWidget(w)
        return fila

    # ------------------------------------------------------------ alto
    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._acomodar_alto()

    def eventFilter(self, obj, e):
        from PySide6.QtCore import QEvent
        if obj is self.parentWidget() and e.type() == QEvent.Resize:
            self._acomodar_alto()
        return super().eventFilter(obj, e)

    def _acomodar_alto(self):
        """En ventanas bajas el bento de arriba se compacta (sin mosaicos ni linea de piezas) para que
        Windows Update asome sin desplazar. Se mira el alto del visor, no el de la pagina."""
        padre = self.parentWidget()
        if padre is not None and not self._mirando_padre:
            self._mirando_padre = True
            padre.installEventFilter(self)
        bajo = (padre.height() if padre is not None else self.height()) < 700
        if bajo == self._bajo:
            return
        self._bajo = bajo
        self.heroe.relleno(16 if bajo else 22)
        self.h_caption.setVisible(not bajo)
        self.h_partes.setVisible(not bajo and bool(self.h_partes.text()))
        for m in (self.m_encendida, self.m_wu, self.m_discos):
            m.relleno(14 if bajo else 18)
            m.mosaico.setVisible(not bajo)
        self.layout().setContentsMargins(24, 2 if bajo else 6, 24, 6 if bajo else 16)

    # ------------------------------------------------------------ carga
    def showEvent(self, e):
        super().showEvent(e)
        if not self.cargado:
            self.cargado = True
            self.cargar()
        elif self.ficha and self.ficha.encendido_desde:
            self._poner_encendida(datetime.now())
            self._poner_resumen()

    def cargar(self):
        if self._leyendo:
            return
        self._leyendo = True
        self.b_releer.setEnabled(False)
        self.b_buscar.setEnabled(False)
        if self.ficha is None:
            self.msg_ficha.setText("Leyendo los datos del equipo… tarda unos segundos.")
            self.msg_ficha.setStyleSheet("")
            self.msg_ficha.setToolTip("")
            self.msg_ficha.show()
            self.h_modelo.setText("Leyendo los datos de tu PC…")
            self.h_resumen.setText("Un momento, en unos segundos te digo cómo está.")
            self.vacio.poner("Revisando Windows Update…", "Un momento: estoy leyendo lo que sabe Windows.", "")
            self.vacio.show()
        self.ocupado("Leyendo los datos del equipo…")
        en_fondo(lambda _: equipo.leer_ficha(), self._llenar, self._fallo_ficha)

    def _fallo_ficha(self, texto: str):
        self._leyendo = False
        self.b_releer.setEnabled(True)
        self.b_buscar.setEnabled(not self._buscando)
        self.libre("No se pudieron leer los datos.")
        if self.ficha is None:
            self.msg_ficha.setText(texto.split("\n\nDetalle:")[0] + " Pulsa «Volver a leer» para intentarlo otra vez.")
            self.msg_ficha.setToolTip(texto)
            self.msg_ficha.setStyleSheet(f"color: {tema.ERROR_TEXTO};")
            self.msg_ficha.show()
            self.h_modelo.setText("No pude leer los datos")
            self.h_resumen.setText(_punto(tema.ERROR, "Algo falló al preguntarle a Windows. Pulsa "
                                                      "«Volver a leer» para intentarlo otra vez."))
            if not self._buscando:
                self.vacio.poner("Sin datos de Windows Update",
                                 "Pulsa «Buscar ahora» para preguntarle directamente.", "")
        else:
            informar(self, "Mi equipo", texto, error=True)

    def _llenar(self, f: equipo.Ficha):
        self._leyendo = False
        anterior = self.ficha
        self.ficha = f
        ahora = f.leida or datetime.now()
        self.b_releer.setEnabled(True)
        self.b_copiar.setEnabled(True)
        self.b_buscar.setEnabled(not self._buscando)
        self.msg_ficha.hide()
        self.rejilla.show()

        self.d["equipo"].poner(equipo.texto_equipo(f) + (" (portátil)" if f.portatil else ""))
        self.d["windows"].poner(equipo.texto_windows(f))
        self.d["cpu"].poner(equipo.texto_cpu(f))
        modulos = "\n".join(f"{m.ranura or 'Módulo'}: {equipo.tamano_ram(m.capacidad)} {m.tipo} "
                            f"{m.velocidad or ''} {m.fabricante}".replace("  ", " ").strip()
                            for m in f.modulos)
        self.d["ram"].poner(equipo.texto_ram(f), tooltip=modulos)
        self.d["gpu"].etiqueta.setText("Gráficas" if len(f.graficas) > 1 else "Gráfica")
        self.d["gpu"].poner("\n".join(equipo.texto_grafica(g) for g in f.graficas))
        self.d["placa"].poner(f.placa)
        self.d["bios"].poner(equipo.texto_bios(f))
        self.d["discos"].poner("\n".join(equipo.texto_disco(x) for x in f.discos))
        self._poner_encendida(ahora)
        self._poner_heroe(f)
        self._poner_discos(f)

        self._poner_bateria(f.bateria)
        self._poner_wu(f, ahora)
        # una busqueda en linea reciente vale mas que la ultima revision guardada de Windows
        if self._pend_en_linea and anterior is not None and anterior.pendientes is not None:
            f.pendientes = anterior.pendientes
        if not self._buscando:
            self._poner_pendientes(f.pendientes, en_linea=self._pend_en_linea)
        self._poner_resumen()
        self.libre(f"Leído a las {ahora:%H:%M}.")

    def _poner_heroe(self, f: equipo.Ficha):
        modelo = equipo.texto_equipo(f)
        self.h_caption.setText("Tu portátil" if f.portatil else "Tu PC")
        self.h_modelo.setText(modelo if modelo != "—" else "Tu equipo")
        self.h_modelo.setToolTip(modelo)
        self.h_cifra.poner(equipo.tamano_ram(f.ram_total) if f.ram_total else "—", "de memoria RAM")
        self.h_cifra.setToolTip(equipo.texto_ram(f))
        partes = [_cpu_corto(f.cpu), " ".join(p for p in (f.windows, f.version) if p)]
        self.h_partes.setText(" · ".join(p for p in partes if p))
        self.h_partes.setToolTip(equipo.texto_cpu(f))
        self.h_partes.setVisible(not self._bajo and bool(self.h_partes.text()))

    def _poner_discos(self, f: equipo.Ficha):
        total = sum(x.tamano for x in f.discos)
        n = len(f.discos)
        if not total:
            self.m_discos.cifra.poner("—", "sin datos de discos")
            return
        malos = [x for x in f.discos if x.salud and x.salud.lower() not in ("healthy", "0")]
        texto = f"en {n} disco{'s' if n != 1 else ''}"
        if malos:
            texto += f" · {len(malos)} con avisos"
        self.m_discos.cifra.poner(_coma(equipo.tamano_disco(total)), texto,
                                  color=tema.AVISO_TEXTO if malos else "")
        self.m_discos.setToolTip("\n".join(equipo.texto_disco(x) for x in f.discos))

    def _poner_encendida(self, ahora: datetime):
        f = self.ficha
        if not f:
            return
        texto = equipo.tiempo_encendido(f.encendido_desde, ahora)
        dias = (ahora - f.encendido_desde).days if f.encendido_desde else 0
        desde = (f"{equipo.fecha_corta(f.encendido_desde)}, {f.encendido_desde:%H:%M}"
                 if f.encendido_desde else "—")
        corto = desde.replace(f" {ahora.year},", ",")          # «8 dic, 19:54» si es de este año
        ayuda = f"Prendida o reiniciada por última vez el {desde}."
        if dias >= 7:
            ayuda += " Reiniciar de vez en cuando termina actualizaciones y libera memoria."
        self.d["encendida"].poner(f"{desde} ({texto})")
        self.m_encendida.cifra.poner(texto or "—", f"desde el {corto}" if f.encendido_desde else "",
                                     color=tema.AVISO_TEXTO if dias >= 7 else "")
        self.m_encendida.setToolTip(ayuda)

    def _poner_resumen(self):
        """La linea amable de la tarjeta protagonista: lo mas importante primero."""
        f = self.ficha
        if not f:
            return
        ahora = datetime.now()
        b = f.bateria
        n = len(f.pendientes) if f.pendientes is not None else 0
        dias = (ahora - f.encendido_desde).days if f.encendido_desde else 0
        if b and equipo.nivel_bateria(b.salud) == "cambiar":
            texto = (tema.ERROR, f"Conviene cambiar la batería: le queda {b.salud} % de su capacidad.")
        elif n:
            texto = (tema.AVISO, f"Hay {n} actualizaci{'ones' if n != 1 else 'ón'} de Windows por instalar.")
        elif f.wu.reinicio:
            texto = (tema.AVISO, "Windows espera un reinicio para terminar de actualizarse.")
        elif dias >= 7:
            texto = (tema.AVISO, f"Llevas {dias} días sin reiniciar. Un reinicio le sienta bien.")
        elif f.wu.pausa_hasta:
            texto = (tema.AVISO, "Tu PC está bien, pero las actualizaciones están en pausa.")
        else:
            texto = (tema.OK, "Todo en orden. Tu PC está al día.")
        self.h_resumen.setText(_punto(*texto))

    def _poner_bateria(self, b: equipo.Bateria | None):
        if not b:
            self.caja_bat.hide()
            return
        self.caja_bat.show()
        salud = b.salud
        nivel = equipo.nivel_bateria(salud)
        carga = f"Carga ahora: {b.carga} %." if b.carga is not None else ""
        if salud is None:
            self.medidor.poner(0, "?", "salud")
            self.bat_titulo.setText("No se sabe el desgaste")
            self.bat_titulo.setStyleSheet("")
            self.bat_detalle.setText("Windows no da la capacidad de fábrica de esta batería.")
            self.bat_nota.setText(carga)
            return
        self.medidor.poner(salud, f"{salud} %", "salud")
        titulos = {"bien": "La batería está bien",
                   "gastada": "La batería ya está gastada",
                   "cambiar": "Conviene cambiar la batería"}
        self.bat_titulo.setText(titulos[nivel])
        self.bat_titulo.setStyleSheet(f"color: {_TEXTO_NIVEL.get(nivel, tema.TEXTO)};")
        self.bat_detalle.setText(_coma(equipo.texto_bateria(b)))
        self.bat_nota.setText("Una batería nueva está al 100 %. Por debajo de 80 % dura bastante menos; por "
                              "debajo de 50 % conviene cambiarla. " + carga)

    def _poner_wu(self, f: equipo.Ficha, ahora: datetime):
        w = f.wu
        self.w["reinicio"].poner("Sí" if w.reinicio else "No", color=tema.AVISO_TEXTO if w.reinicio else "")
        pausa = equipo.texto_pausa(w.pausa_hasta, ahora)
        if w.pausa_hasta and w.pausa_de == "calidad":
            pausa += " (mensuales)"
        self.w["pausa"].poner(pausa, color=tema.AVISO_TEXTO if w.pausa_hasta else "")
        for clave, d in (("instalada", w.ultima_instalacion), ("revisada", w.ultima_busqueda)):
            self.w[clave].poner(f"{equipo.fecha_corta(d)} ({equipo.hace(d, ahora)})" if d else "—")
        avisos = equipo.avisos_wu(w, ahora)
        if avisos:
            hay_aviso = any(n == "aviso" for n, _ in avisos)
            self.caja_avisos.setObjectName("aviso" if hay_aviso else "banda")
            self.caja_avisos.style().unpolish(self.caja_avisos)
            self.caja_avisos.style().polish(self.caja_avisos)
            self.avisos.setText("<br>".join(_punto(tema.AVISO if n == "aviso" else tema.ACENTO, t)
                                            for n, t in avisos))
            self.caja_avisos.show()
        else:
            self.caja_avisos.hide()

    def _poner_pendientes(self, lista: list[equipo.Pendiente] | None, en_linea: bool):
        f = self.ficha
        ahora = datetime.now()
        if lista is None:
            self.t.hide()
            self.vacio.poner("No pude leer la lista",
                             "Pulsa «Buscar ahora» para preguntarle directamente a Windows Update.", "")
            self.vacio.show()
            self.origen_pend.hide()
            self.m_wu.cifra.poner("?", "no se pudo leer", color="")
            return
        if en_linea:
            self.origen_pend.setText(f"Según Windows Update, a las {ahora:%H:%M}.")
        else:
            cuando = f.wu.ultima_busqueda if f else None
            self.origen_pend.setText("Según la última búsqueda que hizo Windows"
                                     + (f" ({equipo.hace(cuando, ahora)})" if cuando else "")
                                     + ". «Buscar ahora» pregunta otra vez.")
        self.origen_pend.show()
        n = len(lista)
        self.m_wu.cifra.poner(str(n), "Windows está al día" if not n else
                              "en Windows Update",
                              color=tema.AVISO_TEXTO if n else "")
        if not lista:
            self.t.hide()
            self.vacio.poner("Windows está al día", "No hay actualizaciones pendientes. ¡Bien!", "")
            self.vacio.show()
            return
        self.vacio.hide()
        t = self.t
        t.setSortingEnabled(False)
        t.clearContents()
        t.setRowCount(n)
        for i, p in enumerate(lista):
            ayuda = p.titulo + (f"\nKB{p.kb}" if p.kb and p.kb not in p.titulo else "")
            if p.descargada:
                ayuda += "\nYa está descargada."
            t.setItem(i, 0, celda(p.titulo, tooltip=ayuda))
            tipo = p.categoria + (f" ({p.severidad})" if p.severidad else "")
            color = tema.AVISO_TEXTO if p.categoria in ("Seguridad", "Crítica") else ""
            t.setItem(i, 1, celda(tipo, color=color))
            t.setItem(i, 2, celda(f"hasta {_coma(sistema.tamano_legible(p.tamano))}" if p.tamano else "—",
                                  orden=p.tamano, derecha=True,
                                  tooltip="Lo más que puede descargar; casi siempre baja menos."))
        t.setSortingEnabled(True)
        t.sortItems(2, Qt.DescendingOrder)          # las mas pesadas primero
        # que se vean hasta 6 filas sin desplazar la tabla (encabezado + filas de 44 px)
        t.setMinimumHeight(t.horizontalHeader().height() + min(n, 6) * t.verticalHeader().defaultSectionSize() + 6)
        t.show()

    # ------------------------------------------------------------ acciones
    def _buscar(self):
        if self._buscando:
            return
        self._buscando = True
        self.b_buscar.setEnabled(False)
        self.b_buscar.setText("Buscando…")
        self.t.hide()
        self.vacio.poner("Preguntando a Windows Update…",
                         "Puede tardar unos minutos. Puedes seguir usando el programa mientras tanto.", "")
        self.vacio.show()
        self.ocupado("Preguntando a Windows Update…")
        en_fondo(lambda avisar: equipo.buscar_pendientes(avisar), self._buscado, self._fallo_busqueda,
                 lambda texto: self.estado.setText(str(texto)))

    def _fin_busqueda(self):
        self._buscando = False
        self.b_buscar.setText("Buscar ahora")
        self.b_buscar.setEnabled(not self._leyendo)

    def _buscado(self, lista):
        self._fin_busqueda()
        self._pend_en_linea = True
        if self.ficha:
            self.ficha.pendientes = lista
        self._poner_pendientes(lista, en_linea=True)
        self._poner_resumen()
        n = len(lista)
        self.libre("Windows está al día." if not n else
                   f"{n} actualización{'es' if n != 1 else ''} por instalar. Instálalas desde Windows Update.")

    def _fallo_busqueda(self, texto: str):
        self._fin_busqueda()
        self._poner_pendientes(self.ficha.pendientes if self.ficha else None, en_linea=self._pend_en_linea)
        self.mostrar_fallo(texto)

    def _copiar(self):
        if not self.ficha:
            return
        QApplication.clipboard().setText(equipo.ficha_texto(self.ficha))
        self.libre("Ficha copiada. Pégala donde la necesites con Ctrl+V.")
        self.b_copiar.setText("Copiada")
        QTimer.singleShot(2500, lambda: self.b_copiar.setText("Copiar ficha"))

    def _abrir_wu(self):
        try:
            os.startfile("ms-settings:windowsupdate")       # noqa: S606
        except OSError as e:
            informar(self, "Windows Update", f"No se pudo abrir Windows Update.\n\nDetalle: {e}", error=True)


def _html(t: str) -> str:
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _cpu_corto(cpu: str) -> str:
    """«AMD Ryzen 7 3700X 8-Core Processor» -> «AMD Ryzen 7 3700X» (sin el relleno del fabricante)."""
    cpu = re.sub(r"\s+(\d+|Six|Eight|Quad|Dual)-Core Processor$", "", (cpu or "").strip(), flags=re.I)
    cpu = re.sub(r"\s+with Radeon.*$|\s+CPU\s*@.*$|\(R\)|\(TM\)", "", cpu)
    return re.sub(r"\s{2,}", " ", cpu).strip()


def _punto(color: str, texto: str) -> str:
    """Texto en tinta con un punto de color de estado delante (el color no va en las letras)."""
    return f"<span style='color:{color}'>●</span>&nbsp; {_html(texto)}"
