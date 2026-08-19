import asyncio
import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import state

# ── Internal loop ────────────────────────────────────────────
async def lootbox_loop():
    # Step 1: send owo inventory, wait up to 12s for count to be set
    await state.lb_channel.send('owo inventory')
    state.lb_waiting_inv = True
    print('[LB] Sent: owo inventory (checking box count)')

    for _ in range(24):                 # 24 × 0.5s = 12s max wait
        if not state.lb_running:
            return
        if state.lb_box_count >= 0:     # inventory was parsed
            break
        await asyncio.sleep(0.5)
    else:
        print('[LB] Timed out waiting for inventory — stopping')
        state.lb_running = False
        return

    count = state.lb_box_count
    print(f'[LB] Box count from inventory: {count}  threshold: {state.lb_amount}')

    if count < state.lb_amount:
        print(f'[LB] Not enough boxes ({count} < {state.lb_amount}) — stopping')
        state.lb_running = False
        return

    # Step 2: loop sending lootbox commands
    while state.lb_running:
        try:
            if count <= 0:
                print('[LB] Boxes exhausted — stopping')
                break

            if state.lb_amount > 20:
                # owo lootbox all — opens everything at once, then we're done
                await state.lb_channel.send('owo lootbox all')
                print(f'[LB] Sent: owo lootbox all  (had {count})')
                count = 0
            else:
                if count < state.lb_amount:
                    print(f'[LB] Remaining {count} < threshold {state.lb_amount} — stopping')
                    break
                await state.lb_channel.send(f'owo lootbox {state.lb_amount}')
                count -= state.lb_amount
                print(f'[LB] Sent: owo lootbox {state.lb_amount}  ({count} boxes left)')

            if count <= 0:
                break

            await asyncio.sleep(5)

        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f'[LB] Loop error: {e}')
            await asyncio.sleep(3)

    state.lb_running   = False
    state.lb_task      = None
    state.lb_box_count = -1
    print('[LB] Loop ended')


# ── Stop helper ──────────────────────────────────────────────
async def stop_lb():
    if state.lb_task:
        state.lb_task.cancel()
        try:
            await state.lb_task
        except Exception:
            pass
    state.lb_running   = False
    state.lb_task      = None
    state.lb_box_count = -1
    state.lb_waiting_inv = False
    print('[LB] Stopped')


# ── -autolb / -autolootbox handler ──────────────────────────
async def handle(message, raw):
    parts = raw.strip().split()
    # parts[0] is 'autolb' or 'autolootbox'
    arg = parts[1].lower() if len(parts) >= 2 else ''

    # ── Turn off ──────────────────────────────────────────────
    if arg in ('false', '0', 'off', 'stop'):
        if state.lb_running:
            await stop_lb()
            try:
                await message.delete()
            except Exception:
                pass
            notif = await message.channel.send('AutoLB: **OFF**')
            import asyncio as _a
            await _a.sleep(2)
            try:
                await notif.delete()
            except Exception:
                pass
        else:
            try:
                await message.delete()
            except Exception:
                pass
        return

    # ── Parse number ──────────────────────────────────────────
    try:
        amount = int(arg)
    except ValueError:
        try:
            await message.delete()
        except Exception:
            pass
        notif = await message.channel.send(
            '❌ Usage: `-autolb <3–250>` or `-autolb false`'
        )
        import asyncio as _a
        await _a.sleep(4)
        try:
            await notif.delete()
        except Exception:
            pass
        return

    # ── Validate range ────────────────────────────────────────
    if amount < 3 or amount > 250:
        try:
            await message.delete()
        except Exception:
            pass
        notif = await message.channel.send(
            f'❌ Amount must be **3 – 250**. You entered `{amount}`.'
        )
        import asyncio as _a
        await _a.sleep(4)
        try:
            await notif.delete()
        except Exception:
            pass
        return

    # ── Already running — restart ─────────────────────────────
    if state.lb_running:
        await stop_lb()

    # ── Start ─────────────────────────────────────────────────
    state.lb_running   = True
    state.lb_channel   = message.channel
    state.lb_amount    = amount
    state.lb_box_count = -1

    mode = 'lootbox all (loop)' if amount > 20 else f'lootbox {amount} (loop)'
    print(f'[LB] Started → #{message.channel.name}  amount={amount}  mode={mode}')

    state.lb_task = asyncio.create_task(lootbox_loop())

    try:
        await message.delete()
    except Exception:
        pass
    notif = await message.channel.send(f'AutoLB: **ON** (threshold `{amount}`)')
    import asyncio as _a
    await _a.sleep(2)
    try:
        await notif.delete()
    except Exception:
        pass
