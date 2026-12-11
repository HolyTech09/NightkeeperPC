# Auditoría de NightkeeperPC 1.8.0

76 problemas y cosas que faltan. Un segundo revisor, que no escribió el código, confirmó todos los bugs (llevan «✔ verificado»). Van ordenados de lo que más afecta a lo que menos y, a igual impacto, de lo más fácil a lo más difícil de arreglar.

## 1. Panel: se pueden lanzar dos análisis a la vez desde la ficha «Memoria RAM»

*bug · impacto alto · esfuerzo chico ✔ verificado* — `nightkeeper/gui/pagina_panel.py:442-449, 600-604, 624-628 (Ficha.revisando:107)`

**Qué pasa.** analizar() solo apaga b_arreglar. Los botones de las fichas se apagan uno por uno cuando llega su ('paso', clave). El paso «ram» llega después de recorrer todas las categorías de basura, y eso tarda. Mientras tanto, f_ram.boton sigue activo desde el análisis anterior. Al pulsar «Liberar» se llama liberar_ram(), y su _hecho() llama self.analizar() mientras el primer hilo sigue vivo. Además _hecho pone boton.poner(..., trabajando=False), así que también se puede pulsar ANALIZAR. Esto pasa más fácil en el re-análisis automático que corre después de cada limpieza.

**Cómo arreglarlo.** Al inicio de analizar(), recorrer self.fichas y llamar boton.setEnabled(False) (o revisando()) en todas. Añadir un flag self._analizando que hagan respetar limpiar_basura, liberar_ram, arreglar y _hecho, para no lanzar un segundo en_fondo mientras otro corre.

## 2. Con un reinicio pendiente, el mantenimiento se pospone de forma indefinida y el informe promete un reintento que no está configurado

*bug · impacto alto · esfuerzo chico ✔ verificado* — `nightkeeper/core/programada.py:124-137, 153-156 y 70-80; nightkeeper/core/informe.py:104-105`

**Qué pasa.** comprobar_antes() cancela toda la corrida si existe la clave RebootPending o la clave WindowsUpdate\Auto Update\RebootRequired. Con Inicio rápido activado (lo normal en Windows 10/11), «Apagar» no borra esas claves; solo un «Reiniciar» las borra. Hay usuarios que pasan semanas sin reiniciar. correr() devuelve 1 con el comentario «Windows la reintenta en la siguiente», e informe.texto() dice «Windows lo vuelve a intentar en la siguiente oportunidad». Pero programar() no configura RestartOnFailure (RestartCount/RestartInterval), así que el siguiente intento es el siguiente periodo: una semana o un mes después, con el mismo resultado. Además, la lista de procesos de 'ocupado' incluye TiWorker y msiexec. TiWorker corre en el Mantenimiento automático de Windows, que se dispara con la PC inactiva, que es la misma condición RunOnlyIfIdle que espera esta tarea.

**Cómo arreglarlo.** Con un reinicio pendiente, saltar solo las categorías que lo requieren (windows_update, entrega) y anotar el motivo en 'saltadas', en lugar de cancelar la corrida completa. Agregar en el Set-ScheduledTask '$t.Settings.RestartCount = 3; $t.Settings.RestartInterval = "PT1H"' para que el «reintenta» sea cierto. Si TiWorker o msiexec están corriendo, esperar unos minutos y volver a comprobar antes de rendirse.

## 3. «Cerrar procesos» mata programas de carpetas que solo empiezan igual (VS Code mata VS Code Insiders) y en la desinstalación forzada usa restos no confirmados

*bug · impacto alto · esfuerzo chico ✔ verificado* — `nightkeeper/core/desinstalador.py:489 y 495; nightkeeper/gui/pagina_desinstalador.py:616`

**Qué pasa.** lista = ...c.rstrip("\\")...; después $p.Path.ToLower().StartsWith($x.ToLower()), sin el separador final. Con la carpeta 'C:\Program Files\Microsoft VS Code' también se matan con Stop-Process -Force los procesos de 'C:\Program Files\Microsoft VS Code Insiders\...' (y casos como 'App' frente a 'App Beta'). Además, en la desinstalación forzada, pagina_desinstalador.py:616 llama cerrar_procesos(carpetas_de(restos)) con TODOS los candidatos de buscar_restos(), también los de confianza baja o media que vienen desmarcados, antes de que el usuario revise la lista. Los cambios sin guardar de un programa ajeno se pierden.

**Cómo arreglarlo.** Comparar con el separador: $x = $x.TrimEnd('\') + '\' y usar StartsWith($x, [StringComparison]::OrdinalIgnoreCase). En el modo forzado, pasar solo los restos con confianza >= 2, o los que el usuario dejó marcados, y mostrar qué procesos se van a cerrar antes de hacerlo.

## 4. «A la papelera» borra para siempre, sin avisar, lo que no cabe en la papelera o lo que está en unidades sin papelera

*bug · impacto alto · esfuerzo chico ✔ verificado* — `nightkeeper/core/sistema.py:114-125 (lo usan desinstalador.py:574 y duplicados.py:215)`

**Qué pasa.** SHFileOperationW con FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_NOERRORUI | FOF_SILENT. Si un elemento es más grande que el tamaño máximo de la papelera (por defecto, alrededor del 5-10 % del volumen), o si está en una unidad de red o una USB sin papelera, el shell lo borra de forma permanente. Con FOF_NOCONFIRMATION no pregunta. Esto choca con lo que se promete: «las carpetas van a la papelera» (desinstalador.py:3-4) y «el resto va a la papelera» (duplicados.py:11). Casos reales: la carpeta %LOCALAPPDATA%\Google\Chrome (varios GB, coincide como resto de Chrome con confianza 2, marcada) y duplicados de video de varios GB.

**Cómo arreglarlo.** Agregar FOF_WANTNUKEWARNING (0x4000), que hace que el shell pregunte antes de borrar para siempre, o, mejor, comprobar antes el tamaño frente a SHQueryRecycleBin/BitBucket MaxCapacity y si la unidad tiene papelera, y pedir confirmación explícita en la GUI para los elementos que se borrarían para siempre. Otra opción: IFileOperation con FOFX_RECYCLEONDELETE, revisando el resultado de cada elemento.

## 5. La carpeta de instalación «segura» acepta Documentos, Descargas o Escritorio: puede mandar la carpeta entera a la papelera con confianza «Muy alta»

*bug · impacto alto · esfuerzo chico ✔ verificado* — `nightkeeper/core/desinstalador.py:309-320 y 332-333`

**Qué pasa.** _ubicacion_segura() solo prohíbe las bases (Program Files, AppData...), WINDIR y USERPROFILE, y las rutas con menos de 3 partes. Algunos instaladores registran InstallLocation con la carpeta desde donde se corrió el setup (por ejemplo, algunos MSI con SourceDir, portables o instaladores caseros), como 'C:\Users\X\Downloads' o 'C:\Users\X\Documents', o con un OneDrive raíz. Esas rutas pasan el filtro y se agregan como «Carpeta donde estaba instalado», que en Resto.confianza vale 3 y viene marcada por defecto.

**Cómo arreglarlo.** Agregar a 'prohibidas' perfil.carpeta() de Desktop, Documents, Downloads, Pictures, Music y Videos, %OneDrive%, %OneDriveCommercial% y las raíces de cualquier unidad. También rechazar las rutas que CONTIENEN alguna de ellas (si la ubicación es una carpeta ancestro), además de la igualdad exacta. Si la carpeta tiene archivos de usuario (.docx, .jpg...) que no salen en la bitácora del instalador, bajar la confianza a 1.

## 6. «Arreglar todo» del Panel ignora lo que el usuario desmarcó en Limpieza y vacía la Papelera sin decirlo

*bug · impacto alto · esfuerzo chico ✔ verificado* — `nightkeeper/gui/pagina_panel.py:284-285, 580-589, 607-609; core/limpieza.py:416-417`

**Qué pasa.** El Panel arma self.cats con limpieza.categorias() filtrando por c.marcada (el valor de fábrica), nunca con historial.marcas(). Limpieza (pagina_limpieza.py:135, 190) y la tarea programada (programada.py:158-166) sí respetan las marcas guardadas, y la programada además excluye la papelera (NUNCA_SOLAS). Papelera viene marcada de fábrica («Lo que se borre ya no se puede recuperar»). El aviso de confirmación solo dice «Se borrarán los archivos basura encontrados y se liberará la RAM».

**Cómo arreglarlo.** Que el Panel use las marcas efectivas, igual que configuracion._marcas_efectivas, y deje fuera la papelera como hace la programada (o la nombre aparte). En el diálogo, listar lo que se va a borrar, igual que Limpieza (pagina_limpieza.py:347), y decir explícitamente que la papelera no se puede recuperar.

## 7. Se promete un punto de restauración, pero si falla se instala o se borra igual sin avisar

*bug · impacto alto · esfuerzo chico ✔ verificado* — `nightkeeper/gui/pagina_drivers.py:526, 533; gui/pagina_desinstalador.py:607, 669; core/sistema.py:73-81`

**Qué pasa.** crear_punto_restauracion devuelve (ok, mensaje) con un texto pensado para el usuario («Puede que Protección del sistema esté apagada…»), pero las dos llamadas tiran el resultado y siguen con drivers.instalar() o con el borrado forzado. Además Windows solo crea un punto cada 24 h, y el mensaje de éxito («o ya había uno de hoy») nunca se muestra.

**Cómo arreglarlo.** Revisar ok. Si falla, preguntar «No se pudo crear el punto de restauración (Protección del sistema apagada). ¿Seguir sin él?». Si se reutilizó uno de hoy, decirlo en el informe final.

## 8. Con el Catálogo, todos los drivers vienen marcados, incluso los paquetes «— no instalado»

*ux · impacto alto · esfuerzo chico* — `nightkeeper/gui/pagina_drivers.py:473, 479-481, 520-527`

**Qué pasa.** celda(..., check=True) marca cada resultado sin importar la fuente ni si el paquete ya estaba instalado. Los «— no instalado» son, según su propio tooltip, complementos (extensiones, componentes de audio, panel del fabricante) que el usuario no tenía. El diálogo de instalar es el mismo para Windows Update y para el Catálogo, y no menciona que el Catálogo puede cambiar el driver personalizado del fabricante (OEM) del equipo.

**Cómo arreglarlo.** Con el Catálogo, que solo vengan marcados los que reemplazan una versión instalada del mismo proveedor, y que los «no instalado» vengan desmarcados. Añadir al diálogo una línea propia del Catálogo: «puede reemplazar el driver que puso el fabricante de tu laptop».

## 9. El resumen del Panel se corta y esconde el aviso de disco con problemas

*bug · impacto alto · esfuerzo chico ✔ verificado* — `nightkeeper/gui/pagina_panel.py:326-333, 385-396`

**Qué pasa.** self.resumen es un QLabel sin setWordWrap dentro de una fila con el botón «Ver historial». En las capturas a 1060x660 y a 150 % se lee «…13.6 GB en 1 limpieza» y falta «· última: …». poner_resumen() pega al final de ese mismo texto «⚠ Disco con aviso: … (Herramientas → Salud de los discos)», así que justo la alerta más importante queda fuera de la vista.

**Cómo arreglarlo.** Poner la alerta de disco en su propia etiqueta, en ámbar o rojo y con salto de línea (como ultima_auto), con un botón que lleve a Herramientas. Activar setWordWrap en el resumen.

## 10. El botón ANALIZAR del Panel se redibuja a 60 fps sin parar: unos 22-34% de un núcleo con la app en reposo

*rendimiento · impacto alto · esfuerzo chico* — `nightkeeper/gui/efectos.py:190-197 (BotonAnalisis.reloj.start(16) en __init__, _paso llama update()); paintEvent en efectos.py:216-260`

**Qué pasa.** Medido con un script que solo lee (psutil.cpu_times durante 10 s, la ventana real con QT_QPA_PLATFORM=windows): con el Panel visible y sin tocar nada usa 22.5% de un núcleo, con 623 ticks y 624 paints en 10 s. En offscreen da 34.0%. Al pasar a Limpieza baja a 3.3%, y con la ventana oculta en la bandeja a 1.6%, pero el timer sigue disparando 625 veces cada 10 s. El widget es translúcido (la ventana usa WA_TranslucentBackground), así que cada frame también repinta el fondo de Raiz que está detrás. Además cada frame dibuja dos gradientes, 60 líneas calculadas con math.cos/sin en Python y un bucle de QFontMetrics para ajustar el texto.

**Cómo arreglarlo.** Que el timer solo corra cuando hace falta: arrancarlo en showEvent y pararlo en hideEvent, y pausarlo cuando la ventana está minimizada u oculta en la bandeja. Cuando no está trabajando (self.trabajando False), bajar a 30 fps o menos, o quitar el giro y dejar solo el halo con QPropertyAnimation. Las 60 marcas y el tamaño de letra se pueden calcular una vez en un QPixmap guardado y rotarlo, en vez de hacer el trigonometría en cada frame. La app se queda horas en la bandeja vigilando la RAM, así que esto es lo que más se nota en la batería y los ventiladores.

## 11. El punto de restauración falla con nombres que llevan apóstrofo, y el error nunca se muestra

*bug · impacto alto · esfuerzo chico ✔ verificado* — `nightkeeper/core/sistema.py:76; nightkeeper/gui/pagina_desinstalador.py:669; nightkeeper/gui/pagina_drivers.py:533`

**Qué pasa.** sistema.py:76 arma f"Checkpoint-Computer -Description '{descripcion}' ..." sin escapar las comillas. Al desinstalar 'Sid Meier's Civilization' o 'Assassin's Creed', la descripción f"NightkeeperPC: {nombre_respaldo}" rompe el script de PowerShell y crear_punto_restauracion devuelve (False, ...). Además, pagina_desinstalador.py:669 y pagina_drivers.py:533 descartan el resultado: si el punto no se crea (por esto, o porque la Protección del sistema está apagada), se borran restos o se instalan drivers y el usuario cree que hay punto. El mensaje de éxito 'creado (o ya había uno de hoy)' tampoco distingue entre los dos casos.

**Cómo arreglarlo.** Escapar las comillas como ya hace actualizador.py:208 (str.replace("'", "''")). Revisar el resultado en los dos sitios: si falla, preguntar si seguir sin punto (el .reg del desinstalador sigue existiendo). Para un mensaje honesto, comparar con Get-ComputerRestorePoint | Select -Last 1 y decir 'creado ahora' o 'Windows reutiliza el de las HH:MM'.

## 12. La actualización automática ejecuta como administrador un instalador sin revisar hash ni firma

*seguridad · impacto alto · esfuerzo chico ✔ verificado* — `nightkeeper/core/version_nueva.py:73-90; nightkeeper/gui/ventana.py:347-350`

**Qué pasa.** bajar() valida el prefijo de la URL (https://github.com/HolyTech09/NightkeeperPC/releases/download/) y compara el tamaño. El tamaño viene de la misma respuesta de la API (elegir_instalador, línea 36), así que solo detecta descargas cortadas. No hay SHA-256 ni Authenticode (el exe no está firmado). El archivo queda en %TEMP% con un nombre predecible, que cualquier proceso del usuario puede escribir. Después ventana.py:349 hace subprocess.Popen([ruta]) desde el proceso elevado, sin otra revisión. Si alguien con permiso de escritura en el repo, o un token filtrado, sube un asset 'Instalar*.exe', ese asset se ejecuta como admin en todas las instalaciones. Entre la escritura y el Popen también queda un hueco de tiempo (TOCTOU: entre que se revisa el archivo y se usa, otro proceso puede cambiarlo) sobre %TEMP%.

**Cómo arreglarlo.** Leer el campo 'digest' (sha256:…) que la API de releases ya da por asset, calcular el SHA-256 mientras baja y abortar si no coincide. Bajar a una carpeta nueva creada con tempfile.mkdtemp() (con ACL del usuario) y no a un nombre fijo en %TEMP%. Cuando haya firma de código, revisar con WinVerifyTrust (o Get-AuthenticodeSignature) que el firmante sea el esperado antes del Popen.

## 13. Desinstalar NightkeeperPC deja puestas las políticas de privacidad y el estado del perfil de rendimiento

*bug · impacto alto · esfuerzo chico ✔ verificado* — `app.py:86-100 (_al_desinstalar); nightkeeper/core/privacidad.py:144-166; nightkeeper/core/rendimiento.py:323-338`

**Qué pasa.** _al_desinstalar solo quita la tarea programada y los programas retrasados. No llama a privacidad.aplicar({clave: False}), aunque privacidad.json guarda el valor anterior de cada ajuste. Así quedan políticas en HKLM\SOFTWARE\Policies, por ejemplo AllowTelemetry=0, y Configuración de Windows sigue diciendo 'Tu organización administra algunas opciones' después de quitar la app. Tampoco llama a rendimiento._restaurar. Si había un perfil activo, los servicios pausados, el plan de energía cambiado y las notificaciones apagadas se quedan así. El .iss tampoco tiene [UninstallDelete], y Documentos\NightkeeperPC con los respaldos se queda sin avisar.

**Cómo arreglarlo.** En _al_desinstalar, antes de terminar: revertir cada clave de privacidad._guardados() con aplicar({k: False}), y si cfg['estado'] no está vacío, llamar a rendimiento._restaurar. En el .iss, agregar una página o un mensaje al desinstalar que diga que en Documentos\NightkeeperPC quedan respaldos (.reg y drivers) y pregunte si se borran.

## 14. La tarea programada no puede arrancar cuando el administrador es otra cuenta (justo el caso que el código dice soportar)

*bug · impacto alto · esfuerzo medio ✔ verificado* — `nightkeeper/core/programada.py:30-38 y 58-61; construir_instalador.bat:8 (--uac-admin); nightkeeper/core/perfil.py:74-102`

**Qué pasa.** El .exe se empaqueta con --uac-admin, es decir, manifiesto requireAdministrator. Cuando un usuario estándar abre la app y escribe la contraseña de otra cuenta en el UAC, perfil.ajustar() llena USUARIO_REAL con ese usuario estándar. Entonces _cuenta() devuelve ese usuario y programar() crea la tarea con '/RU <usuario estándar> /IT /RL HIGHEST'. Para una cuenta estándar, HIGHEST da el mismo token limitado. Una tarea no puede mostrar el UAC, así que el .exe que exige administrador nunca arranca (ERROR_ELEVATION_REQUIRED 740 / 0x800702E4). El docstring de programada.py:1-4 dice que «lo de administrador se salta si esa cuenta no es administradora». Ese camino (correr(), línea 170) no se llega a ejecutar nunca, y no se escribe ningún informe, porque el proceso ni siquiera empieza.

**Cómo arreglarlo.** En programar(), si perfil.USUARIO_REAL no está vacío (o si la cuenta de /RU no es del grupo Administradores), hay dos salidas: (a) registrar la tarea con la cuenta de administrador que abrió la app y /RL HIGHEST, para que perfil.ajustar() siga apuntando al perfil del usuario de la sesión; o (b) lanzar un launcher asInvoker (por ejemplo, el mismo .exe con otro manifiesto, o pythonw con app.py) que corra solo las categorías sin admin. En los dos casos, después de crearla, leer 'schtasks /Query /TN ... /V' para revisar 'Last Result' y avisar si es 740.

## 15. StopOnIdleEnd mata la corrida a la mitad, también el instalador que winget lanzó, y no queda informe

*bug · impacto alto · esfuerzo medio ✔ verificado* — `nightkeeper/core/programada.py:76-79 y 184-200; nightkeeper/core/actualizador.py:268-281`

**Qué pasa.** La tarea usa RunOnlyIfIdle con StopOnIdleEnd=True. Si el usuario vuelve a la PC, el Programador de tareas termina el proceso. Como la tarea corre dentro de un job object, también mata a los hijos: el winget upgrade y el instalador .exe (Inno/NSIS) que winget lanzó con --silent, que quedan a medio copiar y el programa queda roto. informe.registrar() y historial.registrar() se llaman solo al final (líneas 184 y 200), así que una corrida interrumpida no deja ningún rastro en «Ver historial». Si el corte cae entre 'antes' y 'despues' de windows_update (limpieza.py:375-379), wuauserv y BITS quedan detenidos hasta que algo los arranque.

**Cómo arreglarlo.** Escribir la corrida por etapas: registrar {'inicio','en_curso':True} al empezar e ir actualizando la línea (o escribir una línea por etapa). En la fase de actualizar, usar StopOnIdleEnd=False, o lanzar winget en un proceso separado fuera del job, o comprobar GetLastInputInfo antes de cada paquete y parar con limpieza ordenada. Al arrancar, si la última corrida quedó 'en_curso', marcarla como «interrumpida».

## 16. El catálogo instala drivers hechos para otro OEM: la verificación del .inf no comprueba el SUBSYS

*bug · impacto alto · esfuerzo medio ✔ verificado* — `nightkeeper/core/drivers.py:234-243, 279, 287 y 346; nightkeeper/core/kit_red.py:153-164`

**Qué pasa.** mejor_del_catalogo() elige el paquete más nuevo por fecha entre todos los resultados de VEN&DEV, que incluyen paquetes OEM de Dell, HP, Lenovo, etc., y guarda hwid=clave_busqueda(d.ids), que no lleva SUBSYS. instalar_de_catalogo() verifica con kit_red._inf_nombra(carpeta, a.hwid), que solo busca 'ven_xxxx&dev_yyyy' dentro del .inf. El comentario de la línea 236 dice que «al instalar igual se exige que el .inf nombre a este equipo», pero no es así. Hay dos resultados posibles: (1) el INF solo trae ids con el SUBSYS de otro OEM; pnputil lo agrega al DriverStore pero no lo instala, la app lo cuenta como hecho (o como fallo con un mensaje confuso), y la próxima búsqueda lo vuelve a ofrecer. (2) el INF trae también el id genérico; se instala un driver de audio o video personalizado para otra marca (APO/paneles de otro OEM), que por fecha gana el ranking. Con dispositivos que usan el genérico de Microsoft de 2006 (CLASES_GENERICAS), casi cualquier paquete OEM sale como «más nuevo».

**Cómo arreglarlo.** Guardar en Actualizacion el id exacto (d.ids[0] sin REV, con SUBSYS) y, al instalar, exigir que el INF contenga ese id exacto, o el id genérico solo cuando el paquete no sea específico de un OEM. Al buscar, preferir los paquetes que salieron en la búsqueda con SUBSYS antes que los de la búsqueda genérica. Después de pnputil, verificar con Win32_PnPSignedDriver que la versión o fecha del dispositivo cambió antes de reportar «instalado». Si no cambió, decir «agregado al almacén, Windows prefirió el actual».

## 17. Falta un analizador de espacio que encuentre archivos grandes y viejos (como WizTree/TreeSize)

*funcion_nueva · impacto alto · esfuerzo medio* — `nightkeeper/core/duplicados.py:66-90 (recorredor reutilizable); no existe ningún módulo de espacio en nightkeeper/core/`

**Qué pasa.** Busqué treemap, archivos grandes, tamaño de carpeta y Descargas viejas en nightkeeper/: no hay nada. Lo único que mide carpetas es desinstalador._tamano_carpeta (desinstalador.py:295), que solo sirve para restos. CCleaner, WizTree, TreeSize y WinDirStat (este último ya aparece en docs/09) traen esta vista. Es la pregunta más común de un usuario de casa: ¿qué me llena el disco C:?

**Cómo arreglarlo.** Agregar core/espacio.py reutilizando duplicados._recorrer, que ya salta enlaces y uniones (reparse points) y carpetas de programas. Devolvería el top N de carpetas y archivos por tamaño, más los archivos de más de X MB sin abrir en más de N meses dentro de Descargas, Escritorio y Videos. En Herramientas se mostraría como lista ordenada con barra proporcional (no hace falta un treemap) y botones 'Abrir en el Explorador' (sistema.abrir_en_explorador) y 'Mandar a la papelera' (sistema.a_la_papelera). Nunca borraría solo. Los archivos de OneDrive en la nube (atributo de 'solo en línea') no se contarían como espacio ocupado.

## 18. La limpieza no cubre Windows.old ni los restos de una actualización grande de Windows

*funcion_nueva · impacto alto · esfuerzo medio* — `nightkeeper/core/limpieza.py:368-418 (categorias())`

**Qué pasa.** Las categorías propias son temp_usuario, temp_windows, windows_update, entrega, errores, miniaturas, navegadores, sombreadores y prefetch. No aparece 'Windows.old' en todo el repo, ni 'Previous Installations' o los registros de actualización. Tras una actualización de versión, Windows.old pesa de 10 a 30 GB y es justo lo que el Liberador de espacio, CCleaner y Advanced SystemCare ofrecen limpiar.

**Cómo arreglarlo.** Agregar una categoría que use el limpiador de Microsoft: escribir StateFlags0xxx en HKLM\...\Explorer\VolumeCaches\{Previous Installations, Windows Upgrade Log Files, Windows ESD installation files} y correr cleanmgr /sagerun:xxx. No borrar a mano, porque Windows.old tiene permisos de TrustedInstaller. Que nunca venga marcada y tenga una advertencia honesta: 'Después ya no podrás volver a la versión anterior de Windows (Windows da 10 días)'. Mostrar la fecha de Windows.old y quedar fuera de la ejecución desatendida, como las demás categorías con advertencia (programada.py:162).

## 19. El gestor de inicio no muestra las tareas programadas de terceros que arrancan con la sesión

*funcion_nueva · impacto alto · esfuerzo medio* — `nightkeeper/core/inicio.py:33 y 83-101 (listar); nightkeeper/core/firmas.py:313-341 (tareas, solo lectura)`

**Qué pasa.** Elemento.subclave solo admite «Run», «Run32» o «StartupFolder» (inicio.py:33). Los actualizadores de Google, Adobe, Opera o Edge y los launchers de juegos se instalan casi siempre como tareas con disparador al iniciar sesión, y no aparecen en Inicio. Autoruns y CCleaner (Herramientas → Inicio → Tareas programadas) sí los muestran. firmas.tareas() ya enumera todas las tareas con su ejecutable, pero solo para el informe de firmas.

**Cómo arreglarlo.** En la página Inicio, agregar una sección 'Tareas al iniciar sesión o al arrancar' con las tareas que no son de Microsoft (reutilizar firmas.tareas() y el filtro firma.microsoft), filtradas por disparador Logon o Boot. Desactivar o activar con Disable-ScheduledTask y Enable-ScheduledTask, que es reversible y no borra nada, igual que la filosofía de StartupApproved. Excluir las tareas de \Microsoft\ y las propias de NightkeeperPC.

## 20. La limpieza programada no puede arrancar cuando la tarea corre con una cuenta estándar: el .exe exige administrador

*bug · impacto alto · esfuerzo medio ✔ verificado* — `nightkeeper/core/programada.py:58-61, construir_instalador.bat:8 (--uac-admin), app.py:33`

**Qué pasa.** El docstring de programada.py:1-4 dice que la tarea corre con la cuenta que tiene la sesión abierta, aunque el administrador sea otra cuenta, y que lo de administrador se salta. Para eso programar() pasa /RU <usuario real> /IT y solo agrega /RL HIGHEST. Con un usuario estándar, HIGHEST da un token limitado. Pero el .exe empaquetado se genera con --uac-admin, que mete requireAdministrator en el manifiesto. Con un token limitado, CreateProcess de ese .exe falla con ERROR_ELEVATION_REQUIRED (740, 0x800702E4) y la tarea nunca llega a main(). La excepción de app.py:33 (no pedir admin con --limpieza-programada) solo funciona en modo desarrollo con python.exe. Como no se ejecuta nada, informe.registrar nunca escribe la corrida, y el usuario no ve el fallo en el Panel.

**Cómo arreglarlo.** Opción 1: sacar --uac-admin del manifiesto (asInvoker) y dejar que _pedir_admin() haga la elevación interactiva. Opción 2: dejar el manifiesto y que la tarea lance un lanzador asInvoker (un segundo exe o pythonw con app.py). Agregar una prueba manual o automática que corra 'schtasks /Run' con una cuenta estándar y revise que exista una entrada en informe.

## 21. Drivers: al cambiar la fuente en ventana chica vuelve a aparecer el dato «Fuente» que _compactar había ocultado

*bug · impacto medio · esfuerzo chico ✔ verificado* — `nightkeeper/gui/pagina_drivers.py:254-271 (_compactar), 273-281 (_dato_fuente/_cambio_fuente); nightkeeper/gui/comunes.py:211-215`

**Qué pasa.** _compactar(True) oculta cabecera.datos['fuente'] y su raya cuando la página mide menos de 1000 px. Pero cualquier cambio en el combo pasa por _cambio_fuente -> _dato_fuente -> cabecera.dato('fuente', ...), y Cabecera.dato siempre hace w.show() en valor y etiqueta y self._separadores[clave].show(). En modo compacto el KPI y su separador reaparecen, y la cabecera se desborda justo en el caso que _compactar quería evitar.

**Cómo arreglarlo.** En _dato_fuente, después de cabecera.dato, volver a aplicar la visibilidad: if self._es_compacto, ocultar datos['fuente'] y _raya_fuente. Otra opción es darle a Cabecera.dato un parámetro visible=None que no fuerce show().

## 22. Rendimiento: el color de la sección es el mismo ámbar del aviso, así que el medidor de RAM no cambia de color al avisar

*ux · impacto medio · esfuerzo chico* — `nightkeeper/gui/tema.py:44 (SECCIONES['rendimiento'] = '#FBBF24'), tema.py:33 (AMBAR = '#FBBF24'); nightkeeper/gui/pagina_rendimiento.py:96, 311-314; efectos.py:309-312`

**Qué pasa.** Medidor.color() devuelve tema.AMBAR del 70 al 84 % y self.colores[0] por debajo. En Rendimiento colores=(c1,c2) y c1 es '#FBBF24', idéntico a AMBAR. El anillo queda ámbar del 0 al 84 % y no se nota cuando entra en aviso. El dato 'ram' de la cabecera usa color='' (el de la sección, ámbar) por debajo de 85 %, así que un 30 % se ve igual que un aviso. Lo mismo pasa con Desinstalador: c1 '#FB7185' es igual a tema.ROJO, y el número de restos y los programas de más de 1 GB salen en el rojo de error. Limpieza: c1 es igual a tema.VERDE, y lo de más de 1 GB sale en el verde de «bien» (pagina_limpieza.py:22-24).

**Cómo arreglarlo.** En el Medidor de RAM de Rendimiento, pasar colores neutros (por ejemplo tema.ACENTO/tema.AZUL) o hacer que color() use un ámbar más oscuro o naranja para el aviso. En la cabecera, usar tema.TEXTO para la RAM normal. Revisar que ningún c1 de SECCIONES sea igual a VERDE, AMBAR o ROJO, o no usar c1 en datos que tienen semántica de estado.

## 23. Actualizar: lo ya actualizado sigue marcado y «Actualizar N» lo vuelve a instalar

*bug · impacto medio · esfuerzo chico ✔ verificado* — `nightkeeper/gui/pagina_actualizar.py:264-284 (_hecho), 173-177 (_contar), 133-148 (_datos)`

**Qué pasa.** _hecho añade id(a) a self.hechos y pinta «✓ Actualizado», pero no desmarca la fila. _datos muestra en la cabecera «nuevas» = len(lista) - len(hechos), que puede llegar a 0. Mientras tanto, _contar sigue contando las filas marcadas y el botón dice «Actualizar 3» y está activo (_bloquear(False) lo activa si hay lista). Al pulsarlo se lanza winget upgrade otra vez sobre programas que ya están al día, y la cabecera contradice al botón.

**Cómo arreglarlo.** En _hecho, con señales bloqueadas, desmarcar y quitar ItemIsUserCheckable a las filas con ok=True. Hacer que _marcados() excluya id(a) in self.hechos.

## 24. Restaurar drivers siempre reporta éxito: el texto de resumen de pnputil siempre contiene 'added' / 'agregad'

*bug · impacto medio · esfuerzo chico ✔ verificado* — `nightkeeper/core/drivers.py:511`

**Qué pasa.** ok = codigo in (0, 3010) or "added" in salida.lower() or "agregad" in salida.lower(). pnputil /add-driver siempre termina con el resumen «Total driver packages: N / Added driver packages: M» (en español, «Paquetes de controladores agregados: M»), incluso cuando M = 0 y todos fallaron. Por eso restaurar() devuelve ok=True aunque no se haya instalado nada. La misma idea débil aparece en respaldar() (línea 501): basta con que la carpeta destino ya tenga .inf de un respaldo anterior.

**Cómo arreglarlo.** Parsear el número con re.search(r"(added driver packages|paquetes de controladores agregados)\s*:\s*(\d+)", salida, re.I) y decidir con M > 0; si no se encuentra el número, usar el código de salida. En respaldar(), contar los .inf antes y después del export, o exportar a una carpeta nueva con fecha y hora.

## 25. El buscador de duplicados no ve casi nada si Documentos, Escritorio o Imágenes están en OneDrive

*bug · impacto medio · esfuerzo chico ✔ verificado* — `nightkeeper/core/duplicados.py:86-89 y 94`

**Qué pasa.** _recorrer() descarta cualquier entrada con FILE_ATTRIBUTE_REPARSE_POINT antes de mirar EN_LA_NUBE. Con Archivos a petición, OneDrive marca como reparse point (tag IO_REPARSE_TAG_CLOUD_*) los archivos y también las carpetas, incluso cuando el contenido ya está descargado o fijado. DirEntry.stat() en Windows devuelve el atributo tal cual viene de FindFirstFile. Por eso, con la Copia de seguridad de carpetas de OneDrive (activa de fábrica en muchos equipos con Windows 11), no se baja a ninguna subcarpeta ni se cuenta ningún archivo. Que exista la comprobación EN_LA_NUBE en la línea 94 indica que se esperaba ver archivos de la nube, pero el filtro anterior no deja que lleguen. (No se pudo comprobar en esta máquina porque no tiene OneDrive; conviene probarlo en una que sí.)

**Cómo arreglarlo.** Solo saltar los reparse points que sean name surrogates (symlink 0xA000000C, junction 0xA0000003): usar e.is_symlink() o e.is_junction(), o st.st_reparse_tag & 0x20000000. Para los tags de nube, seguir entrando en carpetas y aplicar solo el filtro EN_LA_NUBE (RECALL_ON_DATA_ACCESS u OFFLINE) a los archivos, para no descargarlos.

## 26. La edad mínima de %TEMP% usa mtime: borra archivos recién extraídos que conservan fechas viejas, y las carpetas vacías recientes

*bug · impacto medio · esfuerzo chico ✔ verificado* — `nightkeeper/core/limpieza.py:81-85 y 167-176`

**Qué pasa.** analizar() compara st.st_mtime con el límite de 2 h. Cuando un zip o un instalador se extrae en %TEMP% (7-Zip, Explorador, autoextraíbles), los archivos conservan la fecha original (por ejemplo, de 2021), así que cuentan como «viejos» aunque se hayan creado hace minutos. Un instalador o una app portable en uso que no tenga el archivo abierto en ese momento pierde sus archivos. Además, _quitar_carpetas_vacias() borra cualquier subcarpeta vacía de %TEMP% sin mirar su edad, incluida la que otro programa acaba de crear para trabajar.

**Cómo arreglarlo.** Usar max(st_mtime, st_birthtime) (en Windows con Python 3.12 o más nuevo, st_birthtime es la fecha de creación) para la edad. En _quitar_carpetas_vacias, aplicar la misma edad mínima a la carpeta (por fecha de creación) antes de os.rmdir.

## 27. Las apps de la Tienda se listan y se quitan en la cuenta equivocada cuando el administrador es otra cuenta

*bug · impacto medio · esfuerzo chico ✔ verificado* — `nightkeeper/core/desinstalador.py:174, 199 y 215 (frente a 447)`

**Qué pasa.** Get-AppxPackage y Remove-AppxPackage, sin -User, trabajan sobre el usuario del proceso, que es el administrador que se elevó, no sobre perfil.USUARIO_REAL. Así que la lista muestra las apps del admin, y «desinstalar» quita la app del admin o falla con «package not found». En cambio, buscar_restos() para la Tienda busca en %LOCALAPPDATA%\Packages del usuario de la sesión (línea 447, porque perfil.ajustar cambió LOCALAPPDATA). El resultado es que se mezclan los dos perfiles.

**Cómo arreglarlo.** Si perfil.SID_REAL está definido, usar 'Get-AppxPackage -User <SID>' y 'Remove-AppxPackage -Package X -User <SID>' (los dos están disponibles con privilegios de admin), y hacer lo mismo en sigue_instalado().

## 28. En la búsqueda en el catálogo, los dispositivos que fallaron desaparecen sin aviso

*ux · impacto medio · esfuerzo chico* — `nightkeeper/core/drivers.py:312-325`

**Qué pasa.** Cada error de uno() (timeout de 60 s en kit_red._get, HTML que cambió, 503 del catálogo) se guarda en 'errores' y el dispositivo devuelve None. Solo hay error visible si fallan TODOS. Si fallan 5 de 20, el usuario ve «todo al día» para esos 5. Además, si enlaces() devuelve [] (por ejemplo, un enlace http:// que el regex 'https://' no reconoce), instalar_de_catalogo muestra 'list index out of range' (línea 338).

**Cómo arreglarlo.** Devolver también la lista de los dispositivos que no se pudieron consultar y mostrarla («No se pudo revisar: X, Y; vuelve a intentar»), con un reintento automático para los timeouts. En instalar_de_catalogo, comprobar que haya enlaces y dar un mensaje claro; aceptar http(s) en el regex de kit_red.enlaces y forzar https al descargar.

## 29. Los respaldos de la app (incluidos los drivers de hasta 1.5 GB cada uno) se guardan en Documentos, que con frecuencia está en OneDrive

*rendimiento · impacto medio · esfuerzo chico* — `nightkeeper/core/sistema.py:128-142; nightkeeper/core/drivers.py:474`

**Qué pasa.** carpeta_datos() usa perfil.carpeta('Documents'), que sigue a User Shell Folders. Con la Copia de seguridad de carpetas de OneDrive activa, termina en OneDrive\Documentos\NightkeeperPC. quitar_viejos() exporta ahí cada paquete del DriverStore antes de borrarlo (según el propio comentario, de 0.5 a 1.5 GB por driver de video). Eso se sube a la nube y gasta los 5 GB gratis de la cuenta. Con Archivos a petición, además, el respaldo puede quedar «solo en la nube» justo cuando se necesita sin red. Lo mismo pasa con los .reg, actualizador.json y corridas_programadas.jsonl, que se escriben en cada corrida.

**Cómo arreglarlo.** Guardar los datos y respaldos grandes en %LOCALAPPDATA%\NightkeeperPC o en %ProgramData%\NightkeeperPC, que no se sincronizan, y dejar en Documentos solo lo que el usuario exporta a mano. Migrar la carpeta existente una vez, igual que ya se hace con CleanPC.

## 30. Pulsar cualquier aviso de la bandeja abre el Desinstalador, incluso el de «sigue junto al reloj»

*bug · impacto medio · esfuerzo chico ✔ verificado* — `nightkeeper/gui/ventana.py:279, 369-371`

**Qué pasa.** bandeja.messageClicked está conectado siempre a _abrir_desinstalador, que además ejecuta desinstalador.cargar(). El globo de closeEvent («NightkeeperPC sigue junto al reloj…») usa el mismo icono de bandeja, así que pulsarlo abre el Desinstalador y vuelve a leer los 103 programas.

**Cómo arreglarlo.** Guardar en una variable el tipo del último aviso (instalación nueva o cierre) y en messageClicked solo ir al Desinstalador cuando el aviso fue de una instalación. En los demás casos, solo mostrar() la ventana.

## 31. El perfil Gamer cierra Teams y OneDrive con un solo clic, sin confirmar ni avisar antes

*ux · impacto medio · esfuerzo chico* — `nightkeeper/core/rendimiento.py:206-210; gui/pagina_rendimiento.py:15-16, 413-446; gui/ventana.py:268-272`

**Qué pasa.** Gamer cierra OneDrive.exe, ms-teams.exe y Teams.exe y pausa WSearch, SysMain y DiagTrack. En la tarjeta solo dice «Toda la potencia para jugar» (la descripción completa queda en el tooltip). activar() aplica el perfil sin preguntar, y el menú de la bandeja lo activa con un clic. Una videollamada de Teams se corta sin aviso.

**Cómo arreglarlo.** Si algún programa de la lista cerrar está abierto ahora mismo, preguntar antes: «Se cerrarán: Teams (abierto), OneDrive. ¿Activar Gamer?». En la tarjeta, cambiar la frase por algo concreto, como «Cierra Teams/OneDrive y pausa la búsqueda».

## 32. «Liberar RAM ahora» y «Perfil» desde la bandeja no avisan nada si la ventana está oculta

*ux · impacto medio · esfuerzo chico* — `nightkeeper/gui/ventana.py:267-272; gui/pagina_rendimiento.py:321-335`

**Qué pasa.** liberar() deja el resultado solo en self.libre(...), la barra de estado de una página que no se ve. No hay bandeja.showMessage, así que quien lo pulsa desde el reloj no sabe si funcionó ni cuánto liberó.

**Cómo arreglarlo.** Cuando la ventana no esté visible, mostrar el resultado en un globo de la bandeja («Se liberaron 1.2 GB de RAM»).

## 33. El selector de limpieza automática se queda sin etiqueta en ventana chica y crea la tarea al instante

*ux · impacto medio · esfuerzo chico* — `nightkeeper/gui/pagina_limpieza.py:101-112, 150-156, 238-242; core/programada.py:15-16, 53`

**Qué pasa.** Por debajo de 960 px de página se oculta «Limpieza automática:». A 1060 px de ventana la página mide unos 824 px, y en la captura solo aparece un combo suelto que dice «Cada semana (domingo)». currentIndexChanged llama a programada.programar(), que crea o borra la tarea con schtasks sin confirmar. Como el combo no filtra la rueda (no hay eventFilter ni wheelEvent), basta pasar la rueda del ratón por encima para cambiar la tarea. La hora está fija en 12:00 (hora='12:00') y no se puede elegir.

**Cómo arreglarlo.** Mostrar siempre la etiqueta, aunque sea corta («Auto:») o con un icono de reloj. Ignorar la rueda si el combo no tiene foco. Mostrar el texto de confirmación de programar() en un aviso visible. Dejar elegir la hora.

## 34. «Saltar versión» y «Nunca actualizar» actúan sobre los DESMARCADOS, y uno de ellos no responde

*ux · impacto medio · esfuerzo chico* — `nightkeeper/gui/pagina_actualizar.py:224-240, 118-120`

**Qué pasa.** conservar() y saltar() trabajan con los programas que NO están marcados. Al entrar, los 26 vienen marcados (captura). Si el usuario selecciona una fila y pulsa «Nunca actualizar», no pasa nada y no hay mensaje (líneas 227-228: return), mientras que «Saltar versión» sí explica (236-237). Al aplicarse, ninguno de los dos pide confirmación, y deshacerlo exige ir a Herramientas → Lo que decidí conservar.

**Cómo arreglarlo.** Que actúen sobre la fila seleccionada o sobre un menú contextual por fila, no sobre los desmarcados. Si se queda así, decir lo mismo en los dos casos vacíos y confirmar con la lista de nombres afectados.

## 35. El botón ANALIZAR del Panel y los botones no se pueden usar bien con teclado

*ux · impacto medio · esfuerzo chico* — `nightkeeper/gui/efectos.py:177-214; gui/tema.py:194, 197, 210; gui/ventana.py:52-65, 189-199`

**Qué pasa.** BotonAnalisis es un QWidget sin setFocusPolicy ni keyPressEvent: solo responde a mouseReleaseEvent, así que la acción principal no se alcanza con Tab ni se activa con Enter o Espacio. La hoja de estilo solo define :focus para QLineEdit, QComboBox y QSpinBox, y pone outline: none en las listas y tablas, por lo que el foco en botones y filas no se ve. Los botones de minimizar, maximizar y cerrar son solo iconos, sin tooltip ni setAccessibleName. Tampoco hay atajos (Ctrl+1…9) para cambiar de sección.

**Cómo arreglarlo.** Dar a BotonAnalisis setFocusPolicy(Qt.StrongFocus), teclas Enter y Espacio, y setAccessibleName('Analizar'). Añadir QPushButton:focus con un borde de acento visible. Poner tooltips y nombres accesibles a los botones de la ventana. Añadir atajos de sección.

## 36. Enter confirma acciones destructivas: los diálogos de confirmación no tienen botón seguro por defecto

*ux · impacto medio · esfuerzo chico* — `nightkeeper/gui/comunes.py:132-137`

**Qué pasa.** preguntar() añade el botón de aceptar primero, con AcceptRole, y nunca llama setDefaultButton, así que QMessageBox lo toma como predeterminado. Con Enter se confirma «Desinstalación forzada» (pagina_desinstalador.py:604), «Quitar versiones viejas» de drivers (pagina_drivers.py:381) o borrar carpetas «de forma definitiva» (pagina_herramientas.py:603). Además el diálogo se ve igual para una acción inocua que para una peligrosa: el flag peligro de boton() no se usa aquí.

**Cómo arreglarlo.** Añadir el parámetro peligro=True a preguntar(): usar el icono de advertencia, dejar «Cancelar» como botón por defecto y pintar el de confirmar en rojo.

## 37. «Escalonar» bloquea la ventana unos 2 s: llama a inicio.listar() (PowerShell Get-ScheduledTask) en el hilo de la interfaz

*rendimiento · impacto medio · esfuerzo chico* — `nightkeeper/gui/pagina_inicio.py:145 (_escalonar -> escalonado.candidatos()) -> nightkeeper/core/escalonado.py:43 -> nightkeeper/core/inicio.py:83 listar() -> inicio.py:165 _retrasados() con powershell_json`

**Qué pasa.** Medí inicio.listar() 6 veces en procesos separados: 2.61, 2.60, 1.93, 2.04, 2.00 s. Casi todo es el PowerShell de _retrasados (tiempo=60, así que en el peor caso son 60 s). _escalonar lo llama directo, sin en_fondo, y la ventana se congela antes de mostrar el diálogo. En cambio cargar() (pagina_inicio.py:206) sí usa en_fondo con la misma función.

**Cómo arreglarlo.** En _escalonar, reusar la lista que la página ya cargó (self.elementos o lo que llenó _llenar) y filtrarla con la lógica de candidatos(). Otra opción es pasar escalonado.candidatos() más abiertos/perfiles_guardados a en_fondo y mostrar el diálogo en el callback. Si se cambia candidatos() para que acepte una lista ya leída, el PowerShell no se vuelve a correr.

## 38. La página Limpieza corre schtasks y unos 190 glob en el hilo de la interfaz al construirse: la mitad del tiempo de VentanaPrincipal()

*rendimiento · impacto medio · esfuerzo chico* — `nightkeeper/gui/pagina_limpieza.py:83 (limpieza.todas()) y pagina_limpieza.py:108 (programada.frecuencia() -> schtasks /Query /XML, timeout 30 s en core/programada.py:42); PaginaPanel.__init__ (pagina_panel.py:284) vuelve a recorrer limpieza.categorias()`

**Qué pasa.** Con cProfile, VentanaPrincipal() tarda 0.614 s. PaginaLimpieza es la página más cara con 0.155 s (las demás: Herramientas 0.073, Rendimiento 0.038, Drivers 0.031, Panel 0.021, Actualizar 0.018, Privacidad 0.011, Desinstalador 0.009, Inicio 0.006). limpieza.todas() hace 190 llamadas a glob y 844 a lexists, unos 87 ms en caliente; medido aparte da 0.09-0.36 s y la primera vez en frío 0.356 s. programada.frecuencia() fue el único subprocess en MainThread durante el arranque, con 52-109 ms. Con disco lento, antivirus o un %APPDATA% en red puede llegar a segundos, y si schtasks se cuelga la ventana espera hasta 30 s antes de aparecer.

**Cómo arreglarlo.** Leer programada.frecuencia() en en_fondo y llenar c_auto en el callback, con las señales bloqueadas para que no se dispare _programar. Para limpieza.todas(), construir la tabla vacía y llenarla con en_fondo(lambda _: limpieza.todas(), ...), o hacerlo en el primer showEvent como ya hacen Desinstalador e Inicio. La ventana aparecería unos 0.2 s antes y nunca quedaría atada al timeout de schtasks.

## 39. No hay gestor de puntos de restauración: solo se crean y nunca se pueden ver

*funcion_nueva · impacto medio · esfuerzo chico* — `nightkeeper/core/sistema.py:73-81 (único uso de restauración); nightkeeper/gui/pagina_herramientas.py`

**Qué pasa.** Lo único que existe es crear_punto_restauracion. No hay Get-ComputerRestorePoint, ni consulta de si la Protección del sistema está activa en C:, ni acceso a rstrui. CCleaner y Advanced SystemCare traen el administrador de restauración. El propio README (líneas 109 y 134) promete un punto antes de tocar el registro o los drivers, pero el usuario no tiene forma de comprobarlo ni de usarlo.

**Cómo arreglarlo.** Agregar una tarjeta 'Puntos de restauración' en Herramientas, en solo lectura: lista con fecha, descripción y tipo (Get-ComputerRestorePoint), estado de la protección en C: y espacio que reservan las instantáneas (vssadmin list shadowstorage). Botones 'Crear ahora', 'Abrir Restaurar sistema' (rstrui.exe) y 'Activar protección en C:' (Enable-ComputerRestore, con confirmación). No ofrecer borrar puntos de uno en uno, porque vssadmin delete es irreversible.

## 40. Falta una ficha del equipo con información del sistema y la salud de la batería

*funcion_nueva · impacto medio · esfuerzo chico* — `nightkeeper/gui/pagina_panel.py (solo espacio liberado y salud de discos); no hay Win32_Processor, Win32_VideoController, Win32_Battery ni batteryreport en el repo`

**Qué pasa.** Busqué Win32_Processor, Win32_VideoController, LastBootUpTime, Win32_Battery y batteryreport: no hay nada. CCleaner (Resumen del sistema) y Advanced SystemCare muestran CPU, RAM, GPU y versión de Windows. Para una laptop vieja, el desgaste de la batería es dato clave, y Windows lo da con powercfg /batteryreport. Las temperaturas solo existen para discos (salud.py:62-63).

**Cómo arreglarlo.** Agregar una tarjeta 'Tu equipo' en el Panel o en Herramientas, en solo lectura: Windows (edición, versión, build), CPU, RAM total y ocupada (psutil ya es dependencia, escalonado.py:67), GPU y versión de su driver (Win32_VideoController), tiempo encendido, tipo de disco y, si hay batería, capacidad de diseño contra capacidad actual leída de powercfg /batteryreport /xml. Botón 'Copiar' para pegarla en un foro de soporte. No mostrar temperatura de CPU: MSAcpi_ThermalZoneTemperature es poco fiable, y sería honesto decirlo en lugar de inventar un dato.

## 41. El aviso de la bandeja no se usa cuando la ejecución desatendida tuvo problemas o un disco empeora

*ux · impacto medio · esfuerzo chico* — `nightkeeper/gui/ventana.py:262-280 y 305 (bandeja con showMessage para instalaciones); docs/15-informe-firmas-y-duplicados.md:32-35; nightkeeper/gui/pagina_panel.py:398-406`

**Qué pasa.** docs/15 decidió no notificar, porque 'una notificación de Windows a las 3 a. m. no la ve nadie'. Pero la app vive junto al reloj y ya usa self.bandeja.showMessage para avisar de instalaciones nuevas (ventana.py:305). El informe con problemas (informe.problemas) y la alerta SMART solo se ven si el usuario abre el Panel, que es justo lo que alguien con mantenimiento automático deja de hacer.

**Cómo arreglarlo.** Cuando la ventana residente en la bandeja detecte (con el mismo QTimer de _vigilar_instalaciones) una corrida nueva en informe.ultima() con problemas, o un disco con d.cambios, mostrar un showMessage una sola vez por corrida, en horario en que el usuario está frente a la PC. Al hacer clic, abrir el Panel en el informe. Así se respeta la decisión de docs/15 (nada a las 3 a. m.) sin que el aviso se pierda.

## 42. Se borran restos del registro aunque el respaldo .reg haya fallado

*seguridad · impacto medio · esfuerzo chico ✔ verificado* — `nightkeeper/core/desinstalador.py:507-520 y 539-571`

**Qué pasa.** _exportar descarta en silencio cada clave cuyo 'reg export' falla (línea 513: solo se agrega si codigo == 0). eliminar_restos sigue con 'reg delete' y 'sc delete' sobre todas las claves aunque _exportar devuelva False (r.respaldo vacío) o falten algunas. Las reglas de firewall (línea 561) se quitan sin respaldarlas. Drivers sí lo hace bien: drivers.py:471 dice 'solo si el respaldo salió bien, lo quita'.

**Cómo arreglarlo.** Que _exportar devuelva el conjunto de claves que sí se exportaron, y saltar (con un mensaje en r.fallidos) cada valor, clave o servicio que no esté en ese conjunto. Exportar las reglas de firewall con Get-NetFirewallRule | Export-Clixml, o 'netsh advfirewall firewall show rule name=… verbose', antes de quitarlas.

## 43. Se ignora el resultado del punto de restauración y se sigue como si existiera

*ux · impacto medio · esfuerzo chico* — `nightkeeper/gui/pagina_drivers.py:526-534; nightkeeper/gui/pagina_desinstalador.py:667-669`

**Qué pasa.** El diálogo de drivers promete 'Antes se crea un punto de restauración'. Después trabajo() llama a sistema.crear_punto_restauracion(...) y descarta la tupla (ok, texto). Si Protección del sistema está apagada, que pasa seguido en PCs nuevas y en Windows 11 Home, se instalan drivers del catálogo o se borran servicios y claves sin red de seguridad, y el usuario nunca se entera. sistema.py:73-81 ya arma un mensaje explicativo que nadie muestra.

**Cómo arreglarlo.** Si ok es False, avisar con avance o con el resultado final y pedir confirmación antes de seguir ('No se pudo crear el punto de restauración: <texto>. ¿Continuar igual?'). Como mínimo, agregar el texto al informe final que se muestra en _instaladas y _restos_borrados.

## 44. No hay archivo de log ni forma de copiar el error para mandarlo; el exe con ventana pierde el traceback

*calidad · impacto medio · esfuerzo chico* — `app.py:65-72, app.py:129-134; nightkeeper/gui/comunes.py:28-33`

**Qué pasa.** El excepthook global imprime el traceback en sys.stderr, que es None en un exe --windowed, y muestra solo str(valor) en el QMessageBox. En en_fondo, el traceback se incluye solo si str(e) está vacío (comunes.py:31-32). La corrida programada atrapa cualquier excepción y devuelve 1 sin registrar nada (app.py:131-134), así que si falla comprobar_antes o historial no queda entrada en el informe. No hay ningún módulo logging en el paquete (grep 'logging' sin resultados).

**Cómo arreglarlo.** Configurar logging con RotatingFileHandler en carpeta_datos()/'registro.log' desde main(). Mandar ahí el traceback completo en sin_capturar, en _Tarea.run y en el except de --limpieza-programada (más un informe.registrar({'errores':[...]})). En el diálogo de error, agregar el botón 'Copiar detalles' y 'Abrir carpeta del registro' para que el usuario pueda mandarlo en un issue.

## 45. La compactación de .vhdx con diskpart falla con rutas que tienen acentos o ñ

*bug · impacto medio · esfuerzo chico ✔ verificado* — `nightkeeper/core/discos.py:88-101`

**Qué pasa.** El guion de diskpart se escribe con encoding='ascii', errors='replace'. En C:\Users\José\AppData\Local\...\ext4.vhdx la ruta queda 'Jos?', y diskpart no encuentra el disco. Es justo el caso común: Windows Home no trae Optimize-VHD (Hyper-V) y la app está en español. Optimize-VHD usa la ruta entre comillas simples sin escapar (línea 90), así que también falla con un apóstrofe en el nombre de usuario. En compactar(), cada fallo se reporta como 'no se pudo', pero antes ya se apagó WSL y Docker (línea 72).

**Cómo arreglarlo.** Escribir el guion con la codificación OEM de la consola (locale.getencoding() / 'oem') o usar la ruta corta 8.3 (GetShortPathNameW). En PowerShell, escapar ' como '' o pasar la ruta con -LiteralPath y un parámetro. Agregar una prueba unitaria que arme el guion con una ruta 'José'.

## 46. Limpiar proyectos borra de forma definitiva modelos de Hugging Face y suma bytes aunque el borrado falle

*seguridad · impacto medio · esfuerzo chico ✔ verificado* — `nightkeeper/core/proyectos.py:216-233 (y _modelos_hf 190-205)`

**Qué pasa.** borrar() usa shutil.rmtree para todos los tipos que no son worktree, con el docstring 'todo se regenera'. Eso incluye los modelos de HF de varios GB, que el propio detalle admite que hay que volver a descargar. No usa sistema.a_la_papelera como duplicados y desinstalador. Además, cuando rmtree deja archivos ('algunos archivos estaban en uso'), liberado += c.tamano igual se suma (línea 232), así que el resultado infla lo liberado.

**Cómo arreglarlo.** Para el tipo 'modelo', y para lo que no sea node_modules, .venv o caches reales, usar a_la_papelera o pedir una confirmación aparte. Calcular liberado como tamaño antes menos tamaño después (tamano(Path(c.ruta)) si sigue existiendo).

## 47. En modo automático, «programa abierto» no detecta muchos ejecutables reales: actualiza VS Code, OBS o Edge abiertos

*bug · impacto medio · esfuerzo medio ✔ verificado* — `nightkeeper/core/actualizador.py:137-140 y 148-149`

**Qué pasa.** _abierto() busca procesos llamados {última parte del id, primera palabra del nombre}. Para Microsoft.VisualStudioCode busca 'VisualStudioCode' y 'Microsoft', pero el proceso es Code.exe. Para OBSProject.OBSStudio busca 'OBSStudio' y 'OBS', pero el proceso es obs64.exe. Para Microsoft.Teams busca 'Teams', pero el nuevo es ms-teams.exe. El mantenimiento sin supervisión (correr_automatico) lanza winget upgrade --silent mientras la app está abierta. Los instaladores Inno/NSIS en modo silencioso cierran la app con Restart Manager y se pierde lo que no estaba guardado, o fallan a medias.

**Cómo arreglarlo.** Ver si hay procesos cuyo Path esté dentro de la InstallLocation del programa: cruzar el id de winget con la entrada de Uninstall (por ejemplo, con 'winget list --id X --exact' o con el ProductCode o ARP de desinstalador.listar_programas()) y reutilizar la lógica de cerrar_procesos sin matar nada. Si no se puede saber dónde está instalado, no actualizar en automático.

## 48. El mantenimiento automático se llama «Limpieza automática» y vive escondido en Limpieza

*ux · impacto medio · esfuerzo medio* — `nightkeeper/gui/pagina_limpieza.py:101-107; gui/pagina_actualizar.py:247-251; gui/pagina_panel.py:403`

**Qué pasa.** La tarea programada también actualiza programas (Reglas → automático) y genera un informe, que el Panel muestra como «Mantenimiento automático del…». Para activar las actualizaciones automáticas, Actualizar manda a «Limpieza → arriba a la derecha». No existe ningún lugar que diga qué hace la tarea en cada pasada.

**Cómo arreglarlo.** Llamarlo «Mantenimiento automático» en todos lados y darle una tarjeta en el Panel (o en Herramientas) que diga la frecuencia, la hora, qué incluye (limpieza, actualizaciones) y el enlace al último informe.

## 49. Una casilla marcada significa cosas opuestas según la sección, y a veces aplica al momento

*ux · impacto medio · esfuerzo medio* — `nightkeeper/gui/pagina_inicio.py:260-283; gui/pagina_privacidad.py:42, 78, 106; gui/pagina_limpieza.py:191; gui/pagina_actualizar.py:200`

**Qué pasa.** En Inicio de Windows, marcado quiere decir «arranca» (encendido) y el cambio se aplica al hacer clic (inicio.cambiar en _cambio). En Privacidad, marcado quiere decir «apagado» (columna «Apagar») y no se aplica hasta pulsar «Aplicar». En Limpieza y Actualizar, la casilla solo elige qué incluir en la acción. En la captura de Privacidad, una casilla marcada aparece junto a «Apagado» y una vacía junto a «Encendido».

**Cómo arreglarlo.** Para los ajustes que se aplican al momento (Inicio, Privacidad), usar interruptores Encendido/Apagado. Dejar las casillas solo para «elegir y después pulsar una acción». Como mínimo, que Privacidad muestre el estado final (encendido = activo) y no la acción.

## 50. Cerrar o salir a mitad de una instalación de drivers o de una desinstalación no avisa

*ux · impacto medio · esfuerzo medio* — `nightkeeper/gui/ventana.py:359-375; gui/comunes.py:37-58`

**Qué pasa.** closeEvent y salir() llaman a QApplication.quit() sin revisar si hay tareas en curso, aunque comunes._vivas ya lleva la cuenta de cuántas hay. Las operaciones largas (instalar drivers, buscar en el Catálogo «de 30 segundos a 3 minutos», reparar Windows «de 15 a 45 minutos») tampoco tienen botón de cancelar: solo se ve una barra indeterminada (Pagina.ocupado).

**Cómo arreglarlo.** Si _vivas no está vacío, preguntar antes de salir («Hay una instalación de drivers en curso. ¿Salir de todos modos?»). Añadir Cancelar al menos a las búsquedas (Catálogo, winget).

## 51. En laptops de 1366x768 al 125 % la ventana mínima no cabe en la pantalla

*ux · impacto medio · esfuerzo medio* — `nightkeeper/gui/ventana.py:137-138, 151`

**Qué pasa.** setMinimumSize(1060, 660) en píxeles lógicos. 1366x768 al 125 % equivale a unos 1093x614 lógicos, y menos la barra de tareas quedan unos 576 de alto, por debajo de los 660 mínimos. Los botones de acción están abajo («Desinstalar», «Instalar las marcadas», «Aplicar»), así que quedan fuera de la pantalla. La captura a 150 % (1590x990 físicos) confirma que la ventana mínima ocupa todo un monitor 1080p.

**Cómo arreglarlo.** Bajar la altura mínima (unos 560) y hacer que la página se desplace verticalmente cuando no cabe (QScrollArea en Pagina). La barra lateral de 236 px fijos podría pasar a solo iconos por debajo de cierto ancho.

## 52. No se puede ver el estado de Windows Update (actualizaciones pendientes, reinicio pendiente)

*funcion_nueva · impacto medio · esfuerzo medio* — `nightkeeper/core/drivers.py:177-205 (ya usa Microsoft.Update.Session solo para drivers); nightkeeper/core/programada.py:120 (comprobar_antes ya detecta el reinicio pendiente)`

**Qué pasa.** El código ya abre la sesión COM de Windows Update, pero filtra solo drivers. No existe ninguna vista de las actualizaciones de calidad o de seguridad pendientes, de la última instalación ni de si hace falta reiniciar, aunque el reinicio pendiente ya se calcula para posponer la ejecución desatendida. Advanced SystemCare y Driver Booster muestran este estado. docs/09 §9.4 dice, con razón, que desactivar Windows Update rompe Windows, así que la propuesta solo informa e instala, nunca desactiva.

**Cómo arreglarlo.** Agregar en Actualizar una tarjeta 'Windows': búsqueda 'IsInstalled=0 and Type=\'Software\'' con la misma sesión COM que drivers.buscar_actualizaciones, la fecha de la última actualización instalada (Get-HotFix o el historial de la sesión), un aviso 'Reinicio pendiente' reutilizando la lógica de comprobar_antes y un botón 'Abrir Windows Update' (ms-settings:windowsupdate). La instalación reutilizaría instalar_actualizaciones(ids) (drivers.py:378). Sin pausas ni cambios de política.

## 53. Sin pruebas para los caminos destructivos y desatendidos

*calidad · impacto medio · esfuerzo medio* — `tests/test_core.py (30 pruebas)`

**Qué pasa.** No hay ninguna prueba que llame a programada.correr ni que valide su filtro (NUNCA_SOLAS, cookies_, advertencia; programada.py:164-166), que es lo que borra sin nadie mirando. Tampoco hay pruebas de version_nueva.bajar (el guard del prefijo de URL y el borrado si el tamaño no coincide), de desinstalador.eliminar_restos (respaldo antes de borrar, orden por tipo), de proyectos.borrar (el guard 'pendiente' de los worktrees), de privacidad.aplicar o restaurar (ida y vuelta del valor anterior) ni de _al_desinstalar. Hoy: 30 passed en 1.6 s.

**Cómo arreglarlo.** Agregar pruebas con monkeypatch de sistema.ejecutar, winreg y urlopen: (1) correr() nunca elige 'papelera', cookies ni categorías con advertencia; (2) bajar() rechaza URLs de otro repo y borra el archivo si el tamaño no coincide; (3) eliminar_restos no llama a 'reg delete' si el export falló (después del arreglo); (4) borrar() salta worktrees con pendiente=True; (5) privacidad aplicar(True) y luego aplicar(False) deja el valor original.

## 54. No hay CI y el instalador se arma sin correr las pruebas ni revisar la versión

*calidad · impacto medio · esfuerzo medio* — `construir_instalador.bat:1-33; no existe .github/`

**Qué pasa.** El .bat lee __version__ y genera el instalador desde el árbol de trabajo tal cual: no corre pytest, no revisa que el árbol git esté limpio ni que exista el tag v<VER>, y el asset se sube a mano. Como el auto-update compara tag_name con __version__ (version_nueva.py:59,68), un tag mal escrito o un __version__ sin cambiar hace que nadie se actualice, o que se ofrezca la actualización en un bucle.

**Cómo arreglarlo.** Agregar .github/workflows/release.yml con runner windows-latest: pytest, py_compile, PyInstaller, ISCC, comprobar que tag == 'v'+__version__, calcular SHA-256 y subir el asset al release con gh. Como mínimo, poner 'python -m pytest -q tests || goto fallo' al inicio del .bat.

## 55. Exe sin firma, en modo onefile y con requireAdministrator: la peor combinación para SmartScreen y los antivirus

*ux · impacto medio · esfuerzo medio* — `construir_exe.bat:5-6; instalador/NightkeeperPC.iss:14 (AppPublisher={#Nombre}), sin SignTool`

**Qué pasa.** Ni el .exe ni el instalador se firman: no hay SignTool en el .iss ni signtool en los .bat. NightkeeperPC.exe (51 MB, onefile + --uac-admin) se extrae en %TEMP% en cada arranque, un patrón que los motores heurísticos marcan seguido. En una herramienta que borra archivos, toca servicios y drivers, eso sale como 'Windows protegió su PC' más UAC con 'Editor desconocido'. AppPublisher es el nombre del producto y no tiene AppPublisherURL ni AppSupportURL, así que en Programas y características no hay a dónde reportar.

**Cómo arreglarlo.** Firmar con Azure Trusted Signing (barato) o con un certificado de SignPath para OSS; configurar SignTool en el .iss (SignTool=… y SignedUninstaller=yes). Publicar solo el instalador (onedir) y dejar de distribuir el onefile. Agregar AppPublisherURL, AppSupportURL (issues de GitHub) y AppUpdatesURL. En el README, documentar el paso 'Más información → Ejecutar de todas formas' y el SHA-256 de cada release.

## 56. La interfaz solo existe en español y no hay ninguna capa de traducción

*funcion_nueva · impacto medio · esfuerzo grande* — `nightkeeper/gui/*.py (unas 5 900 líneas con textos fijos); nightkeeper/core/sistema.py:78-80 y drivers.py:196 (el núcleo devuelve mensajes en español)`

**Qué pasa.** No hay QTranslator, self.tr() ni gettext en el repo; 'idioma' solo aparece para leer el _locales de las extensiones (arreglos.py:178). El núcleo también arma frases para el usuario, no códigos. El proyecto es MIT y está en GitHub, y sus pares en docs/09 (BleachBit, BCU, UniGetUI) son multilingües.

**Cómo arreglarlo.** Primero envolver los textos de la GUI con QCoreApplication.translate o self.tr() y generar .ts/.qm con pyside6-lupdate. Después hacer que el núcleo devuelva textos traducibles mediante una función _() única en un módulo i18n. Elegir el idioma según QLocale.system() con opción manual, y empezar por inglés. Conviene hacerlo antes de que crezcan más las páginas nuevas de la versión 1.8.

## 57. Desinstalador: el modo «estrecho» se activa con la ventana en su tamaño por defecto

*ux · impacto bajo · esfuerzo chico* — `nightkeeper/gui/pagina_desinstalador.py:312-321; nightkeeper/gui/ventana.py:137, 144, 151`

**Qué pasa.** La ventana abre a 1280 px, con 1+1 px de margen y una barra lateral fija de 236 px, así que la página mide 1042 px. El umbral es self.width() < 1050, por lo que al abrir ya se usan los textos cortos («Apps», «Restos viejos», «Monitor»). Además _datos_cabecera oculta el KPI «con bitácora» (not self._estrecha). La comparación de la línea 312 deja ese comportamiento, pensado para ventana chica, siempre activo en la ventana normal.

**Cómo arreglarlo.** Bajar el umbral (por ejemplo < 960, como Limpieza) o medir el ancho real que necesita la barra (sizeHint de la fila) en lugar de un número fijo.

## 58. Desinstalador: cada resize pisa el ancho que el usuario le dio a la columna «Editor»

*ux · impacto bajo · esfuerzo chico* — `nightkeeper/gui/pagina_desinstalador.py:322 (y 268-269)`

**Qué pasa.** La columna 1 se declara QHeaderView.Interactive para que el usuario la arrastre, pero resizeEvent llama siempre a resizeSection(1, max(150, min(300, ...))). Cualquier cambio de tamaño de la ventana (o el primer resize al mostrarse) deshace el ajuste manual.

**Cómo arreglarlo.** Aplicar ese ancho solo en el primer resize o cuando cambia _estrecha. También se puede guardar un flag cuando el usuario mueve la sección (sectionResized con origen del usuario) y no volver a tocarla.

## 59. Limpieza: con la ventana mínima nunca se ve cuánto se liberó

*ux · impacto bajo · esfuerzo chico* — `nightkeeper/gui/pagina_limpieza.py:150-156 (resizeEvent), 396-399 (_fin_limpieza)`

**Qué pasa.** Con la ventana mínima (1060 px) la página mide unos 822 px. resizeEvent oculta self.total por debajo de 960 px, con la idea de que «el mismo dato está en la cabecera». Pero tras limpiar, el monto liberado solo se escribe en self.total («Se liberaron X»). La barra de estado dice solo «Limpieza terminada.» y el KPI «Por limpiar» baja a lo que queda. El usuario no ve el resultado de la limpieza.

**Cómo arreglarlo.** Incluir el monto en self.libre(f'Limpieza terminada: se liberaron {...}.'). Otra opción es poner un dato temporal «Liberado ahora» en la cabecera.

## 60. Panel: si «Arreglar todo» o «Limpiar» fallan, el botón Arreglar queda apagado y el análisis viejo se queda guardado

*bug · impacto bajo · esfuerzo chico ✔ verificado* — `nightkeeper/gui/pagina_panel.py:566-573 (_fallo), 606-611 (arreglar), 583-596 (_limpiar)`

**Qué pasa.** arreglar() hace b_arreglar.setEnabled(False). En el camino bueno, _hecho llama a analizar() y el botón se recalcula. _fallo, que se reescribió en 1.8.0, solo reinicia BotonAnalisis, las fichas en «…» y la bitácora: no reactiva b_arreglar ni vuelve a analizar. Además _limpiar pone self.analisis = {} solo al final. Si falla a medias, quedan categorías ya borradas dentro de self.analisis, y f_basura sigue mostrando el tamaño viejo con su botón activo.

**Cómo arreglarlo.** En _fallo, si no había pasos «revisando…» (o sea, falló una limpieza o la liberación de RAM), hacer self.analisis = {} y llamar a self.analizar() para recalcular el estado real, o al menos b_arreglar.setEnabled(bool(self.datos)).

## 61. Drivers: la columna «Nueva ▲» indica un orden que la tabla no tiene

*ux · impacto bajo · esfuerzo chico* — `nightkeeper/gui/pagina_drivers.py:113-118`

**Qué pasa.** El título de la columna se cambia a texto fijo «Nueva  ▲» y se pinta del color de la sección, pero t_act nunca llama setSortingEnabled(True) (solo t_inst en la línea 122). Por eso _marcadas() puede seguir usando el índice de fila. El triángulo parece un indicador de orden y al hacer clic no pasa nada.

**Cómo arreglarlo.** Quitar el «▲» del texto (basta con color y tooltip para resaltar la columna) o hacer la tabla ordenable guardando el objeto en Qt.UserRole de la columna 0 y leyéndolo en _marcadas().

## 62. Rendimiento: la cabecera recalcula el estilo de sus etiquetas cada 2 segundos

*rendimiento · impacto bajo · esfuerzo chico* — `nightkeeper/gui/pagina_rendimiento.py:305-314 (_medir, timer de 2000 ms en 276-279); nightkeeper/gui/comunes.py:199-213`

**Qué pasa.** _medir corre cada 2 s aunque la página no esté visible y llama cabecera.dato('ram', ..., color=...). Cabecera.dato hace v.setStyleSheet(...) en cada llamada, aunque el color no cambie, y eso fuerza un re-polish. También hace e.ensurePolished(), mide la etiqueta con fontMetrics, llama setMinimumWidth y reasigna los tooltips. Es una invalidación de estilo y layout periódica sin cambio real.

**Cómo arreglarlo.** En Cabecera.dato, aplicar setStyleSheet, setText de la etiqueta y setMinimumWidth solo si cambian respecto al valor anterior (guardar el último color y etiqueta por clave). En _medir, saltarse la actualización de la cabecera si not self.isVisible().

## 63. Si winget no puede arrancar en la cuenta del usuario, se espera a ciegas hasta 30 min por paquete

*rendimiento · impacto bajo · esfuerzo chico* — `nightkeeper/core/actualizador.py:221-226 y 275`

**Qué pasa.** _como_usuario() registra e inicia una tarea interactiva y después solo comprueba cada segundo si existe codigo.txt hasta llegar al 'tiempo'. Si la tarea no arranca (el usuario cerró sesión, la política bloquea conhost --headless, o winget no está registrado para ese usuario), cada paquete 'usuario' bloquea 1800 s, y la búsqueda bloquea 300 s. Además, el nombre de tarea es fijo (TAREA_USUARIO): si la GUI y el mantenimiento programado coinciden, el '-Force' de uno sustituye la tarea del otro y el 'finally' de uno la borra.

**Cómo arreglarlo.** En el bucle, consultar Get-ScheduledTaskInfo (LastTaskResult / State): si la tarea quedó en 'Ready' con un resultado distinto de 267009 (corriendo) y no hay codigo.txt, cortar con el código real. Usar un nombre de tarea único por llamada, por ejemplo con el uuid que ya se genera para la carpeta.

## 64. Los programas recién actualizados siguen marcados y se cuentan en «Actualizar N»

*bug · impacto bajo · esfuerzo chico ✔ verificado* — `nightkeeper/gui/pagina_actualizar.py:264-279, 168-176`

**Qué pasa.** _hecho() pone «✓ Actualizado» y guarda el id en self.hechos, pero no desmarca la casilla. _marcados() y _contar() no excluyen los de hechos, así que el botón principal sigue diciendo «Actualizar 26» y otro clic vuelve a lanzar winget sobre lo que ya se actualizó.

**Cómo arreglarlo.** Al terminar bien, desmarcar y deshabilitar la casilla de esas filas, y dejarlas fuera de _marcados().

## 65. Los saltos de versión grande vienen marcados y solo se avisan en un tooltip

*ux · impacto bajo · esfuerzo chico* — `nightkeeper/gui/pagina_actualizar.py:198-207`

**Qué pasa.** _mayor() detecta el cambio de versión principal («Cambio grande de versión: puede traer cambios visibles»), pero solo lo pone en el tooltip de la celda «Nueva». La casilla sigue en a.marcado y entra en el «Actualizar 26» masivo.

**Cómo arreglarlo.** Mostrar el aviso en la columna «Resultado / aviso» o con un distintivo visible, y dejar desmarcados los saltos de versión principal, igual que los que traen aviso.

## 66. El mismo verbo «Actualizar» significa tres cosas distintas

*ux · impacto bajo · esfuerzo chico* — `nightkeeper/gui/pagina_desinstalador.py:231; gui/pagina_inicio.py:106; gui/ventana.py:180`

**Qué pasa.** En el Desinstalador, «Actualizar» (sin tooltip) solo recarga la lista. En Inicio, la misma acción se llama «Actualizar lista». La sección «Actualizar programas» instala versiones nuevas, y el botón de la barra de título «NightkeeperPC X disponible» actualiza la app. Un usuario no técnico puede creer que el botón del Desinstalador actualiza sus programas.

**Cómo arreglarlo.** Usar «Recargar lista» (o un icono ↻ con tooltip) para refrescar en todas las secciones, y dejar «Actualizar» solo para instalar versiones nuevas.

## 67. «Sin internet» no avisa que puede borrar la IP fija y la VPN, ni ofrece reiniciar

*ux · impacto bajo · esfuerzo chico* — `nightkeeper/core/arreglos.py:28-30; gui/pagina_herramientas.py:711-714`

**Qué pasa.** Ejecuta netsh winsock reset y netsh int ip reset. El diálogo solo aclara «no se borran redes Wi-Fi ni contraseñas», pero el reset de TCP/IP puede devolver a DHCP los adaptadores con IP fija y romper adaptadores de VPN. Dice «Al final hay que reiniciar», pero no hay ningún botón para reiniciar.

**Cómo arreglarlo.** Añadir «Si tu PC usa IP fija o una VPN, tendrás que volver a configurarla» y, al terminar, un botón «Reiniciar ahora / Más tarde».

## 68. El texto apagado y los «—» tienen poco contraste

*ux · impacto bajo · esfuerzo chico* — `nightkeeper/gui/tema.py:25, 291; gui/pagina_panel.py:58, 75-76`

**Qué pasa.** APAGADO = #566282 sobre el fondo de vidrio (≈ #1E2A40) da un contraste de unos 2.4:1. Se usa en los valores «—» de las tarjetas y de las cabeceras (las de Drivers, en la captura, casi no se ven) y en los botones deshabilitados. Las etiquetas de datos van a 10 px en mayúsculas con espaciado (datoEtiqueta).

**Cómo arreglarlo.** Usar TENUE (#8C9AB8, unos 5:1) en los marcadores de «sin dato» y subir datoEtiqueta a 11 px.

## 69. Activar o desactivar un programa retrasado lanza PowerShell en el hilo de la interfaz (unos 0.5-1 s por casilla)

*rendimiento · impacto bajo · esfuerzo chico* — `nightkeeper/gui/pagina_inicio.py:268 (_cambio -> inicio.cambiar) -> nightkeeper/core/inicio.py:112-115 (_ps Enable/Disable-ScheduledTask)`

**Qué pasa.** _cambio se conecta a itemChanged y llama inicio.cambiar directo. Para los elementos con subclave 'Retrasado' eso corre _ps(...) de forma síncrona. Un PowerShell simple tardó 0.55 s en esta PC (medí Get-AppxPackage con sistema.powershell), y además PowerShell carga el módulo ScheduledTasks. Los elementos del registro son instantáneos (winreg), así que solo los retrasados congelan la tabla.

**Cómo arreglarlo.** Si e.subclave == 'Retrasado', mover inicio.cambiar a en_fondo y bloquear esa fila mientras termina. Si falla, revertir la casilla en el callback, igual que ya hace el except OSError. Otra opción es usar schtasks /Change /ENABLE|/DISABLE, que tarda unos 50-100 ms en vez de PowerShell.

## 70. Los resultados de arranque medidos: 1.19 s hasta la ventana visible, 437 ms de imports, RSS 58→82 MB (169 MB con la plataforma windows)

*rendimiento · impacto bajo · esfuerzo chico* — `app.py:_abrir; nightkeeper/gui/ventana.py:131 VentanaPrincipal.__init__; nightkeeper/core/limpiadores.py:22 (import urllib.request)`

**Qué pasa.** Script de medición, sin la elevación: import de la GUI 0.249 s en caliente (python -X importtime: 437 ms para nightkeeper.gui.ventana, de ellos 162 ms en PySide6.QtCore). VentanaPrincipal() 0.614 s con perfilador. show() más los primeros eventos 0.082 s. En total 1.186 s desde que arranca el intérprete. limpiadores.py importa urllib.request al cargar el módulo y eso jala http.client, email y demás: 68 ms, aunque solo se usa al bajar winapp2. RSS: 58 MB antes de la ventana, 82 MB después del constructor, 90-91 MB tras 6 s con 14 hilos. Con la plataforma windows real llega a 169 MB, por los buffers de la ventana translúcida de 1280x800. Cambiar de página mide 0.000-0.001 s en las 9 páginas.

**Cómo arreglarlo.** Mover 'import urllib.request' dentro de bajar_winapp2 en limpiadores.py (unos 68 ms menos). Con eso y el hallazgo de Limpieza, el arranque baja de unos 1.2 s a menos de 0.9 s. No hace falta construir las páginas de forma diferida: las otras 8 juntas cuestan unos 0.2 s y cambiar de página ya es instantáneo.

## 71. El sondeo de programas cada 60 s es barato (16 ms en segundo plano), pero duplica la lectura del Desinstalador y sigue corriendo con la vigilancia apagada

*calidad · impacto bajo · esfuerzo chico* — `nightkeeper/gui/ventana.py:288-313 (_vigilar_instalaciones / _revisar_instalaciones)`

**Qué pasa.** des.listar_programas() tardó 0.016 s tres veces seguidas (103 programas). Corre en en_fondo, así que no bloquea la interfaz. Pero el timer arranca siempre (ventana.py:292) y lee el registro cada 60 s aunque rendimiento.ch_vigilar esté desmarcado: esa casilla solo se revisa en listo(), al decidir si muestra el aviso. Además el primer _revisar_instalaciones() del constructor y PaginaDesinstalador.cargar() (pagina_desinstalador.py:336) leen la misma lista por separado.

**Cómo arreglarlo.** Arrancar o parar self._vigia según ch_vigilar.toggled, y revisar la casilla al principio de _revisar_instalaciones. Como mejora opcional, en vez de sondear, esperar cambios con RegNotifyChangeKeyValue sobre las claves Uninstall en un hilo, o simplemente subir el intervalo a 5 min cuando la ventana está oculta. No es urgente: el costo medido es despreciable.

## 72. Al borrar restos se lanza un PowerShell Get-AppxPackage por cada app de la Tienda, en el hilo de la interfaz

*rendimiento · impacto bajo · esfuerzo chico* — `nightkeeper/gui/pagina_desinstalador.py:682 (_restos_borrados -> des.sigue_instalado en un bucle) -> nightkeeper/core/desinstalador.py:211-216`

**Qué pasa.** _restos_borrados es el callback de en_fondo, así que corre en el hilo de la interfaz. Recorre self.programas y llama des.sigue_instalado(p) para cada programa que tiene bitácora. Para p.tipo == 'tienda' eso es sistema.powershell('Get-AppxPackage | Where-Object ...', tiempo=120), medido en 0.551 s por llamada. Con N apps de la Tienda monitoreadas son N×0.55 s de ventana congelada, y hasta 120 s cada una si PowerShell se cuelga.

**Cómo arreglarlo.** Hacer la comprobación de sigue_instalado y borrar_bitacora dentro de trabajo(), en el hilo de fondo, antes de devolver el ResultadoRestos. Para las apps de la Tienda, un solo Get-AppxPackage que devuelva todos los PackageFullName y comparar contra ese conjunto.

## 73. No hay modo portable: los datos van siempre a Documentos y la autoactualización solo baja el instalador

*funcion_nueva · impacto bajo · esfuerzo chico* — `nightkeeper/core/sistema.py:128-142 (carpeta_datos); nightkeeper/core/version_nueva.py:1-6`

**Qué pasa.** carpeta_datos() fija Documentos\NightkeeperPC, y se usa en 27 sitios. version_nueva baja y abre el instalador de Inno Setup. Ya existe NightkeeperPC.exe suelto en la raíz del repo, y configuracion.py:8 propone copiar todo a una USB para dejar varias PCs iguales. Un técnico que arregla PCs ajenas quiere llevar la app en una USB sin instalar nada ni dejar rastro; BleachBit y CCleaner tienen versión portable.

**Cómo arreglarlo.** Si junto al .exe existe un archivo 'portable' (o nightkeeper.json con "portable": true), carpeta_datos() devolvería la carpeta del exe, y como todo pasa por esa función el cambio es pequeño. En ese modo, ocultar 'Mantenimiento automático' e 'Inicio retrasado', que crean tareas con la ruta del exe y se romperían al sacar la USB. Hacer que version_nueva baje un .zip publicado en el Release en lugar del instalador.

## 74. El archivo de hibernación no se muestra ni se ofrece reducirlo (cuesta GB en PCs con poca SSD)

*funcion_nueva · impacto bajo · esfuerzo chico* — `nightkeeper/core/limpieza.py:368-418; nightkeeper/core/rendimiento.py:129-152 (ya usa powercfg)`

**Qué pasa.** No aparecen hiberfil ni 'powercfg /h' en el repo. hiberfil.sys ocupa cerca del 40 % de la RAM (6 GB en una PC de 16 GB) y es el primer bloque gigante que muestran WizTree y WinDirStat. CCleaner y Advanced SystemCare tampoco lo explican bien: aquí cabe una opción honesta.

**Cómo arreglarlo.** En Herramientas, mostrar el tamaño de C:\hiberfil.sys y ofrecer 'powercfg /h /type reduced', que conserva el Inicio rápido y baja el archivo a cerca del 20 % de la RAM. Ofrecer 'Desactivar hibernación' (powercfg /h off) solo para PCs de escritorio, con la advertencia de que se pierden la hibernación y el Inicio rápido. Que siempre sea reversible con powercfg /h on y que no forme parte de 'Arreglar todo' ni de la ejecución programada.

## 75. Los drivers del catálogo se bajan de cualquier host https sin revisar el tamaño ni el resultado de expand

*seguridad · impacto bajo · esfuerzo chico ✔ verificado* — `nightkeeper/core/drivers.py:337-347; nightkeeper/core/kit_red.py:129-132`

**Qué pasa.** enlaces() saca la URL con la regex \.url = '(https://[^']+)' del HTML de DownloadDialog.aspx y acepta cualquier dominio. instalar_de_catalogo baja el .cab sin comparar con a.tamano y no revisa el código de salida de 'expand' (línea 345). Con un .cab truncado, _inf_nombra puede fallar con un mensaje engañoso ('no menciona este dispositivo'). pnputil sí exige firma del paquete, pero el .cab entero se procesa como admin sin validar el origen.

**Cómo arreglarlo.** Aceptar solo hosts *.download.windowsupdate.com y catalog.s.download.windowsupdate.com (urllib.parse) y comparar el tamaño con a.tamano. Revisar el código de salida de expand y dar un mensaje distinto para 'descarga dañada'. Opcional: revisar con Get-AuthenticodeSignature que el .cab esté firmado por Microsoft antes de expandirlo.

## 76. No hay recorrido de primer uso: los botones aparecen apagados sin explicar y Actualizar llama a winget sin preguntar

*ux · impacto bajo · esfuerzo medio* — `nightkeeper/gui/pagina_panel.py:65-66, 310-312; gui/pagina_actualizar.py:154-158; core/actualizador.py:245-246`

**Qué pasa.** No hay ninguna pantalla de bienvenida ni asistente (no aparece «bienvenid», «primer» u «onboarding» en gui/). En la primera captura del Panel, «Arreglar todo» y los cinco botones de las tarjetas están deshabilitados y tenues, sin un texto que diga «primero pulsa ANALIZAR». Al abrir Actualizar programas por primera vez se lanza winget sin preguntar (showEvent → buscar()), y se aceptan los acuerdos de origen de winget (--accept-source-agreements) sin que el usuario los vea.

**Cómo arreglarlo.** En el primer arranque, una tarjeta de 3 pasos (Analizar → revisar → Arreglar todo) y una opción para encender el mantenimiento automático. Mientras no haya análisis, poner como tooltip de los botones apagados «Pulsa ANALIZAR primero».
