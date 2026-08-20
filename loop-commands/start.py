import asyncio
import random
import json
import sys
import os

ROOT     = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOOP_DIR = os.path.join(ROOT, 'loop-commands')
NORM_DIR = os.path.join(ROOT, 'normal-commands')
sys.path.insert(0, ROOT)
sys.path.insert(0, LOOP_DIR)
sys.path.insert(0, NORM_DIR)

import state
import daily   as _daily_mod
import huntbot as _huntbot_mod
import gem     as _gem_mod


async def send_inventory_once():
    if not state.loop_channel:
        return
    try:
        # Mark this before the delay so the first hunt response cannot be
        # mistaken for an inventory response or spend stale inventory.
        state.waiting_for_inventory = True
        await asyncio.sleep(1.2)
        if not state.gem_enabled or not state.loop_running:
            state.waiting_for_inventory = False
            return
        await state.loop_channel.send('owo inventory')
        print('[Gem] Sent initial inventory request on -start')
    except Exception as e:
        print(f'[Gem] Inventory check failed: {e}')


def start_daily_if_enabled():
    if state.daily_running:
        return
    try:
        with open('stats.json', 'r') as f:
            cfg = json.load(f)
        if cfg.get('commands', {}).get('daily', False):
            state.daily_channel = state.loop_channel
            state.daily_running = True
            state.daily_task = asyncio.create_task(_daily_mod.daily_loop())
            print('[Daily] Auto-started')
    except Exception as e:
        print(f'[Daily] Auto-start failed: {e}')


def start_huntbot_if_enabled():
    if getattr(state, 'huntbot_running', False):
        return
    try:
        with open('stats.json', 'r') as f:
            cfg = json.load(f)
        if cfg.get('commands', {}).get('huntbot', False):
            state.huntbot_channel = state.loop_channel
            state.huntbot_running = True
            state.huntbot_task = asyncio.create_task(_huntbot_mod.huntbot_loop())
            print('[Huntbot] Auto-started')
    except Exception as e:
        print(f'[Huntbot] Auto-start failed: {e}')


async def hunt_loop():
    while state.loop_running:
        try:
            with open('stats.json', 'r') as f:
                cfg = json.load(f)

            await state.loop_channel.send('owo hunt')
            state.hunt_count += 1
            state.last_hunt_time = asyncio.get_event_loop().time()

            if cfg.get('commands', {}).get('battle', True):
                await asyncio.sleep(random.uniform(4, 6))
                await state.loop_channel.send('owo battle')
            else:
                await asyncio.sleep(3)

            if state.hunt_limit > 0 and state.hunt_count >= state.hunt_limit:
                if state.hunt_sell:
                    await asyncio.sleep(random.uniform(2, 3))
                    await state.loop_channel.send('owo sell all')

                start_daily_if_enabled()
                start_huntbot_if_enabled()

                rest_seconds = state.hunt_rest_minutes * 60
                elapsed = 0
                while elapsed < rest_seconds and state.loop_running:
                    chunk = min(30, rest_seconds - elapsed)
                    await asyncio.sleep(chunk)
                    elapsed += chunk

                if not state.loop_running:
                    break

                state.hunt_count = 0
                continue

            delay = random.uniform(state.hunt_min, state.hunt_max)
            await asyncio.sleep(delay)

        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f'[OwO] Loop error: {e}')
            await asyncio.sleep(3)

    state.loop_task    = None
    state.loop_running = False


async def handle(message, raw):
    if state.loop_running:
        try:
            await message.delete()
        except Exception:
            pass
        try:
            notif = await message.channel.send('⚠️ Already started')
            await asyncio.sleep(3)
            await notif.delete()
        except Exception:
            pass
        return

    parts = raw.strip().split()

    # Defaults
    hunt_limit    = 15
    sell_on_limit = False
    rest_minutes  = 10

    # parts[0] is the command name ("fstart" or "start")
    if len(parts) >= 2:
        try:
            hunt_limit = int(parts[1])
        except ValueError:
            pass

    if len(parts) >= 3:
        sell_on_limit = parts[2].lower() == 'true'

    if len(parts) >= 4:
        try:
            rest_minutes = int(parts[3])
        except ValueError:
            rest_minutes = 15

        if rest_minutes < 10:
            try:
                await message.delete()
            except Exception:
                pass
            try:
                notif = await message.channel.send(
                    '❌ Minimum rest time is **10 minutes**.\n'
                    'Example: `-fstart 15 false 10` or `-start 15 false 10`'
                )
                await asyncio.sleep(4)
                await notif.delete()
            except Exception:
                pass
            return

    state.hunt_limit        = hunt_limit
    state.hunt_sell         = sell_on_limit
    state.hunt_rest_minutes = rest_minutes
    state.hunt_count        = 0
    state.loop_channel      = message.channel
    state.loop_running      = True

    if getattr(state, 'gem_enabled', False):
        state.gem_inventory_fetched = True
        asyncio.create_task(send_inventory_once())

    state.loop_task = asyncio.create_task(hunt_loop())

    start_daily_if_enabled()
    start_huntbot_if_enabled()

    try:
        await message.delete()
    except Exception:
        pass

    print(f'[Start] Loop started | limit={hunt_limit} sell={sell_on_limit} rest={rest_minutes}m')