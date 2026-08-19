import asyncio
import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import state

SPEEDS = {
    'slow':       (28.0,  34.75),
    'efficiency': (21.0,  24.85),
    'fast':       (19.85, 20.35),
}


# ── -speed <value> handler ────────────────────────────────────
async def handle(message, raw):
    parts = raw.strip().split()
    if len(parts) < 2:
        try:
            await message.delete()
        except Exception:
            pass
        notif = await message.channel.send(
            'Usage: **-speed slow / efficiency / fast**'
        )
        await asyncio.sleep(4)
        try:
            await notif.delete()
        except Exception:
            pass
        return

    value = parts[1].lower()
    if value not in SPEEDS:
        try:
            await message.delete()
        except Exception:
            pass
        notif = await message.channel.send(
            f'Unknown speed **{value}**. Use: slow / efficiency / fast'
        )
        await asyncio.sleep(4)
        try:
            await notif.delete()
        except Exception:
            pass
        return

    mn, mx = SPEEDS[value]
    state.hunt_min = mn
    state.hunt_max = mx
    print(f'[OwO] Speed set → {value}  ({mn}–{mx}s)')

    try:
        await message.delete()
    except Exception:
        pass
    notif = await message.channel.send(
        f'Speed: **{value.capitalize()}**  `({mn} – {mx}s)`'
    )
    await asyncio.sleep(3)
    try:
        await notif.delete()
    except Exception:
        pass
