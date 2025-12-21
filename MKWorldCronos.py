import os
import discord
from discord.ext import commands
from discord import app_commands
from Tracks import tracks_por_copa
import unicodedata
from discord.app_commands import checks
from discord import Embed
from Tiempos import agregar_tiempo, cargar_tiempos, guardar_tiempos, obtener_tiempos_usuario,obtener_tiempos_usuario_completo
import re
import random
from collections import defaultdict
from math import ceil

intents = discord.Intents.default()
intents.members = True
intents.message_content = True
MAX_FIELDS = 25

bot = commands.Bot(command_prefix='!', intents=intents)
tree = bot.tree  # Para los slash commands

# --- Funciones auxiliares ---

def mover_usuario_a_legacy(tiempos, user_id: str):
    tiempos.setdefault("active", {})
    tiempos.setdefault("legacy", {})

    # Compatibilidad con estructura antigua
    if user_id in tiempos:
        tiempos["active"][user_id] = tiempos.pop(user_id)

    if user_id not in tiempos["active"]:
        return False  # no existe o ya está en legacy

    tiempos["legacy"][user_id] = tiempos["active"].pop(user_id)
    return True


def normalizar(texto):
    texto = texto.lower()
    return ''.join(
        c for c in unicodedata.normalize('NFD', texto)
        if unicodedata.category(c) != 'Mn'
    )

def parsear_tiempo(tiempo_str):
    tiempo_str = tiempo_str.strip().replace(",", ".")  # por si usan coma decimal
    partes = tiempo_str.split(":")
    try:
        if len(partes) == 1:
            return float(partes[0])
        elif len(partes) == 2:
            minutos = int(partes[0])
            segundos = float(partes[1])
            return minutos * 60 + segundos
        else:
            raise ValueError("Formato inválido")
    except ValueError:
        raise ValueError("Formato inválido")

def formato_bonito(segundos):
    minutos = int(segundos) // 60
    segs = segundos % 60
    return f"{minutos}:{segs:05.2f}"

def Obtener_Nombre_Completo(codigo):
    codigo = codigo.upper()
    for copa in tracks_por_copa:
        pistas = copa["pistas"]
        for clave in pistas:
            if clave.upper() == codigo:
                return pistas[clave]
    return codigo

def encontrar_codigo_por_nombre(nombre_busqueda):
    nombre_busqueda = nombre_busqueda.lower()
    for copa in tracks_por_copa:
        for codigo, nombre_completo in copa["pistas"].items():
            if nombre_busqueda in nombre_completo.lower():
                return codigo
    return None

def guardar_tiempos_usuario(user_id, tiempos_usuario):
    tiempos = cargar_tiempos()
    tiempos.setdefault("active", {})
    tiempos["active"][user_id] = tiempos_usuario
    guardar_tiempos(tiempos)


# Para autocompletado: lista con (nombre_pista, codigo)
lista_pistas = []
for copa in tracks_por_copa:
    for codigo, nombre in copa["pistas"].items():
        lista_pistas.append((nombre, codigo))


# --- Eventos y comandos ---

@bot.event
async def on_ready():
    print(f'Bot conectado como {bot.user}')
    await tree.sync()
    print("Slash commands sincronizados")

@bot.command()
async def hola(ctx):
    await ctx.send('¡Hola!')

CARPETA_IMAGENES = "Miniaturas MKW"  # Carpeta con las imágenes

@bot.command()
async def pista_aleatoria(ctx):
    copa = random.choice(tracks_por_copa)
    pista_abrev, pista_nombre = random.choice(list(copa["pistas"].items()))
    copa_nombre = copa["nombre"]

    embed = discord.Embed(
        title=f"🏁 {copa_nombre}",
        description=f"Tienes que cronear **{pista_nombre}**, ¡ánimo!",
        color=discord.Color.random()
    )
    ruta_imagen = os.path.join(CARPETA_IMAGENES, f"{pista_abrev}.png")
    if os.path.isfile(ruta_imagen):
        archivo = discord.File(ruta_imagen, filename=f"{pista_abrev}.png")
        embed.set_image(url=f"attachment://{pista_abrev}.png")
        await ctx.send(embed=embed, file=archivo)
    else:
        await ctx.send(embed=embed)

@bot.command()
async def tracks(ctx, *, nombre_copa: str = None):
    if nombre_copa is None:
        embed = Embed(title="Lista de Copas y Pistas", color=0x00ff00)
        for copa in tracks_por_copa:
            pistas_texto = ""
            for abrev, nombre in copa["pistas"].items():
                pistas_texto += f"{nombre} — `{abrev}`\n"
            embed.add_field(name=copa["nombre"], value=pistas_texto, inline=False)
        await ctx.send(embed=embed)
    else:
        nombre_copa_norm = normalizar(nombre_copa.strip())
        encontrada = None
        for copa in tracks_por_copa:
            if nombre_copa_norm in normalizar(copa["nombre"]):
                encontrada = copa
                break
        if encontrada:
            embed = Embed(title=f"Copa: {encontrada['nombre']}", color=0x00ff00)
            pistas_texto = ""
            for abrev, nombre in encontrada["pistas"].items():
                pistas_texto += f"{nombre} — `{abrev}`\n"
            embed.description = pistas_texto
            await ctx.send(embed=embed)
        else:
            await ctx.send(f"No encontré la copa llamada '{nombre_copa}'. Intenta con otro nombre.")

def encontrar_codigo_por_nombre(nombre_busqueda):
    nombre_busqueda = nombre_busqueda.lower()
    for copa in tracks_por_copa:
        for codigo, nombre_completo in copa["pistas"].items():
            if nombre_busqueda in nombre_completo.lower():
                return codigo
    return None

def Obtener_Nombre_Completo(codigo):
    codigo = codigo.upper()
    for copa in tracks_por_copa:
        pistas = copa["pistas"]
        for clave in pistas:
            if clave.upper() == codigo:
                return pistas[clave]
    return codigo


def chunk(seq, size=MAX_FIELDS):
    for i in range(0, len(seq), size):
        yield seq[i:i+size]

def add_fields_with_limits(embed: discord.Embed, fields):
    """
    fields: iterable de tuplas (name, value, inline)
    Recorta name/value a los límites de Discord.
    """
    for name, value, inline in fields:
        name  = str(name)[:256]
        value = str(value)[:1024]
        embed.add_field(name=name, value=value, inline=bool(inline))
    return embed

async def send_embed_fields_paginated_ctx(ctx, base_title, base_color, fields):
    """
    Envía N mensajes si hay más de 25 fields. `fields` es lista de (name, value, inline)
    """
    total_pages = max(1, ceil(len(fields) / MAX_FIELDS))
    for idx, group in enumerate(chunk(fields), start=1):
        embed = discord.Embed(title=base_title, color=base_color)
        add_fields_with_limits(embed, group)
        if total_pages > 1:
            embed.set_footer(text=f"Página {idx}/{total_pages}")
        await ctx.send(embed=embed)

async def send_embed_fields_paginated_inter(interaction: discord.Interaction, base_title, base_color, fields):
    """
    Igual que la anterior pero para slash commands (interaction).
    Si hay varias páginas, hace defer y usa followups.
    """
    pages = list(chunk(fields))
    if len(pages) == 1:
        embed = discord.Embed(title=base_title, color=base_color)
        add_fields_with_limits(embed, pages[0])
        await interaction.response.send_message(embed=embed)
        return

    await interaction.response.defer()
    total_pages = len(pages)
    for idx, group in enumerate(pages, start=1):
        embed = discord.Embed(title=base_title, color=base_color)
        add_fields_with_limits(embed, group)
        embed.set_footer(text=f"Página {idx}/{total_pages}")
        await interaction.followup.send(embed=embed)
@bot.command()
async def top(ctx, cantidad: int, *, pista: str = None):
    modo = "normal"
    if pista and "shroomless" in pista.lower():
        modo = "nito"
        pista = pista.lower().replace("shroomless", "").strip()

    tiempos_raw = cargar_tiempos()
    tiempos = tiempos_raw.get("active", tiempos_raw)

    fields = []
    title = f"🏆 Top {cantidad} {'de ' + pista if pista else 'de todas las pistas'} ({modo})"
    color = discord.Color.gold()

    if pista:
        codigo_pista = encontrar_codigo_por_nombre(pista)
        if not codigo_pista:
            await ctx.send(f"❌ No se encontró ninguna pista con el nombre: `{pista}`")
            return

        resultados = []
        for user_id, modos in tiempos.items():
            tiempos_modo = modos.get(modo, {})
            if codigo_pista in tiempos_modo:
                resultados.append((user_id, tiempos_modo[codigo_pista]))

        resultados.sort(key=lambda x: x[1])
        resultados = resultados[:cantidad]

        nombre_completo = Obtener_Nombre_Completo(codigo_pista)
        title = f"🏁 Top {cantidad} de __{nombre_completo}__ ({modo})"

        for user_id, tiempo in resultados:
            member = ctx.guild.get_member(int(user_id)) if ctx.guild else None
            nombre = member.display_name if member else f"Usuario {user_id}"
            fields.append((nombre, formato_bonito(tiempo), False))
    else:
        # Top por pista (puede explotar de fields => paginamos)
        por_pista = {}
        for user_id, modos in tiempos.items():
            tiempos_modo = modos.get(modo, {})
            for abrev, tiempo in tiempos_modo.items():
                por_pista.setdefault(abrev, []).append((user_id, tiempo))

        for abrev, lista in por_pista.items():
            lista.sort(key=lambda x: x[1])
            top_n = lista[:cantidad]
            nombre_completo = Obtener_Nombre_Completo(abrev)

            texto = []
            for user_id, tiempo in top_n:
                member = ctx.guild.get_member(int(user_id)) if ctx.guild else None
                nombre = member.display_name if member else f"Usuario {user_id}"
                texto.append(f"**{nombre}** — `{formato_bonito(tiempo)}`")
            fields.append((f"__{nombre_completo}__", "\n".join(texto)[:1024], False))

    await send_embed_fields_paginated_ctx(ctx, title, color, fields)



@bot.command()
async def mis_tiempos(ctx):
    user_id = str(ctx.author.id)
    datos = obtener_tiempos_usuario_completo(user_id)

    normal = datos.get("normal", {})
    nito = datos.get("nito", {})

    if not normal and not nito:
        await ctx.send("❌ No tienes tiempos guardados aún.")
        return

    embed = discord.Embed(
        title="🕓 Tiempos guardados",
        description=f"Tiempos registrados por {ctx.author.display_name}",
        color=discord.Color.green()
    )

    embed.set_thumbnail(url=ctx.author.display_avatar.url)

    if normal:
        for pista, tiempo in normal.items():
            nombre = Obtener_Nombre_Completo(pista)
            embed.add_field(
                name=f"🏁 {nombre}",
                value=formato_bonito(tiempo),
                inline=True
            )

    if nito:
        for pista, tiempo in nito.items():
            nombre = Obtener_Nombre_Completo(pista)
            embed.add_field(
                name=f"🍄❌ {nombre}",
                value=formato_bonito(tiempo),
                inline=True
            )

    await ctx.send(embed=embed)


@bot.command()
async def borrar_tiempo(ctx, pista_abrev: str, modo: str = "normal"):
    user_id = str(ctx.author.id)
    pista_abrev = pista_abrev.upper()
    modo = "nito" if modo.lower() == "nito" else "normal"

    tiempos = cargar_tiempos()
    tiempos.setdefault("active", {})

    usuario = tiempos["active"].get(user_id)
    if not usuario or pista_abrev not in usuario.get(modo, {}):
        await ctx.send("❌ No tienes ese tiempo guardado.")
        return

    usuario[modo].pop(pista_abrev)
    guardar_tiempos(tiempos)
    await ctx.send("✅ Tiempo borrado correctamente.")


@bot.command(name="ayuda")
async def ayuda(ctx):
    embed = discord.Embed(title="📘 Comandos disponibles", color=0x3498db)

    embed.add_field(name="!hola", value="Saluda al bot", inline=False)
    embed.add_field(
        name="!tracks [nombre_copa]",
        value="Muestra las pistas de la copa, o la lista de copas si no se especifica.",
        inline=False
    )
    embed.add_field(
        name="!top <cantidad> [pista] [modo]",
        value=(
            "Muestra el top de tiempos.\n"
            "• `modo` puede ser `nito` (shroomless) o se omite para con setas.\n"
            "• Ej: `!top 5`, `!top 3 rainbow road nito`"
        ),
        inline=False
    )
    embed.add_field(
        name="!mis_tiempos",
        value="Muestra tus tiempos guardados, incluyendo los de modo shroomless (nito).",
        inline=False
    )
    embed.add_field(
        name="!borrar_tiempo <pista> [modo]",
        value=(
            "Borra tu tiempo guardado para la pista indicada.\n"
            "• Usa `modo` como `nito` si quieres borrar el tiempo shroomless.\n"
            "• Ej: `!borrar_tiempo yoshi valley`, `!borrar_tiempo yoshi valley nito`"
        ),
        inline=False
    )
    embed.add_field(
        name="!pista_aleatoria",
        value="Selecciona una pista aleatoria para cronear (modo normal o nito).",
        inline=False
    )
    embed.add_field(
        name="/guardar_tiempo",
        value=(
            "Comando slash para guardar tiempo con autocompletado de pista.\n"
            "• Puedes añadir el parámetro `modo: shroomless` para guardarlo sin setas.\n"
            "• Ej: `/guardar_tiempo pista: Yoshi Valley tiempo: 1:25.30 modo: shroomless`"
        ),
        inline=False
    )

    await ctx.send(embed=embed)


# --- Slash command con autocompletado ---

async def pista_autocomplete(interaction: discord.Interaction, current: str):
    # Filtra las pistas que contienen la cadena 'current' (insensible a mayúsculas)
    opciones = [
        app_commands.Choice(name=nombre, value=codigo)
        for nombre, codigo in lista_pistas if current.lower() in nombre.lower()
    ]
    return opciones[:25]  # max 25 opciones para autocomplete

@tree.command(name="legacy_mandar", description="Mueve un jugador a legacy (mantiene sus tiempos)")
@checks.has_permissions(administrator=True)
@app_commands.describe(usuario="Jugador que quieres mover a legacy")
async def legacy_mandar(
    interaction: discord.Interaction,
    usuario: discord.Member
):
    tiempos = cargar_tiempos()
    uid = str(usuario.id)

    movido = mover_usuario_a_legacy(tiempos, uid)

    if not movido:
        await interaction.response.send_message(
            f"⚠️ **{usuario.display_name}** ya está en legacy o no tiene tiempos.",
            ephemeral=True
        )
        return

    guardar_tiempos(tiempos)

    await interaction.response.send_message(
        f"📦 **{usuario.display_name}** ha sido movido a **LEGACY**.\n"
        f"Sus tiempos se conservan intactos.",
        ephemeral=False
    )


@legacy_mandar.error
async def legacy_mandar_error(interaction: discord.Interaction, error):
    if isinstance(error, app_commands.errors.MissingPermissions):
        await interaction.response.send_message(
            "⛔ No tienes permisos para usar este comando.",
            ephemeral=True
        )




@tree.command(name="guardar_tiempo", description="Guarda tu tiempo para una pista")
@app_commands.describe(
    pista="Nombre de la pista",
    tiempo="Tiempo en formato mm:ss.xx o ss.xx",
    modo="Modo opcional: pon 'shroomless' para guardar sin setas"
)
@app_commands.autocomplete(pista=pista_autocomplete)
async def slash_guardar_tiempo(
    interaction: discord.Interaction,
    pista: str,
    tiempo: str,
    modo: str = None
):
    try:
        segundos = parsear_tiempo(tiempo)
    except ValueError:
        await interaction.response.send_message(
            "❌ Formato de tiempo inválido.\n"
            "Formatos válidos:\n"
            "`87.04` → segundos\n"
            "`1:27.04` → minutos:segundos.milisegundos\n",
            ephemeral=True
        )
        return

    if segundos > 600:
        await interaction.response.send_message(
            "⚠️ Ese tiempo parece muy largo. ¿Estás seguro que el formato es correcto?",
            ephemeral=True
        )
        return

    pista_abrev = pista
    user_id = str(interaction.user.id)

    modo_key = "nito" if (modo and modo.lower() == "shroomless") else "normal"
    tiempos_usuario = obtener_tiempos_usuario(user_id, modo=modo_key)
    tiempo_anterior = tiempos_usuario.get(pista_abrev)

    if tiempo_anterior is None or segundos < tiempo_anterior:
        agregar_tiempo(user_id, pista_abrev, segundos, modo=modo_key)
        tiempo_bonito = formato_bonito(segundos)
        nombre_completo = Obtener_Nombre_Completo(pista_abrev)

        if tiempo_anterior is None:
            await interaction.response.send_message(
                f"✅ Tiempo `{tiempo_bonito}` guardado para **{nombre_completo}** ({modo_key})."
            )
        else:
            mejora = tiempo_anterior - segundos
            mejora_bonita = formato_bonito(mejora)
            await interaction.response.send_message(
                f"🎉 ¡Nuevo récord en **{nombre_completo}** ({modo_key})! Tiempo guardado: `{tiempo_bonito}`. "
                f"Mejoraste `{mejora_bonita}` respecto a tu tiempo anterior."
            )
    else:
        tiempo_bonito = formato_bonito(tiempo_anterior)
        await interaction.response.send_message(
            f"⏳ Ya tienes un mejor tiempo guardado en esa pista: `{tiempo_bonito}` ({modo_key}). "
            f"No se actualizó.",
            ephemeral=True
        )

@tree.command(name="top", description="Muestra el top de tiempos (global o por pista)")
@app_commands.describe(cantidad="Número de jugadores a mostrar", pista="Nombre de la pista")
@app_commands.autocomplete(pista=pista_autocomplete)
async def slash_top(interaction: discord.Interaction, cantidad: int, pista: str = None):
    tiempos_raw = cargar_tiempos()
    tiempos = tiempos_raw.get("active", tiempos_raw)
    resultados = []

    modo = "normal"  # mismo criterio que !top

    if pista:
        pista_abrev = pista
        for user_id, modos in tiempos.items():
            tiempos_modo = modos.get(modo, {})
            if pista_abrev in tiempos_modo:
                resultados.append((user_id, tiempos_modo[pista_abrev]))
    else:
        for user_id, modos in tiempos.items():
            tiempos_modo = modos.get(modo, {})
            for abrev, tiempo in tiempos_modo.items():
                resultados.append((user_id, tiempo, abrev))


    resultados.sort(key=lambda x: x[1])
    resultados = resultados[:cantidad]

    if pista:
        nombre_completo = Obtener_Nombre_Completo(pista_abrev)
        embed = discord.Embed(
            title=f"🏆 Top {cantidad} en {nombre_completo}",
            color=discord.Color.gold()
        )
    else:
        embed = discord.Embed(
            title=f"🏆 Top {cantidad} global",
            color=discord.Color.gold()
        )

    for entry in resultados:
        user_id = entry[0]
        tiempo = entry[1]
        pista_abrev = pista if pista else entry[2]

        member = interaction.guild.get_member(int(user_id)) if interaction.guild else None
        nombre = member.display_name if member else f"Usuario {user_id}"
        tiempo_bonito = formato_bonito(tiempo)
        pista_nombre = Obtener_Nombre_Completo(pista_abrev)

        if pista:
            embed.add_field(name=nombre, value=tiempo_bonito, inline=False)
        else:
            embed.add_field(name=f"{nombre} — {pista_nombre}", value=tiempo_bonito, inline=False)

    await interaction.response.send_message(embed=embed)

@bot.command(name="podium")
async def podium(ctx):
    """
    Clasificación por medallas (solo modo normal).
    Asigna por pista. Empates reciben la misma medalla.
    Muestra podio (top 3) con sus avatares y un top-10 resumido.
    """
    tiempos_raw = cargar_tiempos()
    tiempos = tiempos_raw.get("active", tiempos_raw)
    
    # 1) Recolectar tiempos por pista en modo normal
    por_pista = defaultdict(list)  # track -> [(user_id, time)]
    for user_id, modos in tiempos.items():
        # Estructura defensiva por si hay datos antiguos sin "normal"
        if isinstance(modos, dict) and "normal" in modos:
            tnorm = modos.get("normal", {})
        else:
            # fallback: si el valor ya es {track: time}
            tnorm = modos if isinstance(modos, dict) else {}
        for track, t in tnorm.items():
            por_pista[track].append((user_id, t))

    # 2) Contabilizar medallas por usuario (con empates exactos)
    medallas = defaultdict(lambda: {"oro": 0, "plata": 0, "bronce": 0})
    for track, lista in por_pista.items():
        lista.sort(key=lambda x: x[1])
        rank = 1
        i = 0
        n = len(lista)
        while rank <= 3 and i < n:
            t_ref = lista[i][1]
            j = i
            while j < n and lista[j][1] == t_ref:
                j += 1

            if rank == 1:
                metal = "oro"
            elif rank == 2:
                metal = "plata"
            else:
                metal = "bronce"

            for k in range(i, j):
                uid = lista[k][0]
                medallas[uid][metal] += 1

            i = j
            rank += 1

    if not medallas:
        await ctx.send("❌ No hay tiempos en modo **normal** todavía.")
        return

    # 3) Ordenar: oros desc, platas desc, bronces desc, nombre asc
    def nombre(uid: str) -> str:
        m = ctx.guild.get_member(int(uid)) if ctx.guild else None
        return m.display_name if m else f"Usuario {uid}"

    ranking = []
    for uid, c in medallas.items():
        ranking.append( (uid, c["oro"], c["plata"], c["bronce"], nombre(uid)) )
    ranking.sort(key=lambda x: (-x[1], -x[2], -x[3], x[4].lower()))

    # 4) Podio (top 3) — un embed por puesto con su avatar
    podium_emojis = ["🥇", "🥈", "🥉"]
    colores = [discord.Color.gold(), discord.Color.light_grey(), discord.Color.orange()]
    top3 = ranking[:3]

    for idx, entry in enumerate(top3):
        uid, oro, plata, bronce, nom = entry
        member = ctx.guild.get_member(int(uid)) if ctx.guild else None

        embed = discord.Embed(
            title=f"{podium_emojis[idx]} {nom}",
            description=f"**Medallas** — 🥇 {oro} · 🥈 {plata} · 🥉 {bronce}",
            color=colores[idx]
        )
        if member:
            embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"Podio por medallas · modo normal")
        await ctx.send(embed=embed)

    # 5) Tabla resumida (hasta top 10) en un solo embed, sin paginar
    lineas = []
    for pos, (uid, oro, plata, bronce, nom) in enumerate(ranking[:10], start=1):
        total = oro + plata + bronce
        lineas.append(f"**{pos:>2}. {nom}** — 🥇 {oro} · 🥈 {plata} · 🥉 {bronce} · total {total}")

    resumen = discord.Embed(
        title="🏆 Clasificación por medallas (normal)",
        description="\n".join(lineas),
        color=discord.Color.blurple()
    )
    await ctx.send(embed=resumen)


# Reemplaza TU_TOKEN_AQUI con el token real de tu bot
bot.run(os.getenv("DISCORD_TOKEN"))
