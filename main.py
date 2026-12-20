import os, json, random, datetime, asyncio, discord
from discord.ext import commands, tasks
from aiohttp import web

with open("songs.json", "r", encoding="utf-8") as f:
    SONGS_DATA = json.load(f)

user_packs = {}
last_battle_date = {}
current_battle = {}
user_stats = {}

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

JST = datetime.timezone(datetime.timedelta(hours=9))
POST_TIME = datetime.time(hour=20, minute=0, tzinfo=JST)
TARGET_CHANNEL_ID = 1584277890437222482

@tasks.loop(time=POST_TIME)
async def daily_song():
    ch = bot.get_channel(TARGET_CHANNEL_ID)
    if not ch: return
    target = set.intersection(*user_packs.values()) if user_packs else {"Arcaea"}
    if not target: target = {"Arcaea"}
    pool = [s for p in target for s in SONGS_DATA[p]]
    song = random.choice(pool)
    current_battle[ch.id] = {"song": song, "scores": {}}
    await ch.send(f"🕛 **本日の自動課題曲**\n対象: `{', '.join(target)}`\n🎵 **{song}**\n※プレイ後に `!score 点数` で勝敗判定！")

@bot.event
async def on_ready():
    print(f"ログイン完了: {bot.user}")
    if not daily_song.is_running(): daily_song.start()

@bot.command()
async def packs(ctx):
    await ctx.send(f"📦 **登録可能パック**\n`{', '.join(SONGS_DATA.keys())}`")

@bot.command()
async def setpack(ctx, *, text: str):
    sel = [p.strip() for p in text.split(",") if p.strip() in SONGS_DATA]
    if not sel:
        await ctx.send(f"有効なパック名を指定してください:\n`{', '.join(SONGS_DATA.keys())}`")
        return
    user_packs[ctx.author.id] = set(sel)
    await ctx.send(f"{ctx.author.display_name} の所持パックを登録: `{', '.join(sel)}`")

@bot.command()
async def battle(ctx, arg1: str = None, *members: discord.Member):
    today = datetime.datetime.now(JST).strftime("%Y-%m-%d")
    if last_battle_date.get(ctx.author.id) == today:
        await ctx.send(f"⏳ 本日の `!battle` は使用済みです（`!resetbattle` でリセット可）")
        return
    lv = None
    extra = list(members)
    if arg1:
        if arg1.startswith("<@") and arg1.endswith(">"):
            m = ctx.guild.get_member(int(arg1.strip("<@!>")))
            if m: extra.insert(0, m)
        else:
            lv = arg1.strip()
    common = set.intersection(*[user_packs.get(p.id, {"Arcaea"}) for p in [ctx.author] + extra])
    if not common:
        await ctx.send("共通する所持パックがありません。")
        return
    pool = [s for p in common for s in SONGS_DATA[p] if not lv or s.endswith(f" {lv}]")]
    if not pool:
        await ctx.send(f"Lv `{lv}` の対象曲がありません。")
        return
    sel = random.choice(pool)
    last_battle_date[ctx.author.id] = today
    current_battle[ctx.channel.id] = {"song": sel, "scores": {}}
    info = f"（Lv **{lv}** 限定）" if lv else ""
    await ctx.send(f"⚔️ **対戦課題曲** {info}\n対象: `{', '.join(common)}`\n🎵 **{sel}**\n※プレイ後に `!score 点数` で勝敗判定！")

@bot.command()
async def score(ctx, pts: int):
    bd = current_battle.get(ctx.channel.id)
    if not bd:
        await ctx.send("進行中の課題曲がありません。先に `!battle` を打ってください。")
        return
    bd["scores"][ctx.author.id] = (ctx.author.display_name, pts)
    await ctx.send(f"📝 {ctx.author.display_name} のスコア **{pts:,}** を記録しました！")
    if len(bd["scores"]) >= 2:
        res = sorted(bd["scores"].items(), key=lambda x: x[1][1], reverse=True)
        w_id, (w_name, w_pts) = res[0]
        l_id, (l_name, l_pts) = res[1]
        for uid, _ in res: user_stats.setdefault(uid, {"w": 0, "l": 0, "d": 0})
        if w_pts == l_pts:
            for uid, _ in res: user_stats[uid]["d"] += 1
            await ctx.send(f"🤝 **引き分け！** 両者 **{w_pts:,}** 点！")
        else:
            user_stats[w_id]["w"] += 1
            user_stats[l_id]["l"] += 1
            await ctx.send(f"🏆 **勝者: {w_name}**（**{w_pts:,}** 点）\n🥈 2位: {l_name}（{l_pts:,} 点 / 差: **+{w_pts - l_pts:,}**）")
        current_battle.pop(ctx.channel.id, None)

@bot.command()
async def record(ctx, member: discord.Member = None):
    t = member or ctx.author
    st = user_stats.get(t.id)
    if not st:
        await ctx.send(f"📊 {t.display_name} の戦績はまだありません。")
        return
    tot = st["w"] + st["l"] + st["d"]
    rate = (st["w"] / tot * 100) if tot > 0 else 0
    await ctx.send(f"📊 **{t.display_name} の戦績**: **{st['w']}勝 {st['l']}敗 {st['d']}分**（勝率 {rate:.1f}%）")

@bot.command()
async def resetbattle(ctx):
    last_battle_date.pop(ctx.author.id, None)
    await ctx.send(f"🔄 {ctx.author.display_name} の本日の選曲制限をリセットしました。")

async def handle(req): return web.Response(text="Bot is running!")

async def main():
    app = web.Application()
    app.router.add_get("/", handle)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.environ.get("PORT", 8080))).start()
    await bot.start(os.environ["DISCORD_TOKEN"])

asyncio.run(main())

