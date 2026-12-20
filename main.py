import os
import json
import random
import datetime
import asyncio
import discord
from discord.ext import commands, tasks
from aiohttp import web

with open("songs.json", "r", encoding="utf-8") as f:
    SONGS_DATA = json.load(f)

user_packs = {}

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

JST = datetime.timezone(datetime.timedelta(hours=9))
POST_TIME = datetime.time(hour=20, minute=0, tzinfo=JST)
TARGET_CHANNEL_ID = 1584275919676121289

@tasks.loop(time=POST_TIME)
async def daily_song():
    channel = bot.get_channel(TARGET_CHANNEL_ID)
    if channel:
        song = random.choice(SONGS_DATA["Arcaea"])
        await channel.send(f"🕛 **本日の課題曲はこちら！**\n🎵 `{song}`")

@bot.event
async def on_ready():
    print(f"ログイン完了: {bot.user}")
    if not daily_song.is_running():
        daily_song.start()

@bot.command()
async def setpack(ctx, *, packs_text: str):
    packs = [p.strip() for p in packs_text.split(",") if p.strip() in SONGS_DATA]
    if not packs:
        available = ", ".join(SONGS_DATA.keys())
        await ctx.send(f"有効なパック名を指定してください。\n登録可能: `{available}`")
        return
    user_packs[ctx.author.id] = set(packs)
    await ctx.send(f"{ctx.author.display_name} の所持パックを登録しました: `{', '.join(packs)}`")

@bot.command()
async def battle(ctx, *members: discord.Member):
    players = [ctx.author] + list(members)
    common_packs = None

    for p in players:
        p_packs = user_packs.get(p.id, {"Arcaea"})
        if common_packs is None:
            common_packs = p_packs.copy()
        else:
            common_packs &= p_packs

    if not common_packs:
        await ctx.send("全員に共通する所持パックがありませんでした。")
        return

    pool = []
    for pack in common_packs:
        pool.extend(SONGS_DATA[pack])

    selected = random.choice(pool)
    pack_names = ", ".join(common_packs)
    await ctx.send(f"⚔️ **対戦課題曲**\n対象パック: `{pack_names}`\n🎵 **{selected}**")

async def handle(request):
    return web.Response(text="Bot is running!")

async def start_web():
    app = web.Application()
    app.router.add_get("/", handle)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

async def main():
    await start_web()
    await bot.start(os.environ["DISCORD_TOKEN"])

asyncio.run(main())
