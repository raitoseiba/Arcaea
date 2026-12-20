import os, json, random, datetime, asyncio, discord
from discord.ext import commands, tasks
from aiohttp import web

with open("songs.json", "r", encoding="utf-8") as f:
    SONGS_DATA = json.load(f)

user_packs = {}
user_names = {}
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
    p_names = ", ".join(user_names.values()) if user_names else "未登録（Arcaeaのみ）"
    await ch.send(f"🕛 **本日の自動課題曲**\n対象メンバー: {p_names}\n対象パック: `{', '.join(target)}`\n🎵 **{song}**\n※プレイ後に各自 `!score 点数` → 全員揃ったら `!result` で順位発表！")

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
    user_names[ctx.author.id] = ctx.author.display_name
    await ctx.send(f"{ctx.author.display_name} の所持パックを登録: `{', '.join(sel)}`")

@bot.command()
async def battle(ctx, lv: str = None):
    today = datetime.datetime.now(JST).strftime("%Y-%m-%d")
    if last_battle_date.get(ctx.author.id) == today:
        await ctx.send(f"⏳ 本日の `!battle` は使用済みです（`!resetbattle` でリセット可）")
        return

    # 登録済みメンバー全員を対象にする（未登録なら実行者のみArcaea）
    if user_packs:
        all_packs = list(user_packs.values())
        if ctx.author.id not in user_packs:
            all_packs.append({"Arcaea"})
            names_list = list(user_names.values()) + [ctx.author.display_name]
        else:
            names_list = list(user_names.values())
        common = set.intersection(*all_packs)
    else:
        common = {"Arcaea"}
        names_list = [ctx.author.display_name]

    if not common:
        await ctx.send("登録済みメンバー全員に共通する所持パックがありません。")
        return

    pool = [s for p in common for s in SONGS_DATA[p] if not lv or s.endswith(f" {lv.strip()}]")]
    if not pool:
        await ctx.send(f"共通パック内に Lv `{lv}` の対象曲がありません。")
        return

    sel = random.choice(pool)
    last_battle_date[ctx.author.id] = today
    current_battle[ctx.channel.id] = {"song": sel, "scores": {}}
    info = f"（Lv **{lv.strip()}** 限定）" if lv else ""
    await ctx.send(
        f"⚔️ **同時対戦課題曲** {info}\n"
        f"参加メンバー: {', '.join(names_list)}\n"
        f"対象パック: `{', '.join(common)}`\n"
        f"🎵 **{sel}**\n"
        f"※プレイ後に各自 `!score 点数` → 全員揃ったら `!result` で結果発表！"
    )

@bot.command()
async def score(ctx, pts: int):
    bd = current_battle.get(ctx.channel.id)
    if not bd:
        await ctx.send("進行中の課題曲がありません。先に `!battle` を打ってください。")
        return
    bd["scores"][ctx.author.id] = (ctx.author.display_name, pts)
    cnt = len(bd["scores"])
    await ctx.send(f"📝 {ctx.author.display_name} のスコア **{pts:,}** を記録しました！（現在 **{cnt}人** 提出済み / 全員揃ったら `!result`）")

@bot.command()
async def result(ctx):
    bd = current_battle.get(ctx.channel.id)
    if not bd or len(bd["scores"]) < 2:
        await ctx.send("結果発表には2人以上の `!score` 提出が必要です。")
        return
    res = sorted(bd["scores"].items(), key=lambda x: x[1][1], reverse=True)
    top_pts = res[0][1][1]
    lines = [f"🏆 **対戦結果発表**（課題曲: `{bd['song']}`）"]
    medals = ["🥇 1位", "🥈 2位", "🥉 3位"]
    for idx, (uid, (name, pts)) in enumerate(res):
        user_stats.setdefault(uid, {"w": 0, "l": 0, "d": 0})
        rank_label = medals[idx] if idx < 3 else f"🏅 {idx + 1}位"
        diff_str = "（TOP）" if idx == 0 else f"（1位との差: -{top_pts - pts:,}）"
        lines.append(f"{rank_label}: **{name}** — **{pts:,}** 点 {diff_str}")
        if pts == top_pts:
            if len(res) > 1 and res[1][1][1] == top_pts:
                user_stats[uid]["d"] += 1
            else:
                user_stats[uid]["w"] += 1
        else:
            user_stats[uid]["l"] += 1
    await ctx.send("\n".join(lines))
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
    awai
