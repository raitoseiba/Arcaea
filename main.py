import os, json, random, datetime, asyncio, discord
from discord.ext import commands, tasks
from aiohttp import web

with open("songs.json", "r", encoding="utf-8") as f: SONGS_DATA = json.load(f)
user_packs, user_names, last_battle_date, current_battle, user_stats = {}, {}, {}, {}, {}

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

JST = datetime.timezone(datetime.timedelta(hours=9))
@tasks.loop(time=datetime.time(hour=20, minute=0, tzinfo=JST))
async def daily_song():
    ch = bot.get_channel(1584277890437222482)
    if not ch: return
    t = (set.intersection(*user_packs.values()) if user_packs else {"Arcaea"}) or {"Arcaea"}
    song = random.choice([s for p in t for s in SONGS_DATA[p]])
    current_battle[ch.id] = {"song": song, "scores": {}}
    await ch.send(f"🕛 **本日の自動課題曲**\n対象: `{', '.join(t)}`\n🎵 **{song}**\n※プレイ後 `!score 点数` → 全員揃ったら `!result`")

@bot.event
async def on_ready():
    print(f"ログイン完了: {bot.user}")
    if not daily_song.is_running(): daily_song.start()

@bot.command()
async def packs(ctx): await ctx.send(f"📦 **登録可能パック**\n`{', '.join(SONGS_DATA.keys())}`")

@bot.command()
async def setpack(ctx, *, text: str):
    sel = [p.strip() for p in text.split(",") if p.strip() in SONGS_DATA]
    if not sel: return await ctx.send(f"有効なパック名を指定:\n`{', '.join(SONGS_DATA.keys())}`")
    user_packs[ctx.author.id], user_names[ctx.author.id] = set(sel), ctx.author.display_name
    await ctx.send(f"{ctx.author.display_name} の所持パックを登録: `{', '.join(sel)}`")

@bot.command()
async def battle(ctx, lv: str = None):
    today = datetime.datetime.now(JST).strftime("%Y-%m-%d")
    if last_battle_date.get(ctx.author.id) == today: return await ctx.send("⏳ 本日の `!battle` は使用済み（`!resetbattle` でリセット）")
    ap = list(user_packs.values()) if user_packs else []
    nl = list(user_names.values()) if user_names else []
    if ctx.author.id not in user_packs: ap.append({"Arcaea"}); nl.append(ctx.author.display_name)
    cm = set.intersection(*ap)
    if not cm: return await ctx.send("共通する所持パックがありません。")
    pool = [s for p in cm for s in SONGS_DATA[p] if not lv or s.endswith(f" {lv.strip()}]")]
    if not pool: return await ctx.send(f"Lv `{lv}` の対象曲がありません。")
    sel = random.choice(pool)
    last_battle_date[ctx.author.id], current_battle[ctx.channel.id] = today, {"song": sel, "scores": {}}
    await ctx.send(f"⚔️ **同時対戦課題曲** {f'（Lv **{lv.strip()}** 限定）' if lv else ''}\n参加: {', '.join(nl)}\n対象: `{', '.join(cm)}`\n🎵 **{sel}**\n※プレイ後 `!score 点数` → 全員揃ったら `!result`")

@bot.command()
async def score(ctx, pts: int):
    bd = current_battle.get(ctx.channel.id)
    if not bd: return await ctx.send("進行中の課題曲がありません。")
    bd["scores"][ctx.author.id] = (ctx.author.display_name, pts)
    await ctx.send(f"📝 {ctx.author.display_name}: **{pts:,}** 点記録（現在 **{len(bd['scores'])}人** / 揃ったら `!result`）")

@bot.command()
async def result(ctx):
    bd = current_battle.get(ctx.channel.id)
    if not bd or len(bd["scores"]) < 2: return await ctx.send("2人以上の `!score` 提出が必要です。")
    res = sorted(bd["scores"].items(), key=lambda x: x[1][1], reverse=True)
    top = res[0][1][1]
    lines, medals = [f"🏆 **対戦結果**（`{bd['song']}`）"], ["🥇 1位", "🥈 2位", "🥉 3位"]
    for i, (uid, (name, pts)) in enumerate(res):
        user_stats.setdefault(uid, {"w": 0, "l": 0, "d": 0})
        lines.append(f"{medals[i] if i < 3 else f'🏅 {i+1}位'}: **{name}** — **{pts:,}** 点 {'（TOP）' if i==0 else f'（-{top-pts:,}）'}")
        user_stats[uid]["d" if pts==top and res[1][1][1]==top else ("w" if pts==top else "l")] += 1
    await ctx.send("\n".join(lines))
    current_battle.pop(ctx.channel.id, None)

@bot.command()
async def record(ctx, m: discord.Member = None):
    t = m or ctx.author
    st = user_stats.get(t.id)
    if not st: return await ctx.send(f"📊 {t.display_name} の戦績はまだありません。")
    tot = st["w"] + st["l"] + st["d"]
    await ctx.send(f"📊 **{t.display_name}**: **{st['w']}勝 {st['l']}敗 {st['d']}分**（勝率 {st['w']/tot*100 if tot else 0:.1f}%）")

@bot.command()
async def resetbattle(ctx):
    last_battle_date.pop(ctx.author.id, None)
    await ctx.send(f"🔄 {ctx.author.display_name} の制限をリセットしました。")

async def main():
    app = web.Application()
    app.router.add_get("/", lambda r: web.Response(text="Bot is running!"))
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.environ.get("PORT", 8080))).start()
    await bot.start(os.environ["DISCORD_TOKEN"])

asyncio.run(main())
