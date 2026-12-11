"""Ajustes de privacidad de Windows. Cada uno guarda el valor que habia antes para poder deshacerlo.

Si un ajuste ya lo puso la empresa (politica de grupo o Intune), se muestra como «Lo controla tu
organizacion» y no se toca: Windows lo regresaria de todos modos.

Limite al desinstalar: lo que habia antes se guarda por usuario (Documentos\\NightkeeperPC\\
privacidad.json) y los ajustes HKCU son de ese usuario. El desinstalador deshace solo los del
usuario que tiene la sesion abierta al desinstalar (perfil.ajustar() apunta HKCU y Documentos a
el). Si otro usuario de la PC aplico ajustes, siguen puestos: para quitarlos, que ese usuario los
desmarque en Privacidad antes de desinstalar. Recorrer las colmenas de los demas usuarios (cargarlas
con «reg load» cuando no tienen sesion) no se hace a proposito: es arriesgado en un desinstalador.
"""
from __future__ import annotations

import json
import winreg
from dataclasses import dataclass, field

from . import sistema

HKCU, HKLM = "HKCU", "HKLM"
CDM = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
ADV = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"


@dataclass
class Ajuste:
    clave: str
    nombre: str
    descripcion: str
    valores: list[tuple[str, str, str, int]] = field(default_factory=list)   # (colmena, ruta, nombre, valor privado)
    nota: str = ""
    recomendado: bool = True    # entra en «Marcar lo recomendado» (Copilot y Recall no: son funciones que hay quien usa)

    @property
    def requiere_admin(self) -> bool:
        return any(c == HKLM or r.lower().startswith(r"software\policies") for c, r, _, _ in self.valores)


AJUSTES = [
    Ajuste("publicidad", "Identificador de publicidad",
           "Las apps dejan de usar un número que te identifica para mostrarte anuncios a tu medida.",
           [(HKCU, r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", "Enabled", 0)]),
    Ajuste("sugerencias", "Anuncios y sugerencias de Windows",
           "Quita las sugerencias del menú Inicio, Configuración y la pantalla de bloqueo, y evita "
           "que Windows instale apps promocionadas.",
           [(HKCU, CDM, "SubscribedContent-338388Enabled", 0), (HKCU, CDM, "SubscribedContent-338389Enabled", 0),
            (HKCU, CDM, "SubscribedContent-353694Enabled", 0), (HKCU, CDM, "SubscribedContent-353696Enabled", 0),
            (HKCU, CDM, "SubscribedContent-338387Enabled", 0), (HKCU, CDM, "SystemPaneSuggestionsEnabled", 0),
            (HKCU, CDM, "SilentInstalledAppsEnabled", 0), (HKCU, CDM, "SoftLandingEnabled", 0)]),
    Ajuste("recomendaciones", "Recomendaciones en el menú Inicio",
           "Quita consejos, accesos y apps recomendadas del menú Inicio.",
           [(HKCU, ADV, "Start_IrisRecommendations", 0)], nota="Se nota al cerrar sesión y volver a entrar."),
    Ajuste("experiencias", "Consejos y anuncios según tu uso",
           "Microsoft deja de usar lo que registra de tu uso de Windows para mostrarte consejos y "
           "anuncios. En Configuración se llama «Experiencias personalizadas».",
           [(HKCU, r"Software\Microsoft\Windows\CurrentVersion\Privacy",
             "TailoredExperiencesWithDiagnosticDataEnabled", 0)]),
    Ajuste("opiniones", "Encuestas de Windows",
           "Windows deja de pedirte opiniones y calificaciones (frecuencia de comentarios).",
           [(HKCU, r"Software\Microsoft\Siuf\Rules", "NumberOfSIUFInPeriod", 0)]),
    Ajuste("bing", "Resultados de Bing en la búsqueda",
           "La búsqueda del menú Inicio busca solo en el equipo; lo escrito no se envía a Bing.",
           [(HKCU, r"Software\Policies\Microsoft\Windows\Explorer", "DisableSearchBoxSuggestions", 1),
            (HKCU, r"Software\Microsoft\Windows\CurrentVersion\Search", "BingSearchEnabled", 0)],
           nota="Se nota al cerrar sesión y volver a entrar."),
    Ajuste("copilot", "Copilot (asistente con IA)",
           "Desactiva Copilot de Windows y quita su botón de la barra de tareas.",
           [(HKCU, r"Software\Policies\Microsoft\Windows\WindowsCopilot", "TurnOffWindowsCopilot", 1),
            (HKCU, ADV, "ShowCopilotButton", 0)], nota="Se nota al cerrar sesión y volver a entrar.",
           recomendado=False),
    Ajuste("recall", "Recall (capturas de pantalla con IA)",
           "Windows deja de guardar capturas de la pantalla para buscarlas después. Solo en equipos "
           "Copilot+.",
           [(HKCU, r"Software\Policies\Microsoft\Windows\WindowsAI", "DisableAIDataAnalysis", 1)],
           recomendado=False),
    Ajuste("actividad", "Historial de actividad",
           "Windows deja de guardar la lista de apps y archivos que usas y de subirla a la nube.",
           [(HKLM, r"SOFTWARE\Policies\Microsoft\Windows\System", "PublishUserActivities", 0),
            (HKLM, r"SOFTWARE\Policies\Microsoft\Windows\System", "UploadUserActivities", 0)]),
    Ajuste("telemetria", "Datos enviados a Microsoft al mínimo",
           "Windows envía a Microsoft solo los datos de uso obligatorios (telemetría). En Home y Pro "
           "ese es el mínimo; en Enterprise se dejan de enviar.",
           [(HKLM, r"SOFTWARE\Policies\Microsoft\Windows\DataCollection", "AllowTelemetry", 0)]),
]


def _raiz(colmena: str):
    return winreg.HKEY_CURRENT_USER if colmena == HKCU else winreg.HKEY_LOCAL_MACHINE


def _leer(colmena: str, ruta: str, nombre: str):
    try:
        with winreg.OpenKey(_raiz(colmena), ruta, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            return winreg.QueryValueEx(k, nombre)[0]
    except OSError:
        return None


def _escribir(colmena: str, ruta: str, nombre: str, valor) -> None:
    if valor is None:
        try:
            with winreg.OpenKey(_raiz(colmena), ruta, 0, winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as k:
                winreg.DeleteValue(k, nombre)
        except FileNotFoundError:
            pass
        return
    with winreg.CreateKeyEx(_raiz(colmena), ruta, 0, winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as k:
        winreg.SetValueEx(k, nombre, 0, winreg.REG_DWORD, int(valor))


# ---------------------------------------------------------------- lo que habia antes
def _ruta_guardado():
    return sistema.carpeta_datos() / "privacidad.json"


def _guardados() -> dict:
    try:
        with open(_ruta_guardado(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _guardar(datos: dict) -> None:
    with open(_ruta_guardado(), "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=1)


# ---------------------------------------------------------------- estado
@dataclass
class Estado:
    ajuste: Ajuste
    activo: bool              # la opcion privada esta puesta
    empresa: bool             # lo controla una politica que no puso NightkeeperPC
    puede: bool               # hay permisos para cambiarlo


def estados() -> list[Estado]:
    guardados = _guardados()
    admin = sistema.es_admin()
    salida = []
    for a in AJUSTES:
        activo = all(_leer(c, r, n) == v for c, r, n, v in a.valores)
        empresa = False
        for c, r, n, v in a.valores:
            if r.lower().startswith(r"software\policies") and a.clave not in guardados:
                actual = _leer(c, r, n)
                if actual is not None:      # la politica ya estaba antes de NightkeeperPC
                    empresa = True
        salida.append(Estado(a, activo, empresa, admin or not a.requiere_admin))
    return salida


def aplicar(cambios: dict[str, bool]) -> list[str]:
    """cambios: {clave: True para la opcion privada, False para dejar como estaba}. Devuelve errores."""
    guardados = _guardados()
    errores = []
    por_clave = {a.clave: a for a in AJUSTES}
    for clave, privado in cambios.items():
        a = por_clave[clave]
        try:
            if privado:
                if clave not in guardados:
                    guardados[clave] = [[c, r, n, _leer(c, r, n)] for c, r, n, _ in a.valores]
                for c, r, n, v in a.valores:
                    _escribir(c, r, n, v)
            else:
                antes = {(c, r, n): v for c, r, n, v in guardados.get(clave, [])}
                for c, r, n, _ in a.valores:
                    # sin registro de lo anterior: quitar el valor (Windows usa su opcion de fabrica)
                    _escribir(c, r, n, antes.get((c, r, n)))
                guardados.pop(clave, None)
        except OSError as e:
            errores.append(f"{a.nombre}: {e.strerror or e}")
    _guardar(guardados)
    return errores
