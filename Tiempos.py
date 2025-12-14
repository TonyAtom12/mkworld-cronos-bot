import json
import os

archivo_tiempos = "Tiempos.json"

def cargar_tiempos():
    if os.path.exists(archivo_tiempos):
        with open(archivo_tiempos, "r") as f:
            return json.load(f)
    else:
        return {}

def guardar_tiempos(tiempos):
    with open(archivo_tiempos, "w") as f:
        json.dump(tiempos, f, indent=4)

def agregar_tiempo(user_id, pista, tiempo_segundos, modo="normal"):
    tiempos = cargar_tiempos()

    if user_id not in tiempos:
        tiempos[user_id] = {"normal": {}, "nito": {}}

    if modo not in tiempos[user_id]:
        tiempos[user_id][modo] = {}

    tiempos[user_id][modo][pista] = tiempo_segundos
    guardar_tiempos(tiempos)

def obtener_tiempos_usuario(user_id, modo="normal"):
    tiempos = cargar_tiempos()
    usuario = tiempos.get(user_id, {})
    return usuario.get(modo, {})
