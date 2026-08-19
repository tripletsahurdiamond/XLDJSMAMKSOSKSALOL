import asyncio
import json
import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import state

SPEED_LABELS = {
    (28.0,  34.75): 'Slow',
    (21.0,  24.85): 'Efficiency',
    (19.85, 20.35): 'Fast',
}


def speed_label():
    for (mn, mx), label in SPEED_LABELS.items():
        if abs(state.hunt_min - mn) < 0.01 and abs(state.hunt_max - mx) < 0.01:
            return label
    return f'Custom ({state.hunt_min}–{state.hunt_max})'


async def handle(message):
    with open('stats.json', 'r') as f:
        cfg = json.load(f)

    hunt_enabled   = cfg['commands'].get('hunt', True)
    battle_enabled = cfg['commands'].get('battle', True)
    daily_enabled  = cfg['commands'].get('daily', False)
    next_daily_time = cfg.get('nextDailyAt', '').strip() or 'Not set'
    notification_user_id = cfg.get('pingID', '').strip() or 'Not set'

    hunt_progress = f'{state.hunt_count}/{state.hunt_limit}' if state.hunt_limit > 0 else str(state.hunt_count)
    gem_enabled = state.gem_enabled

    def status_icon(v):
        return '🟢' if v else '🔴'

    lines = [
        '```',
        '╔══════════════════════════════════╗',
        '║       OwO Neon Hub — Stats       ║',
        '╚══════════════════════════════════╝',
        '',
        f'  {status_icon(state.loop_running)}  Hunt Loop     : {"Running" if state.loop_running else "Stopped"}',
        f'  {status_icon(state.daily_running)}  Daily Loop    : {"Running" if state.daily_running else "Stopped"}',
        '',
        f'  {status_icon(hunt_enabled)}  Hunt          : {hunt_enabled}',
        f'  {status_icon(battle_enabled)}  Battle        : {battle_enabled}',
        f'  {status_icon(daily_enabled)}  Daily         : {daily_enabled}',
        f'  {status_icon(gem_enabled)}  Gem           : {gem_enabled}',
        '',
        f'  🎯  Hunt Progress : {hunt_progress}',
        f'  ⚡  Speed         : {speed_label()}',
        f'  🎁  Next Daily    : {next_daily_time}',
        f'  🔔  Notification User ID : {notification_user_id}',
        '```',
    ]

    try:
        await message.delete()
    except Exception:
        pass
    notif = await message.channel.send('\n'.join(lines))
    await asyncio.sleep(15)
    try:
        await notif.delete()
    except Exception:
        pass