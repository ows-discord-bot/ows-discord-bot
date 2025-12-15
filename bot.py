import discord, re, aiosqlite, pytz
from datetime import datetime, timedelta, timezone
from discord.ext import commands, tasks
import sqlite3
from datetime import datetime, timedelta, timezone
from apscheduler.schedulers.asyncio import AsyncIOScheduler
import pytz
import os


TOKEN = os.environ["DISCORD_TOKEN"]

DAILY_SALES_CHANNEL = 1440222996265439292
DAILY_LEADERBOARD = 1440899119043313777
WEEKLY_LEADERBOARD = 1440223057762451506
MONTHLY_LEADERBOARD = 1440223104025759785

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)
conn = sqlite3.connect("sales.db")
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rep_name TEXT,
    commission REAL,
    ap REAL,
    placement TEXT,
    created_at TIMESTAMP
)
""")

conn.commit()

@bot.event
async def on_ready():
    await init_db()
    daily_report.start()
    print("OWS Sales Bot Online")
    daily_leaderboard.start()
    weekly_leaderboard.start()
    monthly_leaderboard.start()

    scheduler = AsyncIOScheduler(timezone=pytz.timezone("US/Eastern"))

    scheduler.add_job(
        lambda: bot.loop.create_task(post_weekly_leaderboard()),
        trigger="cron",
        day_of_week="sun",
        hour=22,
        minute=0
    )

    scheduler.start()


async def init_db():
    async with aiosqlite.connect("sales.db") as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS sales (
            placement TEXT,
            rep TEXT,
            commission REAL,
            ap REAL,
            timestamp TEXT
        )
        """)
        await db.commit()

@bot.event
async def on_message(message):
    if message.author.bot:
        return
    if message.channel.id != DAILY_SALES_CHANNEL:
        return

    pattern = (
        r"Placement:\s*(\w+)\s*\|\s*"
        r"Rep:\s*(\w+)\s*\|\s*"
        r"Comm:\s*\$(\d+(\.\d+)?)\s*\|\s*"
        r"AP:\s*\$(\d+(\.\d+)?)"
    )

    match = re.search(pattern, message.content)
    if not match:
        return

    placement, rep, comm, _, ap, _ = match.groups()

    async with aiosqlite.connect("sales.db") as db:
        await db.execute("""
        INSERT INTO sales VALUES (?, ?, ?, ?, ?)
        """, (
            placement,
            rep,
            float(comm),
            float(ap),
            datetime.utcnow().isoformat()
        ))
        await db.commit()

    await message.add_reaction("✅")

@tasks.loop(minutes=1)
async def daily_report():
    now = datetime.now(pytz.timezone("US/Eastern"))
    if now.hour != 22 or now.minute != 0:
        return

    async with aiosqlite.connect("sales.db") as db:
        cursor = await db.execute("""
        SELECT rep, SUM(commission), SUM(ap)
        FROM sales
        WHERE date(timestamp) = date('now')
        GROUP BY rep
        ORDER BY SUM(commission) DESC
        """)
        rows = await cursor.fetchall()

    if not rows:
        return

    msg = "📊 **DAILY LEADERBOARD**\n"
    for i, (rep, comm, ap) in enumerate(rows, start=1):
        msg += f"{i}️⃣ {rep} — 💰 ${comm:,.2f} | 📈 ${ap:,.2f}\n"

    channel = bot.get_channel(DAILY_LEADERBOARD)
    await channel.send(msg)
@bot.event
@bot.event
async def on_message(message):
    if message.author.bot:
        return

    # ALWAYS allow commands to work
    await bot.process_commands(message)

    # Only log sales from the daily sales channel
    if message.channel.name != "ows-daily-sales":
        return

    data = {}
    for line in message.content.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            data[key.strip()] = value.strip()

    required_fields = ["Placement", "Rep Name", "Rep AP"]
    if not all(field in data for field in required_fields):
        return

    try:
        rep_name = data["Rep Name"]
        placement = data["Placement"]
        ap = float(data["Rep AP"].replace("$", "").replace(",", ""))
    except ValueError:
        return

    cursor.execute("""
        INSERT INTO sales (rep_name, ap, placement, created_at)
        VALUES (?, ?, ?, ?)
    """, (rep_name, ap, placement, datetime.now(timezone.utc)))

    conn.commit()

    for line in message.content.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            data[key.strip()] = value.strip()

    required_fields = ["Placement", "Rep Name", "Rep AP"]
    if not all(field in data for field in required_fields):
        return

    try:
        rep_name = data["Rep Name"]
        placement = data["Placement"]
        ap = float(data["Rep AP"].replace("$", "").replace(",", ""))
    except ValueError:
        return

    cursor.execute("""
        INSERT INTO sales (rep_name, ap, placement, created_at)
        VALUES (?, ?, ?, ?)
    """, (rep_name, ap, placement, datetime.now(timezone.utc)))

    conn.commit()

    await bot.process_commands(message)
@bot.command()
async def weekly(ctx):
    if ctx.channel.name != "ows-weekly-leaderboard":
        return

    one_week_ago = datetime.now(timezone.utc) - timedelta(days=7)

    cursor.execute("""
        SELECT rep_name, SUM(ap) as total_ap
        FROM sales
        WHERE created_at >= ?
        GROUP BY rep_name
        ORDER BY total_ap DESC
    """, (one_week_ago,))

    results = cursor.fetchall()

    if not results:
        await ctx.send("No sales recorded for this week.")
        return

    message = "🏆 **OWS Weekly Leaderboard (Top AP)** 🏆\n\n"

    for idx, (rep_name, total_ap) in enumerate(results, start=1):
        message += f"**{idx}. {rep_name}** — 📈 AP: ${int(total_ap):,}\n"

    await ctx.send(message)
async def post_weekly_leaderboard():
    channel = discord.utils.get(
        bot.get_all_channels(),
        name="ows-weekly-leaderboard"
    )

    if channel is None:
        return

    one_week_ago = datetime.now(timezone.utc) - timedelta(days=7)

    cursor.execute("""
        SELECT rep_name, SUM(ap) as total_ap
        FROM sales
        WHERE created_at >= ?
        GROUP BY rep_name
        ORDER BY total_ap DESC
    """, (one_week_ago,))

    results = cursor.fetchall()

    if not results:
        await channel.send("No sales recorded for this week.")
        return

    message = "🏆 **OWS Weekly Leaderboard (Top AP)** 🏆\n\n"

    for idx, (rep_name, total_ap) in enumerate(results, start=1):
        message += f"**{idx}. {rep_name}** — 📈 AP: ${int(total_ap):,}\n"

    await channel.send(message)
@bot.command()
async def monthly(ctx):
    if ctx.channel.name != "ows-monthly-leaderboard":
        return

    now = datetime.now(timezone.utc)
    start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    cursor.execute("""
        SELECT rep_name, SUM(ap) as total_ap
        FROM sales
        WHERE created_at >= ?
        GROUP BY rep_name
        ORDER BY total_ap DESC
    """, (start_of_month,))

    results = cursor.fetchall()

    if not results:
        await ctx.send("No sales recorded for this month.")
        return

    message = "🏆 **OWS Monthly Leaderboard (Top AP)** 🏆\n\n"

    for idx, (rep_name, total_ap) in enumerate(results, start=1):
        message += f"**{idx}. {rep_name}** — 📈 AP: ${int(total_ap):,}\n"

    await ctx.send(message)
@tasks.loop(minutes=1)
async def daily_leaderboard():
    est = pytz.timezone("US/Eastern")
    now = datetime.now(est)

    if now.hour != 22 or now.minute != 0:
        return

    channel = discord.utils.get(
        bot.get_all_channels(),
        name="ows-daily-leaderboard"
    )

    if not channel:
        return

    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)

    cursor.execute("""
        SELECT rep_name, SUM(ap)
        FROM sales
        WHERE created_at >= ?
        GROUP BY rep_name
        ORDER BY SUM(ap) DESC
    """, (start_of_day.astimezone(timezone.utc),))

    results = cursor.fetchall()

    if not results:
        await channel.send("No sales recorded today.")
        return

    message = "🏆 **OWS Daily Leaderboard (Top AP)** 🏆\n\n"

    for idx, (rep, total_ap) in enumerate(results, start=1):
        message += f"**{idx}. {rep}** — 📈 AP: ${int(total_ap):,}\n"

    await channel.send(message)
@tasks.loop(minutes=1)
async def weekly_leaderboard():
    est = pytz.timezone("US/Eastern")
    now = datetime.now(est)

    # Sunday = 6
    if now.weekday() != 6 or now.hour != 22 or now.minute != 0:
        return

    channel = discord.utils.get(
        bot.get_all_channels(),
        name="ows-weekly-leaderboard"
    )

    if not channel:
        return

    start_of_week = now - timedelta(days=now.weekday())
    start_of_week = start_of_week.replace(hour=0, minute=0, second=0, microsecond=0)

    cursor.execute("""
        SELECT rep_name, SUM(ap)
        FROM sales
        WHERE created_at >= ?
        GROUP BY rep_name
        ORDER BY SUM(ap) DESC
    """, (start_of_week.astimezone(timezone.utc),))

    results = cursor.fetchall()

    if not results:
        await channel.send("No sales recorded this week.")
        return

    message = "🏆 **OWS Weekly Leaderboard (Top AP)** 🏆\n\n"

    for idx, (rep, total_ap) in enumerate(results, start=1):
        message += f"**{idx}. {rep}** — 📈 AP: ${int(total_ap):,}\n"

    await channel.send(message)
@tasks.loop(minutes=1)
async def monthly_leaderboard():
    est = pytz.timezone("US/Eastern")
    now = datetime.now(est)

    tomorrow = now + timedelta(days=1)

    if tomorrow.month == now.month or now.hour != 22 or now.minute != 0:
        return

    channel = discord.utils.get(
        bot.get_all_channels(),
        name="ows-monthly-leaderboard"
    )

    if not channel:
        return

    start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    cursor.execute("""
        SELECT rep_name, SUM(ap)
        FROM sales
        WHERE created_at >= ?
        GROUP BY rep_name
        ORDER BY SUM(ap) DESC
    """, (start_of_month.astimezone(timezone.utc),))

    results = cursor.fetchall()

    if not results:
        await channel.send("No sales recorded this month.")
        return

    message = "🏆 **OWS Monthly Leaderboard (Top AP)** 🏆\n\n"

    for idx, (rep, total_ap) in enumerate(results, start=1):
        message += f"**{idx}. {rep}** — 📈 AP: ${int(total_ap):,}\n"

    await channel.send(message)

bot.run(TOKEN)
