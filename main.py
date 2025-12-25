import discord
from discord.ext import commands
import yt_dlp
import asyncio
import re
from dotenv import load_dotenv
load_dotenv()
import os

# ----------------------
# Bot token
# ----------------------
BOT_TOKEN = os.getenv("BOT_TOKEN")

# ----------------------
# Bot Setup
# ----------------------
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

# ----------------------
# Music Queue & State
# ----------------------
queues = {}
currently_playing = {}
disconnect_tasks = {}

# ----------------------
# YouTube / FFmpeg Options
# ----------------------
ytdlp_opts = {
    'format': 'bestaudio/best',
    'quiet': True,
    'geo_bypass': True,
    'nocheckcertificate': True,
    'ignoreerrors': True,
}

ffmpeg_opts = {
    'before_options': '-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5',
    'options': '-vn'
}

# ----------------------
# Inactivity Disconnect
# ----------------------
async def inactivity_disconnect(ctx, guild_id):
    await asyncio.sleep(180)  # 3 minutes

    vc = ctx.guild.voice_client
    if vc and vc.is_connected():
        if not vc.is_playing() and not queues.get(guild_id):
            await vc.disconnect()
            await ctx.send("👋 NanMusic left the voice channel due to inactivity.")

# ----------------------
# Play Next
# ----------------------
async def play_next(ctx, guild_id):
    if queues.get(guild_id):
        query = queues[guild_id].pop(0)

        # URL or search
        if re.match(r'https?://', query):
            url = query
        else:
            with yt_dlp.YoutubeDL({'quiet': True}) as ydl:
                info = ydl.extract_info(f"ytsearch:{query}", download=False)['entries'][0]
                url = info['webpage_url']

        with yt_dlp.YoutubeDL(ytdlp_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            audio_url = info['url']

        source = discord.FFmpegPCMAudio(audio_url, **ffmpeg_opts)
        currently_playing[guild_id] = info.get('title')

        ctx.voice_client.play(
            source,
            after=lambda e: asyncio.run_coroutine_threadsafe(
                play_next(ctx, guild_id), bot.loop
            )
        )

        await ctx.send(f"🎵 Now playing: **{info.get('title')}**")

    else:
        currently_playing[guild_id] = None
        await ctx.send("⏳ Queue ended. I will leave in **3 minutes** if no new songs are added.")

        # Cancel existing timer
        if guild_id in disconnect_tasks:
            disconnect_tasks[guild_id].cancel()

        # Start inactivity timer
        disconnect_tasks[guild_id] = asyncio.create_task(
            inactivity_disconnect(ctx, guild_id)
        )

# ----------------------
# Events
# ----------------------
@bot.event
async def on_ready():
    print(f"✅ Bot logged in as {bot.user}")

# ----------------------
# Commands
# ----------------------
@bot.command()
async def join(ctx):
    if ctx.author.voice:
        await ctx.author.voice.channel.connect()
    else:
        await ctx.send("Join a voice channel first.")

@bot.command()
async def leave(ctx):
    guild_id = ctx.guild.id

    if guild_id in disconnect_tasks:
        disconnect_tasks[guild_id].cancel()
        disconnect_tasks.pop(guild_id, None)

    queues.pop(guild_id, None)
    currently_playing.pop(guild_id, None)

    if ctx.voice_client:
        await ctx.voice_client.disconnect()

@bot.command()
async def play(ctx, *, query):
    guild_id = ctx.guild.id
    queues.setdefault(guild_id, [])

    # Cancel inactivity disconnect if running
    if guild_id in disconnect_tasks:
        disconnect_tasks[guild_id].cancel()
        disconnect_tasks.pop(guild_id, None)

    if not ctx.voice_client:
        if ctx.author.voice:
            await ctx.author.voice.channel.connect()
        else:
            await ctx.send("Join a voice channel first.")
            return

    queues[guild_id].append(query)

    if not ctx.voice_client.is_playing():
        await play_next(ctx, guild_id)
    else:
        await ctx.send(f"➕ Added to queue. Position: {len(queues[guild_id])}")

@bot.command()
async def skip(ctx):
    if ctx.voice_client and ctx.voice_client.is_playing():
        ctx.voice_client.stop()
        await ctx.send("⏭️ Skipped.")

@bot.command()
async def pause(ctx):
    if ctx.voice_client and ctx.voice_client.is_playing():
        ctx.voice_client.pause()
        await ctx.send("⏸️ Paused.")

@bot.command()
async def resume(ctx):
    if ctx.voice_client and ctx.voice_client.is_paused():
        ctx.voice_client.resume()
        await ctx.send("▶️ Resumed.")

@bot.command()
async def queue(ctx):
    guild_id = ctx.guild.id
    if queues.get(guild_id):
        msg = "\n".join(f"{i+1}. {s}" for i, s in enumerate(queues[guild_id]))
        await ctx.send(f"🎵 **Queue:**\n{msg}")
    else:
        await ctx.send("Queue is empty.")

@bot.command()
async def now(ctx):
    song = currently_playing.get(ctx.guild.id)
    await ctx.send(f"🎶 Now playing: {song}" if song else "No song playing.")

@bot.command()
async def remove(ctx, position: int):
    guild_id = ctx.guild.id
    if queues.get(guild_id) and 0 < position <= len(queues[guild_id]):
        removed = queues[guild_id].pop(position - 1)
        await ctx.send(f"❌ Removed: {removed}")
    else:
        await ctx.send("Invalid position.")

@bot.command()
async def clear(ctx):
    queues[ctx.guild.id] = []
    await ctx.send("✅ Queue cleared.")

bot.run(BOT_TOKEN)
