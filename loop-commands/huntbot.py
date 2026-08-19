import asyncio
import json
import os
import random
import re
import sys
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import state

STATS_FILE = os.path.join(ROOT, "stats.json")
TIME_REGEX = re.compile(r'(\d+)\s*([HMDS])', re.IGNORECASE)


def load_stats():
    try:
        with open(STATS_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return {}


def save_stats(cfg):
    try:
        with open(STATS_FILE, "w") as f:
            json.dump(cfg, f, indent=2)
    except Exception:
        pass


def get_next_huntbot():
    cfg = load_stats()
    return str(cfg.get("nextHuntbotAt", "")).strip()


def set_next_huntbot(next_dt):
    cfg = load_stats()
    cfg["nextHuntbotAt"] = next_dt.strftime("%Y-%m-%d %H:%M:%S")
    save_stats(cfg)


def clear_next_huntbot():
    cfg = load_stats()
    cfg["nextHuntbotAt"] = ""
    save_stats(cfg)


def get_ping_id():
    cfg = load_stats()
    ping_id = cfg.get("pingID")
    if ping_id is None:
        return None
    ping_id = str(ping_id).strip()
    return ping_id if ping_id else None


def get_self_display_name():
    try:
        client = getattr(state, 'client', None)
        if client and client.user:
            return getattr(client.user, 'display_name', None) or getattr(client.user, 'name', None) or ""
    except Exception:
        pass
    return ""


async def ping_user():
    if not state.huntbot_channel:
        return
    ping_id = get_ping_id()
    if not ping_id:
        return
    try:
        await state.huntbot_channel.send(f"<@{ping_id}>")
    except Exception:
        pass


def parse_time_from_text(text):
    if not text:
        return None
    total = 0
    found = False
    for amount, unit in TIME_REGEX.findall(text):
        found = True
        amount = int(amount)
        unit = unit.upper()
        if unit == "H":
            total += amount * 3600
        elif unit == "M":
            total += amount * 60
        elif unit == "S":
            total += amount
        elif unit == "D":
            total += amount * 86400
    return total if found else None


async def wait_until_destination():
    while state.huntbot_running:
        next_str = get_next_huntbot()
        if not next_str:
            return True
        try:
            next_dt = datetime.strptime(next_str, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            clear_next_huntbot()
            return True
        now = datetime.now()
        if now >= next_dt:
            return True
        wait_secs = (next_dt - now).total_seconds()
        # Re-read the persisted timer after each short sleep. An OwO
        # "I AM STILL HUNTING" response can replace the old 12-hour fallback
        # while this task is already waiting.
        await asyncio.sleep(min(30, wait_secs))
    return False


async def send_hunt_message(cmd="owo huntbot 1"):
    if not state.huntbot_channel:
        return
    await state.huntbot_channel.send(cmd)


async def advance_after_completion():
    """Ping and queue the next huntbot command (only on real success).

    A 12-hour fallback is stored so the loop's existing task does not send
    a duplicate command while waiting for the new OwO response.
    """
    await ping_user()  # ONLY ping on real completion
    if not state.huntbot_running or not state.huntbot_channel:
        return
    await asyncio.sleep(5)  # 5s cooldown before sending
    await send_hunt_message("owo huntbot 1")
    set_next_huntbot(datetime.now() + timedelta(hours=12))
    print("[Huntbot] Sent next owo huntbot 1 after completion")


async def huntbot_loop():
    while state.huntbot_running:
        try:
            ready = await wait_until_destination()
            if not ready or not state.huntbot_running:
                break
            await asyncio.sleep(5)  # 5s cooldown before sending
            await send_hunt_message("owo huntbot 1")
            if not state.huntbot_running:
                break
            # NO ping here — only ping on real success via advance_after_completion
            try:
                temp_next = (datetime.now() + timedelta(hours=12)).strftime("%Y-%m-%d %H:%M:%S")
                cfg = load_stats()
                cfg["nextHuntbotAt"] = temp_next
                save_stats(cfg)
            except Exception:
                pass
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            break
        except Exception:
            await asyncio.sleep(5)


async def handle_huntbot_response(message):
    if not state.huntbot_running:
        return False
    content = getattr(message, "content", "") or ""
    if not content:
        return False
    text_upper = content.upper()
    text_lower = content.lower()
    if "here is your password" in text_lower:
        self_name = get_self_display_name()
        if self_name and self_name in content:
            await advance_after_completion()
            return True
        return False

    still_hunting = (
        "I AM STILL HUNTING" in text_upper
        or "I AM SRILL HUNTING" in text_upper
    )
    # Still-hunting replies also contain "BEEP BOOP", so check them first.
    # No ping happens here — just save the timer and wait.
    if "I WILL BE BACK IN" in text_upper or still_hunting:
        seconds = parse_time_from_text(content)
        if seconds is None or seconds <= 0:
            print("[Huntbot] Still-hunting response had no usable new timer")
            return False
        # Add a small safety buffer so the next command is not sent before
        # OwO's newly reported timer has fully elapsed.
        seconds += 60
        next_dt = datetime.now() + timedelta(seconds=seconds)
        set_next_huntbot(next_dt)
        print(
            f"[Huntbot] New timer saved; next owo huntbot 1 after "
            f"{seconds}s"
        )
        return True

    # Real success — "I AM BACK WITH" (or remaining BEEP BOOP that isn't still-hunting)
    if "I AM BACK WITH" in text_upper or "BEEP BOOP" in text_upper:
        clear_next_huntbot()
        await advance_after_completion()  # this is the ONLY place that pings
        return True
    return False


async def stop_huntbot():
    state.huntbot_running = False
    if getattr(state, 'huntbot_task', None):
        state.huntbot_task.cancel()
        state.huntbot_task = None
    state.huntbot_channel = None