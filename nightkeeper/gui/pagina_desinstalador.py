from __future__ import annotations

from PySide6.QtCore import Qt
import os

from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QDialog, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QMenu, QVBoxLayout)

from ..core import desinstalador as des
from ..core import monitor, perfil, rastreo, sistema
from . import tema
from .comunes import Pagina, boton, celda, chip, en_fondo, informar, preguntar, tabla

TIPOS_RESTO = {"carpeta": "Carpeta", "archivo": "Archivo", "registro": "Clave del registro", "acceso": "Acceso directo",
               "valor": "Valor del registro", "servicio": "Servicio", "tarea": "Tarea programada",
               "firewall": "Regla del firewall"}
ORDEN_TIPO = {"servicio": 0, "tarea": 1, "carpeta": 2, "archivo": 2, "acceso": 3, "registro": 4, "valor": 5,
              "firewall": 6}


class DialogoRestos(QDialog):
    """Lista de restos con casillas. Devuelve los marcados en `self.elegidos`.

    marcar: True/False marca o desmarca todo; None usa lo que sugiere cada resto."""

    def __init__(self, padre, titulo: str, nota: str, restos: list[des.Resto],
                 marcar: bool | None = None, aceptar: str = "Borrar lo marcado",
                 rechazar: str = "No borrar nada", peligro: bool = True, nombre: str | None = None,
                 conservar: bool = False):
        super().__init__(padre)
        self.setWindowTitle(titulo)
        self.resize(1180, 620)
        self.restos = sorted(restos, key=lambda r: (r.programa.lower(), ORDEN_TIPO.get(r.tipo, 9)))
        self.elegidos: list[des.Resto] = []
        capa = QVBoxLayout(self)
        capa.setContentsMargins(20, 18, 20, 16)
        t = QLabel(titulo)
        t.setObjectName("total")
        capa.addWidget(t)
        n = QLabel(nota)
        n.setWordWrap(True)
        n.setObjectName("subtitulo")
        capa.addWidget(n)
        self.nombre = None
        if nombre is not None:
            fila = QHBoxLayout()
            fila.addWidget(QLabel("Nombre del programa:"))
            self.nombre = QLineEdit(nombre)
            fila.addWidget(self.nombre, 1)
            capa.addLayout(fila)

        varios = len({r.programa for r in self.restos}) > 1
        columnas = (["Programa"] if varios else []) + ["Tipo", "Qué es", "Tamaño", "Confianza", "Por qué"]
        self.t = tabla(columnas, estirar=columnas.index("Qué es"))
        self.t.setRowCount(len(self.restos))
        self.col_check = 0
        for i, r in enumerate(self.restos):
            c = 0
            marcado = r.marcado if marcar is None else marcar
            if varios:
                self.t.setItem(i, c, celda(r.programa, check=marcado))
                c += 1
            tipo = celda(TIPOS_RESTO.get(r.tipo, r.tipo), check=None if varios else marcado)
            self.t.setItem(i, c, tipo)
            self.t.setItem(i, c + 1, celda(r.texto, tooltip=r.texto))
            self.t.setItem(i, c + 2, celda(sistema.tamano_legible(r.tamano) if r.tamano else "—",
                                           orden=r.tamano, derecha=True))
            self.t.setItem(i, c + 3, celda(r.texto_confianza, orden=-r.confianza, color=(
                tema.ROJO, tema.AMBAR, tema.VERDE, tema.VERDE)[r.confianza],
                tooltip="Qué tan seguro es que sea de este programa. Solo viene marcado desde «Alta»."))
            self.t.setItem(i, c + 4, celda(r.motivo, tooltip=r.motivo))
        from PySide6.QtWidgets import QHeaderView
        cab = self.t.horizontalHeader()
        ultima = len(columnas) - 1
        cab.setSectionResizeMode(ultima, QHeaderView.Interactive)
        cab.resizeSection(ultima, 300)
        if varios:
            cab.setSectionResizeMode(0, QHeaderView.Interactive)
            cab.resizeSection(0, 170)
        capa.addWidget(self.t, 1)

        self.cuenta = QLabel("")
        self.cuenta.setObjectName("tenue")
        botones = QHBoxLayout()
        todo, nada = boton("Marcar todo"), boton("Desmarcar todo")
        todo.clicked.connect(lambda: self._marcar(True))
        nada.clicked.connect(lambda: self._marcar(False))
        cancelar = boton(rechazar)
        borrar = boton(aceptar, peligro=peligro, principal=not peligro)
        cancelar.clicked.connect(self.reject)
        borrar.clicked.connect(self._aceptar)
        botones.addWidget(todo)
        botones.addWidget(nada)
        botones.addWidget(self.cuenta, 1)
        if conservar:
            b_cons = boton("Conservar los desmarcados")
            b_cons.setToolTip("Lo que esté desmarcado no se volverá a proponer.\n"
                              "Se puede devolver desde Herramientas → Lo que decidí conservar.")
            b_cons.clicked.connect(self._conservar)
            botones.addWidget(b_cons)
        botones.addWidget(cancelar)
        botones.addWidget(borrar)
        capa.addLayout(botones)
        self.t.itemChanged.connect(lambda *_: self._contar())
        self._contar()

    def _marcados(self) -> list[des.Resto]:
        return [r for i, r in enumerate(self.restos)
                if self.t.item(i, self.col_check).checkState() == Qt.Checked]

    def _contar(self):
        self.cuenta.setText(f"   {len(self._marcados())} de {len(self.restos)} marcados")

    def _marcar(self, si: bool):
        for i in range(self.t.rowCount()):
            self.t.item(i, self.col_check).setCheckState(Qt.Checked if si else Qt.Unchecked)

    def _conservar(self):
        from ..core import historial
        marcados = {id(r) for r in self._marcados()}
        resto = [r for r in self.restos if id(r) not in marcados]
        historial.conservar([(des.clave_resto(r), f"{TIPOS_RESTO.get(r.tipo, r.tipo)}: {r.texto}",
                              "Restos de programas ya borrados") for r in resto])
        self.cuenta.setText(f"   {len(resto)} guardados en «conservar»")
        for i in reversed(range(len(self.restos))):
            if id(self.restos[i]) not in marcados:
                self.t.removeRow(i)
                del self.restos[i]
        self._contar()

    def _aceptar(self):
        self.elegidos = self._marcados()
        if self.elegidos:
            self.accept()


class PaginaDesinstalador(Pagina):
    def __init__(self):
        super().__init__("Desinstalador",
                         "Quita programas con su propio desinstalador y rastrea lo que dejan: carpetas, "
                         "accesos, claves del registro, servicios, tareas programadas, componentes, "
                         "tipos de archivo y reglas del firewall.")
        self.programas: list[des.Programa] = []
        self.apps: list[des.Programa] = []
        self.con_bitacora: set[str] = set()
        self.cargado = False

        barra = QHBoxLayout()
        self.c_prog, self.c_apps = chip("Programas"), chip("Apps de la Tienda")
        self.c_prog.setChecked(True)
        grupo = QButtonGroup(self)
        grupo.addButton(self.c_prog)
        grupo.addButton(self.c_apps)
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText("Buscar por nombre o editor…")
        self.buscar.setClearButtonEnabled(True)
        self.b_viejos = boton("Restos de programas ya borrados")
        self.b_viejos.setToolTip("Busca en toda la PC restos de programas que se desinstalaron mal "
                                 "o hace tiempo")
        self.b_actualizar = boton("Actualizar")
        self.b_monitor = boton("Instalar con monitor")
        self.b_monitor.setToolTip("Elige un instalador: NightkeeperPC graba todo lo que instala para "
                                  "después poder quitarlo exacto")
        barra.addWidget(self.c_prog)
        barra.addWidget(self.c_apps)
        barra.addSpacing(8)
        barra.addWidget(self.buscar, 1)
        barra.addWidget(self.b_monitor)
        barra.addWidget(self.b_viejos)
        barra.addWidget(self.b_actualizar)
        self.capa.addLayout(barra)

        # aviso mientras el monitor espera a que termine una instalacion
        self.banda = QFrame()
        self.banda.setObjectName("banda")
        bl = QHBoxLayout(self.banda)
        bl.setContentsMargins(16, 10, 10, 10)
        self.banda_texto = QLabel("")
        self.banda_texto.setWordWrap(True)
        self.b_termino = boton("Ya terminó la instalación", principal=True)
        self.b_cancelar_monitor = boton("Cancelar")
        bl.addWidget(self.banda_texto, 1)
        bl.addWidget(self.b_cancelar_monitor)
        bl.addWidget(self.b_termino)
        self.banda.hide()
        self.capa.addWidget(self.banda)
        self.foto_antes = None
        self.instalador = ""

        self.t = tabla(["Nombre", "Editor", "Tamaño", "Instalado", "Versión"], estirar=0)
        self.t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.t.setSortingEnabled(True)
        self.t.setContextMenuPolicy(Qt.CustomContextMenu)
        self.capa.addWidget(self.t, 1)

        acciones = QHBoxLayout()
        self.resumen = QLabel("")
        self.resumen.setObjectName("tenue")
        self.resumen.setWordWrap(True)
        self.b_restos = boton("Solo buscar restos")
        self.b_forzar = boton("Desinstalación forzada")
        self.b_forzar.setToolTip("Para programas cuyo desinstalador no funciona o ya no existe: "
                                 "cierra el programa y borra todo lo suyo")
        self.b_desinstalar = boton("Desinstalar", principal=True)
        acciones.addWidget(self.resumen, 1)
        acciones.addWidget(self.b_restos)
        acciones.addWidget(self.b_forzar)
        acciones.addWidget(self.b_desinstalar)
        self.capa.addLayout(acciones)
        self.terminar_capa()

        self.c_prog.toggled.connect(lambda _: self._llenar())
        self.buscar.textChanged.connect(self._filtrar)
        self.b_actualizar.clicked.connect(self.cargar)
        self.b_desinstalar.clicked.connect(self.desinstalar)
        self.b_restos.clicked.connect(self.solo_restos)
        self.b_forzar.clicked.connect(self.forzar)
        self.b_viejos.clicked.connect(self.restos_viejos)
        self.b_monitor.clicked.connect(self.monitorear)
        self.b_termino.clicked.connect(self.terminar_monitor)
        self.b_cancelar_monitor.clicked.connect(self.cancelar_monitor)
        self.t.doubleClicked.connect(lambda *_: self.desinstalar())
        self.t.customContextMenuRequested.connect(self._menu)
        self.t.itemSelectionChanged.connect(self._seleccion)
        self._seleccion()

    def showEvent(self, e):
        super().showEvent(e)
        if not self.cargado:
            self.cargado = True
            self.cargar()

    # ------------------------------------------------------------ lista
    def cargar(self):
        self.ocupado("Leyendo programas instalados…")
        self.b_actualizar.setEnabled(False)

        def trabajo(_):
            progs = des.listar_programas()
            try:
                apps = des.listar_apps_tienda()
            except Exception:     # noqa: BLE001
                apps = []
            marcas = set()
            for b in monitor.bitacoras():
                marcas |= {b.clave.lower(), b.programa.lower()}
            return progs, apps, marcas - {""}

        en_fondo(trabajo, self._cargado, self._fallo)

    def _cargado(self, datos):
        self.programas, self.apps, self.con_bitacora = datos
        self.b_actualizar.setEnabled(True)
        self.libre("")
        self._llenar()

    def _lista_actual(self) -> list[des.Programa]:
        return self.programas if self.c_prog.isChecked() else self.apps

    def _llenar(self):
        lista = self._lista_actual()
        self.t.setSortingEnabled(False)
        self.t.clearContents()
        self.t.setRowCount(len(lista))
        for i, p in enumerate(lista):
            con_bitacora = p.clave.lower() in self.con_bitacora or p.nombre.lower() in self.con_bitacora
            nombre = celda(("◉  " if con_bitacora else "") + p.nombre,
                           tooltip=("Instalado con el monitor: se sabe exactamente qué quitar\n"
                                    if con_bitacora else "") + (p.ubicacion or p.nombre))
            nombre.setData(Qt.UserRole, p)
            self.t.setItem(i, 0, nombre)
            self.t.setItem(i, 1, celda(p.editor))
            self.t.setItem(i, 2, celda(sistema.tamano_legible(p.tamano) if p.tamano else "—",
                                       orden=p.tamano, derecha=True))
            self.t.setItem(i, 3, celda(p.fecha or "—", orden=p.fecha or ""))
            self.t.setItem(i, 4, celda(p.version))
        self.t.setSortingEnabled(True)
        self.t.sortItems(0, Qt.AscendingOrder)
        self._filtrar(self.buscar.text())
        self._seleccion()

    def _filtrar(self, texto: str):
        texto = texto.lower().strip()
        for i in range(self.t.rowCount()):
            p = self.t.item(i, 0).data(Qt.UserRole)
            visible = not texto or texto in p.nombre.lower() or texto in p.editor.lower()
            self.t.setRowHidden(i, not visible)

    def _elegidos(self) -> list[des.Programa]:
        filas = sorted({ix.row() for ix in self.t.selectionModel().selectedRows()})
        return [self.t.item(f, 0).data(Qt.UserRole) for f in filas if not self.t.isRowHidden(f)]

    def _seleccion(self):
        n = len(self._elegidos())
        self.b_desinstalar.setEnabled(n >= 1)
        self.b_desinstalar.setText(f"Desinstalar {n} programas" if n > 1 else "Desinstalar")
        self.b_restos.setEnabled(n == 1)
        self.b_forzar.setEnabled(n == 1 and self.c_prog.isChecked())
        lista = self._lista_actual()
        total = sum(p.tamano for p in lista)
        tipo = "programas" if self.c_prog.isChecked() else "apps"
        texto = f"{len(lista)} {tipo}" + (f" · {sistema.tamano_legible(total)}" if total else "")
        if n > 1:
            texto += f" · {n} seleccionados"
        else:
            texto += " · Ctrl+clic o Mayús+clic para elegir varios"
        self.resumen.setText(texto)

    def _menu(self, pos):
        elegidos = self._elegidos()
        if not elegidos:
            return
        m = QMenu(self)
        m.addAction(self.b_desinstalar.text(), self.desinstalar)
        if len(elegidos) == 1:
            p = elegidos[0]
            m.addAction("Solo buscar restos", self.solo_restos)
            if p.tipo == "escritorio":
                m.addAction("Desinstalación forzada", self.forzar)
            if p.ubicacion:
                m.addAction("Abrir carpeta de instalación",
                            lambda: sistema.abrir_en_explorador(p.ubicacion))
        m.exec(self.t.viewport().mapToGlobal(pos))

    def _bloquear(self, si: bool):
        for w in (self.t, self.b_desinstalar, self.b_restos, self.b_forzar, self.b_actualizar,
                  self.b_viejos, self.b_monitor, self.c_prog, self.c_apps):
            w.setEnabled(not si)
        if not si:
            self._seleccion()

    def _fallo(self, texto):
        self._bloquear(False)
        self.mostrar_fallo(texto)

    # ------------------------------------------------------------ desinstalar (uno o varios)
    def desinstalar(self):
        progs = self._elegidos()
        if not progs:
            return
        if len(progs) == 1:
            texto = (f"¿Desinstalar «{progs[0].nombre}»?\n\nSe abrirá su desinstalador; síguelo hasta "
                     "el final. Después NightkeeperPC rastreará los restos.")
        else:
            texto = (f"¿Desinstalar estos {len(progs)} programas?\n\n"
                     + "\n".join(f"•  {p.nombre}" for p in progs[:15])
                     + ("\n…" if len(progs) > 15 else "")
                     + "\n\nSe abrirán sus desinstaladores uno tras otro. Al final verás los restos "
                     "de todos juntos.")
        if not preguntar(self, "Desinstalar", texto, si="Desinstalar"):
            return
        self._bloquear(True)
        self.ocupado("Desinstalando…")

        def trabajo(avisar):
            quitados, siguen, errores = [], [], []
            for i, p in enumerate(progs, 1):
                avisar(f"({i}/{len(progs)}) Desinstalando {p.nombre}… "
                       "termina los pasos en la ventana de su desinstalador")
                try:
                    des.desinstalar(p)
                    (quitados if des.esperar_desinstalacion(p, 30) else siguen).append(p)
                except Exception as e:     # noqa: BLE001
                    errores.append(f"{p.nombre}: {e}")
                    siguen.append(p)
            avisar("Rastreando restos…")
            indice = rastreo.indice()
            restos = []
            for p in quitados:
                restos += des.buscar_restos(p, indice)
            for p in siguen:            # siguen instalados: se muestran pero sin marcar
                for r in des.buscar_restos(p, indice):
                    r.marcado = False
                    r.motivo = "Sigue instalado · " + r.motivo
                    restos.append(r)
            return quitados, siguen, errores, restos

        en_fondo(trabajo, self._tras_desinstalar, self._fallo, lambda t: self.estado.setText(t))

    def _tras_desinstalar(self, datos):
        quitados, siguen, errores, restos = datos
        self._bloquear(False)
        aviso = ""
        if siguen:
            aviso = ("Siguen instalados (tal vez cancelaste el desinstalador): "
                     + ", ".join(p.nombre for p in siguen) + ". Sus restos aparecen sin marcar. ")
        if errores:
            aviso += "\n" + "\n".join(errores)
        nombres = ", ".join(p.nombre for p in quitados) or "ningún programa"
        if not restos:
            self.libre("No quedaron restos.")
            informar(self, "Listo", f"Se desinstaló {nombres} y no quedaron restos.\n{aviso}".strip())
            self.cargar()
            return
        titulo = (f"Restos de {quitados[0].nombre}" if len(quitados) == 1 and not siguen
                  else f"Restos de {len(quitados) + len(siguen)} programas")
        self._mostrar_restos(titulo, aviso + _NOTA_RESTOS, restos, None, "Desinstalación")

    # ------------------------------------------------------------ restos de uno
    def solo_restos(self):
        progs = self._elegidos()
        if len(progs) != 1:
            return
        p = progs[0]
        self._bloquear(True)
        self.ocupado(f"Rastreando restos de {p.nombre}…")
        en_fondo(lambda _: (des.sigue_instalado(p), des.buscar_restos(p)),
                 lambda r: self._restos_de(p, *r), self._fallo)

    def _restos_de(self, p, instalado, restos):
        self._bloquear(False)
        if not restos:
            self.libre(f"No se encontraron restos de {p.nombre}.")
            return
        if instalado:
            nota = ("Ojo: el programa sigue instalado. Si borras esto lo estarás quitando a la "
                    "fuerza, sin su desinstalador. Por eso nada viene marcado.")
        else:
            nota = _NOTA_RESTOS
        self._mostrar_restos(f"Restos de {p.nombre}", nota, restos, False if instalado else None,
                             p.nombre)

    def forzar(self):
        progs = self._elegidos()
        if len(progs) != 1:
            return
        p = progs[0]
        if not preguntar(self, "Desinstalación forzada",
                         f"Se cerrará «{p.nombre}» si está abierto y se buscará todo lo suyo para "
                         "borrarlo sin usar su desinstalador.\n\nÚsalo solo si el desinstalador normal "
                         "no funciona. Antes se crea un punto de restauración. ¿Continuar?",
                         si="Continuar"):
            return
        self._bloquear(True)
        self.ocupado(f"Rastreando todo lo de {p.nombre}…")

        def trabajo(avisar):
            restos = des.buscar_restos(p)
            avisar("Cerrando el programa…")
            cerrados = des.cerrar_procesos(des.carpetas_de(restos))
            return cerrados, restos

        en_fondo(trabajo, lambda r: self._forzado(p, *r), self._fallo,
                 lambda t: self.estado.setText(t))

    def _forzado(self, p, cerrados, restos):
        self._bloquear(False)
        if not restos:
            self.libre(f"No se encontró nada de {p.nombre}.")
            return
        nota = ("Desinstalación forzada: todo viene marcado. Los servicios se detienen y borran, las "
                "carpetas van a la papelera y el registro se respalda antes.")
        if cerrados:
            nota += f" Se cerraron: {', '.join(cerrados)}."
        self._mostrar_restos(f"Quitar a la fuerza {p.nombre}", nota, restos, True, p.nombre)

    # ------------------------------------------------------------ restos viejos
    def restos_viejos(self):
        self._bloquear(True)
        self.ocupado("Buscando restos de programas ya borrados…")
        en_fondo(lambda avisar: des.buscar_restos_antiguos(avisar), self._viejos, self._fallo,
                 lambda t: self.estado.setText(t))

    def _viejos(self, restos):
        self._bloquear(False)
        if not restos:
            self.libre("No se encontraron restos de programas ya borrados.")
            informar(self, "Restos", "Todo limpio: no hay restos de programas ya borrados.")
            return
        nota = ("Cosas que apuntan a programas que ya no existen. Lo seguro viene marcado; lo "
                "dudoso (carpetas con archivos, servicios y tareas) no: revísalo antes de marcarlo.")
        self._mostrar_restos("Restos de programas ya borrados", nota, restos, None,
                             "restos antiguos")

    # ------------------------------------------------------------ borrar
    def _mostrar_restos(self, titulo, nota, restos, marcar, nombre_respaldo):
        d = DialogoRestos(self, titulo, nota, restos, marcar,
                          conservar=nombre_respaldo == "restos antiguos")
        if d.exec() != QDialog.Accepted:
            self.libre("No se borró ningún resto.")
            self.cargar()
            return
        elegidos = d.elegidos
        self._bloquear(True)
        self.ocupado("Borrando restos…")

        def trabajo(avisar):
            if any(r.tipo not in ("carpeta", "acceso") for r in elegidos):
                avisar("Creando punto de restauración…")
                sistema.crear_punto_restauracion(f"NightkeeperPC: {nombre_respaldo}"[:60])
            if any(r.tipo == "servicio" for r in elegidos):
                avisar("Cerrando programas que usan esas carpetas…")
                des.cerrar_procesos(des.carpetas_de(elegidos))
            avisar("Borrando restos…")
            return des.eliminar_restos(elegidos, nombre_respaldo)

        en_fondo(trabajo, self._restos_borrados, self._fallo, lambda t: self.estado.setText(t))

    def _restos_borrados(self, r: des.ResultadoRestos):
        self._bloquear(False)
        for p in self.programas:          # las bitacoras de programas que ya no estan sobran
            if (p.clave.lower() in self.con_bitacora or p.nombre.lower() in self.con_bitacora) \
                    and not des.sigue_instalado(p):
                monitor.borrar_bitacora(p)
        self.libre(f"Se borraron {r.borrados} restos.")
        texto = f"Se borraron {r.borrados} restos."
        if r.respaldo:
            texto += f"\n\nRespaldo del registro (doble clic para restaurarlo):\n{r.respaldo}"
        if r.fallidos:
            texto += f"\n\nNo se pudieron borrar {len(r.fallidos)}:\n" + "\n".join(r.fallidos[:10])
        informar(self, "Restos", texto, error=bool(r.fallidos) and not r.borrados)
        self.cargar()
    # ------------------------------------------------------------ monitor de instalacion
    def monitorear(self):
        archivo, _ = QFileDialog.getOpenFileName(
            self, "Elige el instalador", str(perfil.carpeta("Downloads")),
            "Instaladores (*.exe *.msi);;Todos los archivos (*)")
        if not archivo:
            return
        self.instalador = archivo
        self._bloquear(True)
        self.ocupado("Tomando la foto del sistema antes de instalar…")
        en_fondo(lambda _: monitor.tomar_foto(), self._foto_lista, self._fallo)

    def _foto_lista(self, foto):
        self.foto_antes = foto
        self.libre("")
        try:
            os.startfile(self.instalador)        # noqa: S606 - abre el instalador como doble clic
        except OSError as e:
            self.foto_antes = None
            self._bloquear(False)
            informar(self, "No se pudo abrir", f"No se pudo abrir el instalador:\n{e}", error=True)
            return
        self.banda_texto.setText(
            f"<b>Grabando la instalación de {os.path.basename(self.instalador)}.</b><br>"
            "Instálalo normalmente. Cuando termine (y si se abre el programa, ciérralo), pulsa "
            "«Ya terminó la instalación». Evita instalar otras cosas mientras tanto.")
        self.banda.show()

    def cancelar_monitor(self):
        self.foto_antes = None
        self.banda.hide()
        self._bloquear(False)
        self.libre("Monitor cancelado.")

    def terminar_monitor(self):
        antes = self.foto_antes
        if antes is None:
            return
        self.banda.hide()
        self.ocupado("Comparando el sistema con la foto de antes…")
        en_fondo(lambda _: monitor.diferencia(antes, monitor.tomar_foto()), self._diferencia,
                 self._fallo)

    def _diferencia(self, datos):
        restos, programas = datos
        self.foto_antes = None
        self._bloquear(False)
        self.libre("")
        if not restos:
            informar(self, "Monitor", "El instalador no dejó cambios que se puedan grabar. "
                     "Tal vez todavía no terminaba o se canceló.")
            return
        nombre = programas[0].nombre if programas else \
            os.path.splitext(os.path.basename(self.instalador))[0]
        nota = ("Esto es lo que creó el instalador. Desmarca lo que no sea de este programa (por "
                "ejemplo, algo que otro programa guardó al mismo tiempo) y pulsa «Guardar bitácora». "
                "Al desinstalarlo, NightkeeperPC usará esta lista para quitarlo exacto.")
        d = DialogoRestos(self, "Lo que se instaló", nota, restos, True, aceptar="Guardar bitácora",
                          rechazar="Descartar", peligro=False, nombre=nombre)
        if d.exec() != QDialog.Accepted:
            return
        nombre = (d.nombre.text().strip() if d.nombre else "") or nombre
        clave = programas[0].clave if programas else ""
        archivo = monitor.guardar_bitacora(nombre, clave, self.instalador, d.elegidos)
        self.libre(f"Bitácora guardada: {len(d.elegidos)} elementos de {nombre}.")
        informar(self, "Monitor", f"Bitácora guardada con {len(d.elegidos)} elementos.\n\n{archivo}")
        self.cargar()


_NOTA_RESTOS = ("Revisa la lista y desmarca lo que quieras conservar (por ejemplo, la configuración "
                "si vas a reinstalarlo). Las carpetas van a la papelera; el registro, los servicios y "
                "las tareas se respaldan antes en Documentos\\NightkeeperPC.")
