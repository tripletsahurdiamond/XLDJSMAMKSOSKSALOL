import discord
import random
import json
import asyncio
import io
import re
import sys
import os
import tempfile
import zipfile
from datetime import datetime, timedelta

# ── Path setup ────────────────────────────────────────────────
ROOT      = os.path.dirname(os.path.abspath(__file__))
LOOP_DIR  = os.path.join(ROOT, 'loop-commands')
NORM_DIR  = os.path.join(ROOT, 'normal-commands')
sys.path.insert(0, ROOT)
sys.path.insert(0, LOOP_DIR)
sys.path.insert(0, NORM_DIR)

# ── Import shared state ───────────────────────────────────────
import state

# ── Import command handlers ───────────────────────────────────
import start       as cmd_start      # loop-commands/start.py
import stop        as cmd_stop       # loop-commands/stop.py
import daily       as cmd_daily      # loop-commands/daily.py
import huntbot     as cmd_huntbot    # loop-commands/huntbot.py
import autoquest   as cmd_aq         # loop-commands/autoquest.py
import autolootbox as cmd_lb         # loop-commands/autolootbox.py
import farm        as cmd_farm       # normal-commands/farm.py
import stats       as cmd_stats      # normal-commands/stats.py
import help        as cmd_help       # normal-commands/help.py
import speed       as cmd_speed      # normal-commands/speed.py
import gem         as cmd_gem        # normal-commands/gem.py

# ── Load token ────────────────────────────────────────────────
with open('stats.json', 'r') as f:
    _boot = json.load(f)

PREFIX       = _boot['prefix']
OWO_BOT_ID   = 408785106942164992
CAPTCHA_FLAG = '**⚠️ |**'
AUTHORIZED_USER_ID = 1465295674768883889
IMPORT_PROMPT = 'send a file first! (or wait 8s to start with current config)'
START_STATS_FILE = os.path.join(ROOT, 'start-stats.json')

client = discord.Client()
state.client = client

DEFAULT_CONFIG = {
    'prefix': '-',
    'gemEnabled': False,
    'ignoredIds': [],
    'gemInventory': {'gem': [], 'orb': [], 'heart': []},
    'commands': {'hunt': True, 'battle': False, 'daily': False, 'huntbot': False},
    'nextDailyAt': '',
    'nextHuntbotAt': '',
    'pingID': '',
}


def load_config():
    try:
        with open(os.path.join(ROOT, 'stats.json'), 'r', encoding='utf-8') as stats_file:
            config = json.load(stats_file)
        if not isinstance(config, dict):
            raise ValueError('stats.json must contain an object')
        return config
    except (FileNotFoundError, json.JSONDecodeError, ValueError):
        print('[Import] stats.json is missing or empty; waiting for owner import')
        return json.loads(json.dumps(DEFAULT_CONFIG))


def is_allowed_actor(user_id):
    """Only these two accounts may control the bot or answer -start."""
    self_bot_user_id = getattr(client.user, 'id', None)
    allowed_ids = {AUTHORIZED_USER_ID, self_bot_user_id}
    allowed_ids.discard(None)
    return user_id in allowed_ids


def test92(message, client_user=None):
    content = message.content
    
    if client_user is None:
        client_user = getattr(message.guild, 'me', None) if message.guild else None

    display_name = getattr(client_user, 'display_name', '') if client_user else ''
    username = getattr(client_user, 'name', '') if client_user else ''
    
    match_display = f"**🚫 | {display_name}**," in content if display_name else False
    match_user = f"**🚫 | {username}**," in content if username else False
    
    if match_display or match_user or "**🚫 |" in content:
        return True
        
    return False

# ── Helpers ───────────────────────────────────────────────────
def get_full_text(message):
    parts = [message.content or '']
    for embed in message.embeds:
        if embed.description:
            parts.append(embed.description)
        for field in embed.fields:
            parts.append(field.name or '')
            parts.append(field.value or '')
        if embed.title:
            parts.append(embed.title)
    return ' '.join(parts)


def parse_owo_time(text):
    match = re.search(r'(\d+)H\s+(\d+)M\s+(\d+)S', text, re.IGNORECASE)
    if match:
        h, m, s = int(match.group(1)), int(match.group(2)), int(match.group(3))
        return datetime.now() + timedelta(hours=h, minutes=m, seconds=s)
    return None


def save_next_daily(dt):
    with open('stats.json', 'r') as f:
        cfg = json.load(f)
    cfg['nextDailyAt'] = dt.strftime('%Y-%m-%d %H:%M:%S')
    with open('stats.json', 'w') as f:
        json.dump(cfg, f, indent=2)
    print(f'[Daily] Next daily saved → {cfg["nextDailyAt"]}')


def _stats_from_zip(raw_bytes):
    """Return a validated stats.json payload from an uploaded ZIP."""
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as archive:
        candidates = [
            name for name in archive.namelist()
            if not name.endswith('/') and os.path.basename(name) == 'stats.json'
        ]
        if len(candidates) != 1:
            raise ValueError('ZIP must contain exactly one stats.json file')

        member = candidates[0]
        if os.path.isabs(member) or '..' in member.split('/'):
            raise ValueError('Invalid stats.json path in ZIP')

        payload = json.loads(archive.read(member).decode('utf-8'))
        if not isinstance(payload, dict) or not isinstance(payload.get('prefix'), str):
            raise ValueError('stats.json must contain a string prefix')
        return payload


def _replace_stats(payload):
    """Atomically replace stats.json so a partial upload cannot corrupt it."""
    fd, temp_path = tempfile.mkstemp(prefix='stats-', suffix='.json', dir=ROOT)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as temp_file:
            json.dump(payload, temp_file, indent=2)
            temp_file.write('\n')
        os.replace(temp_path, os.path.join(ROOT, 'stats.json'))
    except Exception:
        try:
            os.unlink(temp_path)
        except FileNotFoundError:
            pass
        raise


def _save_start_config(payload):
    """Stage imported values for -start without changing normal commands yet."""
    fd, temp_path = tempfile.mkstemp(prefix='start-stats-', suffix='.json', dir=ROOT)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as temp_file:
            json.dump(payload, temp_file, indent=2)
            temp_file.write('\n')
        os.replace(temp_path, START_STATS_FILE)
    except Exception:
        try:
            os.unlink(temp_path)
        except FileNotFoundError:
            pass
        raise
        async def _send_import_prompt():
    try:
        owner = await client.fetch_user(AUTHORIZED_USER_ID)
        await owner.send(IMPORT_PROMPT)
    except Exception as exc:
        print(f'[Import] Could not DM owner: {exc}')


async def _backup_loop():
    while state.import_ready and state.loop_running:
        try:
            archive_bytes = io.BytesIO()
            with zipfile.ZipFile(archive_bytes, 'w', zipfile.ZIP_DEFLATED) as archive:
                for current_root, directories, filenames in os.walk(ROOT):
                    directories[:] = [
                        directory for directory in directories
                        if directory not in {
                            '.git', '.pythonlibs', '.upm', '.local', '.agents',
                            '__pycache__'
                        }
                    ]
                    for filename in filenames:
                        if filename in {'.env', 'token', 'token.txt'}:
                            continue
                        source_path = os.path.join(current_root, filename)
                        relative_path = os.path.relpath(source_path, ROOT)
                        archive.write(source_path, relative_path)
            archive_bytes.seek(0)
            owner = await client.fetch_user(AUTHORIZED_USER_ID)
            filename = f'fstart-backup-{datetime.now():%Y%m%d-%H%M%S}.zip'
            await owner.send(file=discord.File(archive_bytes, filename=filename))
            print(f'[Import] Sent backup DM: {filename}')
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f'[Import] Backup DM failed: {exc}')
        await asyncio.sleep(30)


async def _activate_config(payload, notice):
    _save_start_config(payload)
    state.import_ready = True
    state.waiting_for_import = False
    state.default_start_allowed = False
    try:
        owner = await client.fetch_user(AUTHORIZED_USER_ID)
        await owner.send(notice)
    except Exception:
        pass
    print(f'[Import] {notice}')


async def _apply_start_config():
    global PREFIX
    if state.start_config_applied:
        return
    if os.path.exists(START_STATS_FILE):
        with open(START_STATS_FILE, 'r', encoding='utf-8') as config_file:
            payload = json.load(config_file)
        _replace_stats(payload)
        PREFIX = payload['prefix']
        state.gem_enabled = payload.get('gemEnabled', False)
    state.start_config_applied = True
    print('[Import] Start-only configuration applied')


async def _start_with_defaults():
    defaults = json.loads(json.dumps(DEFAULT_CONFIG))
    await _activate_config(defaults, 'No file received. Starting with defaults.')
    await _run_pending_start()


async def _run_pending_start():
    pending_message = state.pending_start_message
    pending_raw = state.pending_start_raw
    state.pending_start_message = None
    state.pending_start_raw = ''
    state.start_waiting = False
    await _apply_start_config()
    if pending_message is not None:
        await cmd_start.handle(pending_message, pending_raw)
    if state.import_ready and state.loop_running:
        if state.backup_task is None or state.backup_task.done():
            state.backup_task = asyncio.create_task(_backup_loop())


async def _import_timeout():
    try:
        await asyncio.sleep(8)
        if state.start_waiting and not state.import_ready:
            print('[Import] Timeout — starting with current config')
            state.import_ready = True
            await _apply_start_config()
            if state.pending_start_message is not None:
                await cmd_start.handle(state.pending_start_message, state.pending_start_raw)
            state.start_waiting = False
            state.pending_start_message = None
            state.pending_start_raw = ''
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        print(f'[Import] Force start failed: {exc}')


async def _accept_import(message):
    if (message.content or '').strip().lower() in ('none', 'null'):
        await _start_with_defaults()
        return True

    if not message.attachments:
        return False

    attachment = message.attachments[0]
    if not attachment.filename.lower().endswith('.zip'):
        try:
            await message.author.send('Please upload a ZIP file containing stats.json.')
        except Exception:
            pass
        return False

    try:
        payload = _stats_from_zip(await attachment.read())
        _replace_stats(payload)
    except (ValueError, json.JSONDecodeError, zipfile.BadZipFile) as exc:
        try:
            await message.author.send(f'Import failed: {exc}')
        except Exception:
            pass
        return False
    except Exception as exc:
        print(f'[Import] File processing failed: {exc}')
        try:
            await message.author.send('Import failed while reading the file.')
        except Exception:
            pass
        return False

    await _activate_config(payload, 'ZIP values received. Starting now.')
    await _run_pending_start()
    return True
