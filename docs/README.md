# Documentación técnica de NightkeeperPC

Serie de artículos con estructura de artículo científico (resumen, problema, método, evaluación,
discusión, amenazas a la validez). Todo lo medido es reproducible con los scripts de
[`investigacion/`](../investigacion).

| # | Artículo | Tipo |
|---|---|---|
| 1 | [Arquitectura de un sistema de mantenimiento sin agentes residentes](01-arquitectura.md) | diseño |
| 2 | [Limpieza declarativa con invariantes de seguridad](02-limpieza.md) | diseño |
| 3 | [Detección de restos: nombre, grafo de referencias y diferencia de fotos](03-desinstalacion-y-restos.md) | algoritmo |
| 4 | [¿De quién es `HKEY_CURRENT_USER`? Identidad bajo elevación con otra cuenta](04-perfil-real-y-elevacion.md) | sistemas |
| 5 | [Escalonado óptimo del inicio de Windows (MILP, Gurobi)](05-inicio-escalonado.md) | experimento |
| 6 | [¿Cuándo correr el mantenimiento? Un óptimo que generaliza peor que una constante](06-ventana-mantenimiento.md) | experimento |
| 7 | [Lo que instala un optimizador comercial: inventario forense](07-ingenieria-inversa.md) | estudio de caso |
| 8 | [Fallos, aprendizajes, red flags, green flags y variantes](08-lecciones.md) | bitácora |
| 9 | [Trabajo relacionado: lo mejor de los proyectos libres parecidos](09-trabajo-relacionado.md) | revisión |
| 10 | [Versiones viejas de drivers y SMART con historial](10-driverstore-y-smart.md) | diseño + prueba |
| 11 | [Actualizar sin supervisión, confianza de los restos, CompactOS y clonar la configuración](11-politicas-confianza-compactos-clonar.md) | diseño + prueba |
| 12 | [Kit de drivers de red para PCs sin internet](12-kit-red-sin-internet.md) | diseño + prueba |
| 13 | [Limpiadores de la comunidad (winapp2.ini) y actualizar como el usuario de la sesión](13-winapp2-y-pasada-de-usuario.md) | diseño + prueba |
| 14 | [Reinstalar los programas en otra PC y avisar de versiones nuevas](14-reinstalar-programas-y-version-nueva.md) | diseño + prueba |
| 15 | [Informe del mantenimiento, firmas de lo que corre solo y archivos duplicados](15-informe-firmas-y-duplicados.md) | diseño + prueba |
| 16 | [Drivers sin Windows Update y bitácora del análisis](16-drivers-sin-windows-update-y-bitacora.md) | diseño + prueba |
| 17 | [Identidad por sección y logo nuevo](17-identidad-por-seccion-y-logo.md) | diseño + prueba |
| 18 | [Funciones nuevas de la 1.9: espacio, mi equipo, restauración, restos de Windows, hibernación y tareas de inicio](18-funciones-nuevas.md) | diseño + prueba |

**Cómo leerla.** Si vienes a usar el programa, basta el [README](../README.md). Si vienes a
construir algo parecido, empieza por el 8. Si vienes por la parte de optimización, el 5 y el 6.
