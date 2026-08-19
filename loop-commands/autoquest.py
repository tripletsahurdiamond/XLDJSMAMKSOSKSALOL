import asyncio
import json
import random
import re
import sys
import os
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import state


_SPEC_RE = re.compile(
    r'^(?P<current>\d+)\s*/\s*(?P<target>\d+)\s*'
    r'(?P<name>daily|vote|cookie|lootbox|weaponcrates?|crates)$',
    re.IGNORECASE,
)
_PROGRESS_RE = re.compile(r'\[(\d+)\s*/\s*(\d+)\]')
_TIME_RE = re.compile(r'(\d+)\s*([HMS])', re.IGNORECASE)
_SEND_LOCK = asyncio.Lock()


def _load_stats():
    with open(os.path.join(ROOT, 'stats.json'), 'r') as f:
        return json.load(f)


def _save_stats(cfg):
    with open(os.path.join(ROOT, 'stats.json'), 'w') as f:
        json.dump(cfg, f, indent=2)


def _normal_name(name):
    name = name.lower()
    if name in ('weaponcrate', 'weaponcrates', 'crates'):
        return 'weaponcrates'
    return name


def _parse_specs(parts):
    specs = {
        'daily': [0, 0],
        'vote': [0, 0],
        'cookie': [0, 0],
        'lootbox': [0, 0],
        'weaponcrates': [0, 0],
    }
    mode = None

    for token in parts[1:]:
        match = _SPEC_RE.fullmatch(token)
        if match:
            name = _normal_name(match.group('name'))
            current = int(match.group('current'))
            target = int(match.group('target'))
            if target < 0 or current < 0 or current > target:
                raise ValueError(f'Invalid progress: {token}')
            specs[name] = [current, target]
            continue

        lowered = token.lower()
        if lowered in ('daily', 'weekly', 'quest'):
            mode = lowered
            continue

        raise ValueError(f'Unknown AutoQuest option: {token}')

    if mode is None:
        raise ValueError('Choose daily, weekly, or quest')
    return specs, mode


def _self_names(message):
    names = set()
    client = getattr(state, 'client', None)
    user = getattr(client, 'user', None) if client else None
    guild = getattr(message, 'guild', None)
    for obj in (user, getattr(guild, 'me', None)):
        if not obj:
            continue
        for attr in ('display_name', 'global_name', 'name', 'nick'):
            value = getattr(obj, attr, None)
            if value:
                names.add(str(value).casefold())
    return {name for name in names if name.strip()}


def _is_own_message(full, message):
    names = _self_names(message)
    return bool(names) and any(name in full.casefold() for name in names)


async def _temporary_notice(channel, text, seconds=3):
    try:
        notice = await channel.send(text)
        await asyncio.sleep(seconds)
        await notice.delete()
    except Exception:
        pass


async def _send_rate_limited(channel, content):
    """Send one AutoQuest command using the selected hunt speed interval."""
    while state.aq_running:
        async with _SEND_LOCK:
            if not state.aq_running:
                return False

            now = asyncio.get_running_loop().time()
            wait_for = state.aq_next_send_at - now
            if wait_for > 0:
                # Do not hold the lock while sleeping; stop/cancel remains
                # responsive and another objective can claim the next slot.
                pass
            else:
                try:
                    await channel.send(content)
                except Exception as e:
                    print(f'[AQ] Send failed for {content!r}: {e}')
                    return False

                # Match -speed efficiency/slow/fast, including its random
                # interval, instead of allowing concurrent 2–4 command bursts.
                interval = random.uniform(
                    max(0.0, state.hunt_min),
                    max(state.hunt_min, state.hunt_max),
                )
                state.aq_next_send_at = (
                    asyncio.get_running_loop().time() + interval
                )
                return True

        await asyncio.sleep(min(wait_for, 1.0))

    return False


async def _run_daily():
    if state.aq_daily_current >= state.aq_daily_target:
        return
    state.aq_daily_waiting = True
    try:
        if not await _send_rate_limited(state.aq_channel, 'owo daily'):
            state.aq_daily_waiting = False
            return
        print('[AQ] Sent: owo daily')
    except Exception as e:
        print(f'[AQ] Daily send failed: {e}')
        state.aq_daily_waiting = False
        return

    # on_message marks this complete when OwO answers and saves its timer.
    for _ in range(60):
        if not state.aq_running or not state.aq_daily_waiting:
            break
        await asyncio.sleep(1)
    if state.aq_daily_waiting:
        print('[AQ] Daily response not seen yet; leaving progress unchanged')


async def _run_cookie():
    # Cookie objectives are valid in every AutoQuest mode. The mode controls
    # the informational quest behavior; the cookie objective itself follows
    # OwO's once-per-day timer.
    ping_id = str(_load_stats().get('pingID', '')).strip()
    if not ping_id:
        print('[AQ] Cookie skipped — pingID is not configured')
        return

    while state.aq_running and state.aq_cookie_current < state.aq_cookie_target:
        try:
            if not await _send_rate_limited(
                state.aq_channel, f'owo cookie {ping_id}'
            ):
                return
            state.aq_cookie_current += 1
            print(
                f'[AQ] Sent: owo cookie {ping_id} '
                f'({state.aq_cookie_current}/{state.aq_cookie_target})'
            )
        except Exception as e:
            print(f'[AQ] Cookie send failed: {e}')
            return

        if state.aq_cookie_current >= state.aq_cookie_target:
            break

        # OwO cookies are daily. Keep a persistent next-send timestamp so a
        # restart does not immediately spam the command.
        state.aq_cookie_next_at = datetime.now() + timedelta(days=1)
        while state.aq_running and datetime.now() < state.aq_cookie_next_at:
            await asyncio.sleep(min(30, (state.aq_cookie_next_at - datetime.now()).total_seconds()))


async def _run_hunt_objective():
    state.aq_lootbox_active = True
    state.aq_hunt_owned = not state.loop_running
    print('[AQ] Lootbox objective hunting started')

    try:
        while state.aq_running and state.aq_lootbox_active:
            if state.aq_hunt_owned:
                if not await _send_rate_limited(state.aq_channel, 'owo hunt'):
                    break
                print('[AQ] Sent: owo hunt for lootbox objective')
                await asyncio.sleep(random.uniform(state.hunt_min, state.hunt_max))
            else:
                # The regular hunt loop is already supplying hunt messages.
                await asyncio.sleep(2)
    except asyncio.CancelledError:
        pass
    finally:
        state.aq_lootbox_active = False
        if state.aq_hunt_owned:
            state.aq_hunt_owned = False


async def _run_battle_objective():
    state.aq_battle_active = True
    print('[AQ] Weapon-crate battle objective started')
    try:
        while state.aq_running and state.aq_battle_active:
            if not await _send_rate_limited(state.aq_channel, 'owo battle'):
                break
            print('[AQ] Sent: owo battle for weapon-crate objective')
            # The global AutoQuest limiter controls the actual interval.
            await asyncio.sleep(1)
    except asyncio.CancelledError:
        pass
    finally:
        state.aq_battle_active = False


async def _cancel_task(task):
    if not task:
        return
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    except Exception:
        pass


async def stop_objective(which):
    if which == 'lootbox':
        state.aq_lootbox_active = False
        task = state.aq_hunt_task
        state.aq_hunt_task = None
        await _cancel_task(task)
        print('[AQ] Lootbox objective stopped')
    elif which == 'battle':
        state.aq_battle_active = False
        task = state.aq_battle_task
        state.aq_battle_task = None
        await _cancel_task(task)
        print('[AQ] Weapon-crate battle objective stopped')


async def stop_all():
    state.aq_running = False
    state.aq_daily_waiting = False
    state.aq_lootbox_active = False
    state.aq_battle_active = False
    tasks = [
        state.aq_daily_task,
        state.aq_cookie_task,
        state.aq_hunt_task,
        state.aq_battle_task,
    ]
    state.aq_daily_task = None
    state.aq_cookie_task = None
    state.aq_hunt_task = None
    state.aq_battle_task = None
    for task in tasks:
        await _cancel_task(task)
    state.aq_hunt_owned = False
    state.aq_channel = None
    state.aq_mode = None
    state.aq_cookie_next_at = None
    state.aq_next_send_at = 0.0
    print('[AQ] AutoQuest stopped')


async def handle(message, raw):
    parts = raw.strip().split()

    if len(parts) >= 2 and parts[1].lower() == 'stop':
        which = parts[2].lower() if len(parts) >= 3 else 'all'
        if which in ('all', 'autoquest', 'aq'):
            await stop_all()
        elif which in ('lootbox', 'battle'):
            await stop_objective(which)
        else:
            await _temporary_notice(message.channel, '❌ Use `autoquest stop lootbox` or `autoquest stop battle`')
            return
        try:
            await message.delete()
        except Exception:
            pass
        return

    try:
        specs, mode = _parse_specs(parts)
    except ValueError as e:
        await _temporary_notice(
            message.channel,
            '❌ Usage: `-autoquest 0/1daily 0/1vote 0/3cookie '
            '0/3lootbox 0/3weaponcrates daily|weekly|quest`'
        )
        print(f'[AQ] {e}')
        return

    # Do not share the channel with the normal hunt/battle loop. That would
    # bypass the AutoQuest limiter and create the burst the command is meant
    # to prevent; stop the normal loop first.
    if state.loop_running:
        try:
            await message.delete()
        except Exception:
            pass
        print('[AQ] Ignored AutoQuest start while normal loop is active; use -stop first')
        return

    await stop_all()
    state.aq_running = True
    state.aq_channel = message.channel
    state.aq_mode = mode
    state.aq_daily_current, state.aq_daily_target = specs['daily']
    state.aq_vote_current, state.aq_vote_target = specs['vote']
    state.aq_cookie_current, state.aq_cookie_target = specs['cookie']
    state.aq_lootbox_current, state.aq_lootbox_target = specs['lootbox']
    state.aq_weapon_current, state.aq_weapon_target = specs['weaponcrates']

    print(f'[AQ] Started mode={mode} specs={specs}')

    # Keep informational responses in one message so a multi-objective
    # AutoQuest start does not create a 2–4 message burst.
    notices = []
    if mode == 'weekly':
        notices.append('Weekly WIP')
    elif mode == 'quest':
        notices.append('quest SOON')

    # Vote is an informational action by design, not an OwO command.
    if state.aq_vote_current < state.aq_vote_target:
        notices.append('VOTING SOON')
        state.aq_vote_current = state.aq_vote_target

    if notices:
        await message.channel.send('\n'.join(notices))

    if state.aq_daily_current < state.aq_daily_target:
        state.aq_daily_task = asyncio.create_task(_run_daily())

    if state.aq_cookie_current < state.aq_cookie_target:
        state.aq_cookie_task = asyncio.create_task(_run_cookie())

    if state.aq_lootbox_current < state.aq_lootbox_target:
        # Set this synchronously so a concurrent -start cannot slip in
        # before the newly-created hunt task gets its first scheduler tick.
        state.aq_lootbox_active = True
        state.aq_hunt_task = asyncio.create_task(_run_hunt_objective())

    if state.aq_weapon_current < state.aq_weapon_target:
        state.aq_battle_task = asyncio.create_task(_run_battle_objective())

    try:
        await message.delete()
    except Exception:
        pass


def _save_daily_timer(full):
    matches = _TIME_RE.findall(full)
    if not matches:
        return
    seconds = 0
    for amount, unit in matches:
        amount = int(amount)
        unit = unit.upper()
        seconds += amount * {'H': 3600, 'M': 60, 'S': 1}[unit]
    cfg = _load_stats()
    cfg['nextDailyAt'] = (datetime.now() + timedelta(seconds=seconds)).strftime(
        '%Y-%m-%d %H:%M:%S'
    )
    _save_stats(cfg)


async def handle_owo_message(full, message):
    if not state.aq_running or not state.aq_channel:
        return
    if message.channel.id != state.aq_channel.id:
        return
    if not _is_own_message(full, message):
        return

    lower = full.casefold()

    if state.aq_daily_waiting and (
        'here is your daily cowoncy' in lower or 'you need to wait' in lower
    ):
        state.aq_daily_current = state.aq_daily_target
        state.aq_daily_waiting = False
        _save_daily_timer(full)
        print(f'[AQ] Daily complete → {state.aq_daily_current}/{state.aq_daily_target}')

    progress = [
        (int(current), int(target))
        for current, target in _PROGRESS_RE.findall(full)
    ]

    if state.aq_lootbox_active and 'weapon crate' not in lower:
        for current, target in progress:
            if target == state.aq_lootbox_target and current >= target:
                state.aq_lootbox_current = target
                await stop_objective('lootbox')
                print('[AQ] Lootbox objective complete')
                break

    if state.aq_battle_active and 'weapon crate' in lower:
        for current, target in progress:
            if target == state.aq_weapon_target and current >= target:
                state.aq_weapon_current = target
                await stop_objective('battle')
                print('[AQ] Weapon-crate objective complete')
                break