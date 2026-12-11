# 17. Un color por sección y el logo nuevo

NightkeeperPC junta tres programas: un limpiador, un desinstalador y un actualizador de
drivers y programas, más otras herramientas. En la versión 1.7 todas las secciones se veían
iguales. El usuario pidió «darle su toque a cada una de sus secciones» y rediseñar el logo.

## 17.1 Lo que comparten todas las secciones (`tema.py`, `comunes.py`, `efectos.py`, `ventana.py`)

- **`tema.SECCIONES`**: cada sección tiene un color principal, uno secundario y el color del texto
  que va encima de ellos. El ámbar, la menta, el acero, la lima y el fucsia llevan texto oscuro por contraste.

  | Sección | Colores |
  |---|---|
  | Panel | cian y violeta (la marca) |
  | Limpieza | menta |
  | Rendimiento | ámbar y naranja |
  | Desinstalador | coral |
  | Actualizar | azul |
  | Drivers | violeta |
  | Inicio | cielo |
  | Privacidad | índigo |
  | Herramientas | acero |
  | Espacio en disco (1.9) | lima |
  | Mi equipo (1.9) | fucsia |

- **Hoja de estilo por sección.** Cada página tiene la propiedad Qt `seccion="<clave>"`.
  `_qss_seccion` genera reglas `QWidget[seccion="x"] …` que recolorean lo de adentro:
  - botones principales, chips y casillas (con palomita SVG);
  - selección de tablas y barras de avance;
  - bordes de foco y barras de desplazamiento;
  - el botón del menú lateral.

  Las páginas no tienen que pintar nada a mano para tomar su color.
- **Cabecera** (`comunes.Cabecera`): el icono de la sección en un mosaico con su degradado, el título,
  una línea de explicación y, a la derecha, los datos clave. Cada página los pone con
  `self.cabecera.dato(clave, valor, etiqueta, color)`; `quitar_dato` oculta el dato y su raya.
- **Fondo**: los brillos del fondo toman los colores de la sección abierta.
- **`Medidor`**: acepta `colores=` y `alto_es_bueno=`, porque la puntuación de salud y el % protegido
  se leen al revés que la RAM.

## 17.2 Qué cambió en cada sección

Lo hicieron 9 agentes al mismo tiempo, uno por archivo de página, sin tocar archivos compartidos. Después,
un revisor independiente por sección miró capturas a 1400×900 y a 1060×660 y el diff, y corrigió
lo que encontró. Los datos de cada cabecera salen de lo que la página ya carga: no se agregaron
llamadas lentas al abrirla.

| Sección | Datos de la cabecera | Toque propio |
|---|---|---|
| Panel | (su propio encabezado) | Las cinco tarjetas llevan el color de la sección a la que llevan; la bitácora pinta cada paso con ese color; las fichas explican qué revisan antes de analizar |
| Limpieza | Por limpiar · marcadas · liberado en total | Barrita de tamaño por fila; títulos de grupo en menta |
| Rendimiento | Perfil activo · RAM en uso (· hibernación, solo si cabe) | Los perfiles son tarjetas con icono y la etiqueta «ACTIVO»; medidor ámbar |
| Desinstalador | Programas · espacio en disco (· restos, con bitácora) | Tamaños grandes en coral con barrita |
| Actualizar | Nuevas · marcadas · revisado | «Tienes → Nueva», con la nueva en azul |
| Drivers | Dispositivos · problemas · nuevos · fuente | Estado vacío explicativo; el selector de fuente y el botón Buscar forman un solo control |
| Inicio | Arrancan · desactivados · inicio retrasado · tareas («2 de 4») | Pastillas de estado: Activo, Desactivado, «a los 70 s»; etiqueta «Tarea» en «Desde dónde arranca» |
| Privacidad | Apagados · siguen encendidos | Medidor de «% protegido» y estados Apagado/Encendido con icono |
| Herramientas | Herramientas · discos · restauración (N puntos / Apagada / Ninguno) | Tarjetas de caja de herramientas con mosaico, agrupadas en «Reparar y revisar» y «Recuperar espacio» |
| Espacio en disco (1.9) | Analizado · archivos · libre en C: (ámbar con menos del 10 %) | Árbol con barrita de %, cifras en vivo con % real del disco |
| Mi equipo (1.9) | Encendida · RAM · por instalar (· batería) | Ficha en dos columnas con «Copiar ficha»; anillo de salud de la batería; avisos de Windows Update |

## 17.3 Por qué el logo es un búho

**Cómo se eligió.** Cuatro diseñadores independientes hicieron una propuesta cada uno: escudo con
luna, búho, luna con rayo y monograma N. Cada propuesta se dibujó en una hoja de prueba: 256, 48,
32 y 16 px, sobre fondo oscuro y claro, en la barra lateral y en la barra de tareas. Dos jueces las
calificaron:
- el escudo se leía mejor en chico, pero es la fórmula de cualquier antivirus o VPN;
- el búho era el más original y el que mejor encaja con «Nightkeeper», aunque en 16 px parecía
  un gato.

El usuario eligió el búho.

**Cómo se afinó.** Un diseñador lo ajustó y un crítico independiente lo revisó otra vez:

| Problema | Arreglo |
|---|---|
| En chico parecía gato | Cuerpo completo |
| No se veía el pico | Pico ámbar visible |
| Ojos de distinto color | Ojos idénticos con párpado, «vigilante» y no caricaturesco |
| Se perdía en barras oscuras | Borde con el degradado de la marca |

Además hay un dibujo simplificado para 16 a 24 px (`nightkeeper_chico.svg`).
`herramientas_dev/generar_icono.py` arma el `.ico` con nueve tamaños (en hasta 24 px usa el dibujo
chico). Las imágenes del asistente del instalador están en `instalador/asistente_*.bmp`.

## 17.4 Scripts para sacar capturas y armar el icono

- `herramientas_dev/capturas.py <carpeta> [secciones]`: captura cada sección sin pulsar nada.
  `NK_TAM=1060x660` la captura en el tamaño mínimo.
- `herramientas_dev/render_logo.py <svg> <carpeta>`: hoja de prueba de un logo.
- `herramientas_dev/generar_icono.py <svg> [svg_chico]`: escribe los archivos de `recursos/`.

## 17.5 Lo que no se revisó del todo

- Las capturas no pulsan botones: los estados después de buscar, limpiar o instalar se revisaron
  con datos de prueba o leyendo el código. El análisis del Panel sí se corrió real, porque solo lee.
- Algunas páginas resuelven en su propio archivo cosas que pidieron a la parte común. La subclase de
  `Medidor` para «alto es bueno» quedó en Panel y en Privacidad antes de que existiera el parámetro.
