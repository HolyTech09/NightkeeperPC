"""Mi equipo: ficha de la PC, salud de la bateria y estado de Windows Update (solo lectura)."""
from __future__ import annotations

import os
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QSizePolicy,
                               QVBoxLayout)

from ..core import equipo, sistema
from . import efectos, tema
from .comunes import Pagina, boton, celda, en_fondo, informar, tabla

COLORES = tema.seccion("equipo")       # fucsia: (principal, secundario, texto encima)

_COLOR_NIVEL = {"bien": tema.VERDE, "gastada": tema.AMBAR, "cambiar": tema.ROJO}


def _grupo(titulo: str, *derecha) -> QHBoxLayout:
    """Titulo de una tarjeta en el color de la seccion, una raya y botones a la derecha."""
    fila = QHBoxLayout()
    fila.setSpacing(8)
    t = QLabel(titulo.upper())
    t.setObjectName("seccion")
    t.setStyleSheet(f"color: {COLORES[0]};")
    fila.addWidget(t)
    linea = QFrame()
    linea.setFixedHeight(1)
    linea.setMinimumWidth(12)
    linea.setStyleSheet(f"background: {tema.rgba(COLORES[0], 0.16)}; border: none;")
    fila.addWidget(linea, 1, Qt.AlignVCenter)
    for w in derecha:
        fila.addWidget(w)
    return fila


def _tarjeta() -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("tarjeta")
    c = QVBoxLayout(f)
    c.setContentsMargins(18, 14, 18, 16)
    c.setSpacing(10)
    return f, c


class _Dato(QFrame):
    """Etiqueta chica en mayusculas y su valor debajo (se puede seleccionar y copiar)."""

    def __init__(self, etiqueta: str):
        super().__init__()
        c = QVBoxLayout(self)
        c.setContentsMargins(0, 0, 0, 0)
        c.setSpacing(2)
        self.etiqueta = QLabel(etiqueta.upper())
        self.etiqueta.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {tema.TENUE}; "
                                    "letter-spacing: 1px;")
        self.valor = QLabel("—")
        self.valor.setWordWrap(True)
        self.valor.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.valor.setStyleSheet(f"color: {tema.TEXTO}; font-size: 13px;")
        self.valor.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        c.addWidget(self.etiqueta)
        c.addWidget(self.valor)

    def poner(self, texto: str, color: str = "", tooltip: str = "") -> None:
        self.valor.setText(texto or "—")
        self.valor.setStyleSheet(f"color: {color or tema.TEXTO}; font-size: 13px;")
        self.valor.setToolTip(tooltip)


class _MedidorBateria(efectos.Medidor):
    """El anillo toma el color del nivel de equipo.nivel_bateria (80 % y 50 %), no los cortes de
    Medidor (70 % y 40 %), para que coincida con el titulo y la cabecera."""

    def color(self) -> str:
        return _COLOR_NIVEL.get(equipo.nivel_bateria(round(self.valor)), self.colores[0])


class PaginaEquipo(Pagina):
    def __init__(self):
        super().__init__("Mi equipo",
                         "Qué tiene tu PC por dentro, cómo está la batería y si Windows tiene "
                         "actualizaciones pendientes. Aquí solo se lee: no se cambia nada.",
                         seccion="equipo")
        self.ficha: equipo.Ficha | None = None
        self.cargado = False
        self._leyendo = False
        self._buscando = False
        self._pend_en_linea = False      # la lista viene de preguntar a Windows Update ahora

        # ---------------- ficha
        caja, c = _tarjeta()
        self.b_copiar = boton("Copiar ficha")
        self.b_copiar.setToolTip("Copia la ficha como texto, para pegarla en un foro o un correo de soporte.")
        self.b_copiar.setEnabled(False)
        self.b_releer = boton("Volver a leer")
        c.addLayout(_grupo("Ficha del equipo", self.b_copiar, self.b_releer))
        self.msg_ficha = QLabel("Leyendo los datos del equipo…")
        self.msg_ficha.setObjectName("tenue")
        self.msg_ficha.setWordWrap(True)
        c.addWidget(self.msg_ficha)
        self.rejilla = QFrame()
        g = QHBoxLayout(self.rejilla)
        g.setContentsMargins(0, 2, 0, 0)
        g.setSpacing(28)
        self.d = {}
        izquierda = ("equipo", "Equipo"), ("windows", "Windows"), ("cpu", "Procesador"),                     ("ram", "Memoria RAM"), ("gpu", "Gráfica")
        derecha = ("placa", "Placa base"), ("bios", "BIOS"), ("discos", "Discos"),                   ("encendida", "Encendida desde")
        for lista in (izquierda, derecha):
            columna = QVBoxLayout()
            columna.setSpacing(12)
            for clave, etiqueta in lista:
                self.d[clave] = _Dato(etiqueta)
                columna.addWidget(self.d[clave])
            columna.addStretch(1)
            g.addLayout(columna, 1)
        self.rejilla.hide()
        c.addWidget(self.rejilla)
        self.capa.addWidget(caja)

        # ---------------- bateria (solo si hay)
        self.caja_bat, cb = _tarjeta()
        cb.addLayout(_grupo("Batería"))
        fila = QHBoxLayout()
        fila.setSpacing(18)
        self.medidor = _MedidorBateria(104, 9, colores=(COLORES[0], COLORES[1]), alto_es_bueno=True)
        fila.addWidget(self.medidor, 0, Qt.AlignVCenter)
        textos = QVBoxLayout()
        textos.setSpacing(4)
        self.bat_titulo = QLabel("")
        self.bat_titulo.setObjectName("total")
        self.bat_titulo.setWordWrap(True)
        self.bat_detalle = QLabel("")
        self.bat_detalle.setWordWrap(True)
        self.bat_nota = QLabel("")
        self.bat_nota.setObjectName("tenue")
        self.bat_nota.setWordWrap(True)
        for w in (self.bat_titulo, self.bat_detalle, self.bat_nota):
            w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            textos.addWidget(w)
        textos.addStretch(1)
        fila.addLayout(textos, 1)
        cb.addLayout(fila)
        self.caja_bat.hide()
        self.capa.addWidget(self.caja_bat)

        # ---------------- Windows Update
        caja_wu, cw = _tarjeta()
        self.b_buscar = boton("Buscar ahora", principal=True)
        self.b_buscar.setToolTip("Pregunta a los servidores de Microsoft qué falta instalar. Tarda de "
                                 "medio minuto a unos minutos. Solo busca: no descarga ni instala nada.")
        self.b_buscar.setEnabled(False)
        self.b_abrir_wu = boton("Abrir Windows Update")
        self.b_abrir_wu.setToolTip("Abre Windows Update en Configuración, para instalar, pausar o reanudar.")
        cw.addLayout(_grupo("Windows Update", self.b_buscar, self.b_abrir_wu))
        estado = QGridLayout()
        estado.setHorizontalSpacing(28)
        estado.setVerticalSpacing(8)
        self.w = {}
        for i, (clave, etiqueta) in enumerate((("reinicio", "Reinicio pendiente"), ("pausa", "En pausa"),
                                                ("instalada", "Última instalación"),
                                                ("revisada", "Última búsqueda de Windows"))):
            self.w[clave] = _Dato(etiqueta)
            estado.addWidget(self.w[clave], 0, i, Qt.AlignTop)
            estado.setColumnStretch(i, 1)
        cw.addLayout(estado)
        self.avisos = QLabel("")
        self.avisos.setWordWrap(True)
        self.avisos.setTextFormat(Qt.RichText)
        self.avisos.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.avisos.setStyleSheet(f"background: {tema.rgba(tema.AMBAR, 0.08)}; border: 1px solid "
                                  f"{tema.rgba(tema.AMBAR, 0.35)}; border-radius: 10px; padding: 8px 12px;")
        self.avisos.hide()
        cw.addWidget(self.avisos)
        self.origen_pend = QLabel("")
        self.origen_pend.setObjectName("tenue")
        self.origen_pend.setWordWrap(True)
        cw.addWidget(self.origen_pend)
        self.t = tabla(["Actualización pendiente", "Tipo", "Descarga"], estirar=0)
        self.t.setSortingEnabled(True)
        self.t.setMinimumHeight(130)
        self.t.hide()
        cw.addWidget(self.t, 1)
        self.vacio = QLabel("")
        self.vacio.setAlignment(Qt.AlignCenter)
        self.vacio.setWordWrap(True)
        self.vacio.setObjectName("tenue")
        self.vacio.setMinimumHeight(56)
        self.vacio.setStyleSheet(f"border: 1px dashed {tema.BORDE_PUNTEADO}; border-radius: 12px; "
                                 "padding: 10px;")
        cw.addWidget(self.vacio, 1)
        self.capa.addWidget(caja_wu, 1)
        self.terminar_capa()

        c1 = COLORES[0]
        self.cabecera.dato("encendida", "–", "encendida", color=c1,
                           tooltip="Tiempo desde que se prendió o reinició la PC.")
        self.cabecera.dato("ram", "–", "RAM", color=tema.SUAVE, tooltip="Memoria RAM instalada.")
        self.cabecera.dato("wu", "–", "por instalar", color=tema.SUAVE,
                           tooltip="Actualizaciones de Windows que faltan por instalar.")

        self.b_releer.clicked.connect(self.cargar)
        self.b_copiar.clicked.connect(self._copiar)
        self.b_buscar.clicked.connect(self._buscar)
        self.b_abrir_wu.clicked.connect(self._abrir_wu)

    # ------------------------------------------------------------ carga
    def showEvent(self, e):
        super().showEvent(e)
        if not self.cargado:
            self.cargado = True
            self.cargar()
        elif self.ficha and self.ficha.encendido_desde:
            self._poner_encendida(datetime.now())

    def cargar(self):
        if self._leyendo:
            return
        self._leyendo = True
        self.b_releer.setEnabled(False)
        self.b_buscar.setEnabled(False)
        if self.ficha is None:
            self.msg_ficha.setText("Leyendo los datos del equipo… (unos segundos)")
            self.msg_ficha.setStyleSheet("")
            self.msg_ficha.show()
            self.vacio.setText("Revisando Windows Update…")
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
            self.msg_ficha.setStyleSheet(f"color: {tema.ROJO};")
            self.msg_ficha.show()
            self.vacio.setText("Sin datos de Windows Update.")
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
        self.d["gpu"].etiqueta.setText("GRÁFICAS" if len(f.graficas) > 1 else "GRÁFICA")
        self.d["gpu"].poner("\n".join(equipo.texto_grafica(g) for g in f.graficas))
        self.d["placa"].poner(f.placa)
        self.d["bios"].poner(equipo.texto_bios(f))
        self.d["discos"].poner("\n".join(equipo.texto_disco(x) for x in f.discos))
        self._poner_encendida(ahora)
        self.cabecera.dato("ram", equipo.tamano_ram(f.ram_total) if f.ram_total else "–", "RAM")

        self._poner_bateria(f.bateria)
        self._poner_wu(f, ahora)
        # una busqueda en linea reciente vale mas que la ultima revision guardada de Windows
        if self._pend_en_linea and anterior is not None and anterior.pendientes is not None:
            f.pendientes = anterior.pendientes
        if not self._buscando:
            self._poner_pendientes(f.pendientes, en_linea=self._pend_en_linea)
        self.libre(f"Leído a las {ahora:%H:%M}.")

    def _poner_encendida(self, ahora: datetime):
        f = self.ficha
        if not f:
            return
        texto = equipo.tiempo_encendido(f.encendido_desde, ahora)
        dias = (ahora - f.encendido_desde).days if f.encendido_desde else 0
        color = tema.AMBAR if dias >= 7 else COLORES[0]
        desde = (f"{equipo.fecha_corta(f.encendido_desde)}, {f.encendido_desde:%H:%M}"
                 if f.encendido_desde else "—")
        ayuda = f"Prendida o reiniciada por última vez el {desde}."
        if dias >= 7:
            ayuda += " Reiniciar de vez en cuando termina actualizaciones y libera memoria."
        self.d["encendida"].poner(f"{desde} ({texto})")
        self.cabecera.dato("encendida", texto, "encendida", color=color, tooltip=ayuda)

    def _poner_bateria(self, b: equipo.Bateria | None):
        if not b:
            self.caja_bat.hide()
            self.cabecera.quitar_dato("bateria")
            return
        self.caja_bat.show()
        salud = b.salud
        nivel = equipo.nivel_bateria(salud)
        color = _COLOR_NIVEL.get(nivel, tema.SUAVE)
        carga = f"Carga ahora: {b.carga} %." if b.carga is not None else ""
        if salud is None:
            self.medidor.poner(0, "?", "salud")
            self.bat_titulo.setText("No se sabe el desgaste")
            self.bat_titulo.setStyleSheet("")
            self.bat_detalle.setText("Windows no da la capacidad de fábrica de esta batería.")
            self.bat_nota.setText(carga)
            self.cabecera.quitar_dato("bateria")
            return
        self.medidor.poner(salud, f"{salud} %", "salud")
        titulos = {"bien": "La batería está bien",
                   "gastada": "La batería ya está gastada",
                   "cambiar": "Conviene cambiar la batería"}
        self.bat_titulo.setText(titulos[nivel])
        self.bat_titulo.setStyleSheet(f"color: {color};")
        self.bat_detalle.setText(equipo.texto_bateria(b))
        self.bat_nota.setText("Una batería nueva está al 100 %. Por debajo de 80 % dura bastante menos; por "
                              "debajo de 50 % conviene cambiarla. " + carga)
        self.cabecera.dato("bateria", f"{salud} %", "batería", color=color,
                           tooltip="Capacidad que le queda a la batería comparada con la de fábrica.")

    def _poner_wu(self, f: equipo.Ficha, ahora: datetime):
        w = f.wu
        self.w["reinicio"].poner("Sí" if w.reinicio else "No", color=tema.AMBAR if w.reinicio else "")
        pausa = equipo.texto_pausa(w.pausa_hasta, ahora)
        if w.pausa_hasta and w.pausa_de == "calidad":
            pausa += " (mensuales)"
        self.w["pausa"].poner(pausa, color=tema.AMBAR if w.pausa_hasta else "")
        for clave, d in (("instalada", w.ultima_instalacion), ("revisada", w.ultima_busqueda)):
            self.w[clave].poner(f"{equipo.fecha_corta(d)} ({equipo.hace(d, ahora)})" if d else "—")
        avisos = equipo.avisos_wu(w, ahora)
        if avisos:
            hay_aviso = any(n == "aviso" for n, _ in avisos)
            color = tema.AMBAR if hay_aviso else COLORES[0]
            self.avisos.setStyleSheet(f"background: {tema.rgba(color, 0.08)}; border: 1px solid "
                                      f"{tema.rgba(color, 0.35)}; border-radius: 10px; padding: 8px 12px;")
            self.avisos.setText("<br>".join(f"<span style='color:{tema.AMBAR if n == 'aviso' else COLORES[0]}'>"
                                            f"●</span>&nbsp; {_html(t)}" for n, t in avisos))
            self.avisos.show()
        else:
            self.avisos.hide()

    def _poner_pendientes(self, lista: list[equipo.Pendiente] | None, en_linea: bool):
        f = self.ficha
        ahora = datetime.now()
        if lista is None:
            self.t.hide()
            self.vacio.setText("No se pudo leer la lista de Windows Update. Pulsa «Buscar ahora» para "
                               "preguntarle directamente.")
            self.vacio.show()
            self.origen_pend.setText("")
            self.cabecera.dato("wu", "?", "por instalar", color=tema.SUAVE)
            return
        if en_linea:
            self.origen_pend.setText(f"Según Windows Update, a las {ahora:%H:%M}.")
        else:
            cuando = f.wu.ultima_busqueda if f else None
            self.origen_pend.setText("Según la última búsqueda que hizo Windows"
                                     + (f" ({equipo.hace(cuando, ahora)})" if cuando else "")
                                     + ". «Buscar ahora» pregunta otra vez.")
        n = len(lista)
        self.cabecera.dato("wu", str(n), "por instalar", color=tema.AMBAR if n else tema.VERDE)
        if not lista:
            self.t.hide()
            self.vacio.setText("Windows está al día: no hay actualizaciones pendientes.")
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
            color = tema.AMBAR if p.categoria in ("Seguridad", "Crítica") else ""
            t.setItem(i, 1, celda(tipo, color=color))
            t.setItem(i, 2, celda(f"hasta {sistema.tamano_legible(p.tamano)}" if p.tamano else "—",
                                  orden=p.tamano, derecha=True,
                                  tooltip="Lo más que puede descargar; casi siempre baja menos."))
        t.setSortingEnabled(True)
        t.show()

    # ------------------------------------------------------------ acciones
    def _buscar(self):
        if self._buscando:
            return
        self._buscando = True
        self.b_buscar.setEnabled(False)
        self.b_buscar.setText("Buscando…")
        self.t.hide()
        self.vacio.setText("Preguntando a Windows Update… puede tardar unos minutos. Puedes seguir "
                           "usando el programa mientras tanto.")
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
        from PySide6.QtCore import QTimer
        QTimer.singleShot(2500, lambda: self.b_copiar.setText("Copiar ficha"))

    def _abrir_wu(self):
        try:
            os.startfile("ms-settings:windowsupdate")       # noqa: S606
        except OSError as e:
            informar(self, "Windows Update", f"No se pudo abrir Windows Update.\n\nDetalle: {e}", error=True)


def _html(t: str) -> str:
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
