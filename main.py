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
last_battle_date = {}
current_battle = {}  # 現在の課題曲と提出スコアを保持
user_stats = {}      # 勝敗記録 {"wins": int, "losses": int, "draws": int}

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

JST = datetime.timezone(datetime.timedelta(hours=9))
POST_TIME = datetime.time(hour=20, minute=0, tzinfo=JST)
TARGET_CHANNEL_ID = 1584277890437222482

@tasks.loop(time=POST_TIME)
async def daily_song():
    channel = bot.get_channel(TARGET_CHANNEL_ID)
    if channel:
        if user_packs:
            common = set.intersection(*user_packs.values())
            target_packs = common if common else {"Arcaea"}
        else:
            target_packs = {"Arcaea"}

        pool = []
        for p in target_packs:
            pool.extend(SONGS_DATA[p])

        song = random.choice(pool)
        pack_names = ", ".join(target_packs)
        current_battle[channel.id] = {"song": song, "scores": {}}
        await channel.send(f"🕛 **本日の自動課題曲はこちら！**\n対象パック: `{pack_names}`\n🎵 **{song}**\n※プレイ後に `!score 点数` で結果を報告できます！")

@bot.event
async def on_ready():
    print(f"ログイン完了: {bot.user}")
    if not daily_song.is_running():
        daily_song.start()

@bot.command()
async def packs(ctx):
    available = ", ".join(SONGS_DATA.keys())
    await ctx.send(f"📦 **登録可能なパック一覧**\n`{available}`\n例: `!setpack Arcaea, Black Fate`")

@bot.command()
async def setpack(ctx, *, packs_text: str):
    selected = [p.strip() for p in packs_text.split(",") if p.strip() in SONGS_DATA]
    if not selected:
        available = ", ".join(SONGS_DATA.keys())
        await ctx.send(f"有効なパック名を指定してください。\n登録可能: `{available}`")
        return
    user_packs[ctx.author.id] = set(selected)
    await ctx.send(f"{ctx.author.display_name} の所持パックを登録しました: `{', '.join(selected)}`")

@bot.command()
async def battle(ctx, arg1: str = None, *members: discord.Member):
    today_str = datetime.datetime.now(JST).strftime("%Y-%m-%d")
    if last_battle_date.get(ctx.author.id) == today_str:
        await ctx.send(f"⏳ {ctx.author.display_name} は本日の `!battle` をすでに使用済みです！（毎日0時リセット / 緊急リセットは `!resetbattle`）")
        return

    # 第1引数が難易度指定かメンションかを判定
    target_level = None
    extra_members = list(members)

    if arg1:
        if arg1.startswith("<@") and arg1.endswith(">"):
            # メンションだった場合、メンバーリストの先頭に戻す
            uid = int(arg1.replace("<@", "").replace("!", "").replace(">", ""))
            m = ctx.guild.get_member(uid)
            if m:
                extra_members.insert(0, m)
        else:
            target_level = arg1.strip()

    players = [ctx.author] + extra_members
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
        for song in SONGS_DATA[pack]:
            if target_level:
                # "[FTR 10]" や "[ETR 10+]" の末尾レベルと完全一致するか確認
                if song.endswith(f" {target_level}]"):
                    pool.append(song)
            else:
                pool.append(song)

    if not pool:
        await ctx.send(f"共通パック内にレベル `{target_level}` の対象曲が見つかりませんでした。")
        return

    selected = random.choice(pool)
    last_battle_date[ctx.author.id] = today_str
    current_battle[ctx.channel.id] = {"song": selected, "scores": {}}

    pack_names = ", ".join(common_packs)
    level_info = f"（Lv **{target_level}** 限定）" if target_level else ""
    await ctx.send(
        f"⚔️ **本日の対戦課題曲** {level_info}\n"
        f"対象パック: `{pack_names}`\n"
        f"🎵 **{selected}**\n"
        f"※プレイ後に `!score 点数` で勝敗を判定できます！"
    )

@bot.command()
async def score(ctx, pts: int):
    battle_data = current_battle.get(ctx.channel.id)
    if not battle_data:
        await ctx.send("現在進行中の課題曲がありません。先に `!battle` で曲を決めてください。")
        return

    battle_data["scores"][ctx.author.id] = (ctx.author.display_name, pts)
    await ctx.send(f"📝 {ctx.author.display_name} のスコア **{pts:,}** を記録しました！（課題曲: `{battle_data['song']}`）")

    # 2人以上のスコアが揃ったら自動判定
    if len(battle_data["scores"]) >= 2:
        results = sorted(battle_data["scores"].items(), key=lambda x: x[1][1], reverse=True)
        winner_id, (w_name, w_pts) = results[0]
        loser_id, (l_name, l_pts) = results[1]

        for uid, _ in results:
            user_stats.setdefault(uid, {"wins": 0, "losses": 0, "draws": 0})

        if w_pts == l_pts:
            for uid, _ in results:
                user_stats[uid]["draws"] += 1
            await ctx.send(f"🤝 **引き分け！** 両者とも **{w_pts:,}** 点です！")
        else:
        
