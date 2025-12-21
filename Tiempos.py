import json
import os

archivo_tiempos = "Tiempos.json"


def cargar_tiempos():
    if os.path.exists(archivo_tiempos):
        with open(archivo_tiempos, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def guardar_tiempos(tiempos):
    with open(archivo_tiempos, "w", encoding="utf-8") as f:
        json.dump(tiempos, f, indent=4)


def _asegurar_estructura(tiempos):
    """
    Garantiza que existen los bloques active y legacy
    """
    tiempos.setdefault("active", {})
    tiempos.setdefault("legacy", {})
    return tiempos


def agregar_tiempo(user_id, pista, tiempo_segundos, modo="normal"):
    tiempos = cargar_tiempos()
    tiempos = _asegurar_estructura(tiempos)

    usuario = tiempos["active"].setdefault(
        user_id,
        {"normal": {}, "nito": {}}
    )

    usuario.setdefault("normal", {})
    usuario.setdefault("nito", {})

    usuario[modo][pista] = tiempo_segundos
    guardar_tiempos(tiempos)


def obtener_tiempos_usuario(user_id, modo="normal"):
    tiempos = cargar_tiempos()
    tiempos = _asegurar_estructura(tiempos)

    return tiempos["active"].get(user_id, {}).get(modo, {})


def obtener_tiempos_usuario_completo(user_id):
    tiempos = cargar_tiempos()
    tiempos.setdefault("active", {})
    usuario = tiempos["active"].get(user_id, {})
    return {
        "normal": usuario.get("normal", {}),
        "nito": usuario.get("nito", {})
    }
