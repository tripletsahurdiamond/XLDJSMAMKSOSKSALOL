import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import state
import autoquest as _autoquest_mod


async def stop_loop():
    state.loop_running = False
    if state.loop_task:
        state.loop_task.cancel()
        state.loop_task = None
    state.loop_channel = None

    # A new -start must begin a fresh import/default window. Otherwise the
    # previous start remains marked ready and the next -start is skipped.
    state.import_ready = False
    state.waiting_for_import = False
    state.default_start_allowed = False
    state.start_config_applied = False
    state.start_waiting = False
    state.pending_start_message = None
    state.pending_start_raw = ''
    if state.import_timeout_task and not state.import_timeout_task.done():
        state.import_timeout_task.cancel()
    state.import_timeout_task = None


# ── -stop handler ─────────────────────────────────────────────
async def handle(message):
    aq_matches = (
        getattr(state, 'aq_running', False)
        and getattr(state, 'aq_channel', None) is not None
        and message.channel.id == state.aq_channel.id
    )
    loop_matches = (
        state.loop_running
        and state.loop_channel is not None
        and message.channel.id == state.loop_channel.id
    )

    if not aq_matches and not loop_matches:
        return

    if aq_matches:
        await _autoquest_mod.stop_all()
        print('[AQ] AutoQuest stopped manually')

    if loop_matches:
        await stop_loop()
        print('[OwO] Loop stopped manually')

    try:
        await message.delete()
    except Exception:
        pass
