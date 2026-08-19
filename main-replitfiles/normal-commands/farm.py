import asyncio
import json
import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOOP_DIR = os.path.join(ROOT, "loop-commands")

sys.path.insert(0, ROOT)
sys.path.insert(0, LOOP_DIR)

import state
import daily as _daily_mod
import huntbot as _huntbot_mod


STATS_FILE = os.path.join(ROOT, "stats.json")


def load_stats():
    with open(STATS_FILE, "r") as f:
        return json.load(f)


def save_stats(cfg):
    with open(STATS_FILE, "w") as f:
        json.dump(cfg, f, indent=2)


async def handle_battle(message):
    cfg = load_stats()

    current = cfg["commands"].get("battle", True)
    new_val = not current

    cfg["commands"]["battle"] = new_val

    save_stats(cfg)

    print(f"[OwO] Battle toggled → {new_val}")

    try:
        await message.delete()
    except Exception:
        pass

    notif = await message.channel.send(
        f"Battle: **{new_val}**"
    )

    await asyncio.sleep(2)

    try:
        await notif.delete()
    except Exception:
        pass


async def handle_daily(message):
    cfg = load_stats()

    current = cfg["commands"].get("daily", False)
    new_val = not current

    cfg["commands"]["daily"] = new_val

    if new_val:
        cfg["nextDailyAt"] = ""

        save_stats(cfg)

        state.daily_channel = message.channel
        state.daily_running = True

        state.daily_task = asyncio.create_task(
            _daily_mod.daily_loop()
        )

        print(
            f"[Daily] Daily toggled ON → "
            f"#{message.channel.name}"
        )

    else:
        await _daily_mod.stop_daily()

        cfg["nextDailyAt"] = ""

        save_stats(cfg)

        print(
            "[Daily] Daily toggled OFF "
            "(nextDailyAt cleared)"
        )

    try:
        await message.delete()
    except Exception:
        pass

    notif = await message.channel.send(
        f"Daily: **{new_val}**"
    )

    await asyncio.sleep(2)

    try:
        await notif.delete()
    except Exception:
        pass


async def handle_huntbot(message):
    cfg = load_stats()

    current = cfg["commands"].get("huntbot", False)
    new_val = not current

    cfg["commands"]["huntbot"] = new_val

    if new_val:
        cfg["nextHuntbotAt"] = ""

        save_stats(cfg)

        state.huntbot_channel = message.channel
        state.huntbot_running = True

        state.huntbot_task = asyncio.create_task(
            _huntbot_mod.huntbot_loop()
        )

        print(
            f"[Huntbot] Huntbot toggled ON → "
            f"#{message.channel.name}"
        )

    else:
        await _huntbot_mod.stop_huntbot()

        cfg["nextHuntbotAt"] = ""

        save_stats(cfg)

        print(
            "[Huntbot] Huntbot toggled OFF "
            "(nextHuntbotAt cleared)"
        )

    try:
        await message.delete()
    except Exception:
        pass

    notif = await message.channel.send(
        f"Huntbot: **{new_val}**"
    )

    await asyncio.sleep(2)

    try:
        await notif.delete()
    except Exception:
        pass