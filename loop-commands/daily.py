import asyncio
import json
import sys
import os
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import state


# ── Daily loop ────────────────────────────────────────────────
async def daily_loop():
    while state.daily_running:
        try:
            with open('stats.json', 'r') as f:
                cfg = json.load(f)

            next_str = cfg.get('nextDailyAt', '').strip()
            if next_str:
                try:
                    next_dt = datetime.strptime(next_str, '%Y-%m-%d %H:%M:%S')
                    now = datetime.now()
                    if now < next_dt:
                        wait_secs = (next_dt - now).total_seconds()
                        print(f'[Daily] Sleeping {wait_secs:.0f}s until {next_str}')
                        slept = 0
                        while slept < wait_secs and state.daily_running:
                            chunk = min(30, wait_secs - slept)
                            await asyncio.sleep(chunk)
                            slept += chunk
                        if not state.daily_running:
                            break
                except ValueError:
                    pass  # Bad format — send now

            if not state.daily_running:
                break

            await state.daily_channel.send('owo daily')
            print('[Daily] Sent: owo daily')

            # --- PREVENT SPAM HERE ---
            # Set a temporary 24-hour timer in stats.json immediately.
            # When OwO responds, your on_message listener can overwrite this with the exact time.
            try:
                temp_next = (datetime.now() + timedelta(hours=24)).strftime('%Y-%m-%d %H:%M:%S')
                cfg['nextDailyAt'] = temp_next
                with open('stats.json', 'w') as f:
                    json.dump(cfg, f, indent=2)
            except Exception as save_err:
                print(f'[Daily] Failed to update temp nextDailyAt: {save_err}')

            # Give OwO bot up to 15s to respond; on_message updates stats.json
            await asyncio.sleep(15)

        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f'[Daily] Error: {e}')
            await asyncio.sleep(5)


async def stop_daily():
    state.daily_running = False
    if state.daily_task:
        state.daily_task.cancel()
        state.daily_task = None
    state.daily_channel = None