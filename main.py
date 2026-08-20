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
IMPORT_PROMPT = 'send a file first!'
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
    
    # If client_user wasn't passed, fallback to message.guild.me or message.author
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
    owner = await client.fetch_user(AUTHORIZED_USER_ID)
    await owner.send(notice)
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
    await _activate_config(defaults, 'No file received in 3 minutes. Starting with defaults.')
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
        await asyncio.sleep(180)
        if state.start_waiting and not state.import_ready:
            await _start_with_defaults()
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        print(f'[Import] Default startup failed: {exc}')


async def _accept_import(message):
    if (message.content or '').strip().lower() == 'none':
        await _start_with_defaults()
        return True

    if not message.attachments:
        return False

    attachment = message.attachments[0]
    if not attachment.filename.lower().endswith('.zip'):
        await message.author.send('Please upload a ZIP file containing stats.json.')
        return False

    try:
        payload = _stats_from_zip(await attachment.read())
        _replace_stats(payload)
    except (ValueError, json.JSONDecodeError, zipfile.BadZipFile) as exc:
        await message.author.send(f'Import failed: {exc}')
        return False
    except Exception as exc:
        print(f'[Import] File processing failed: {exc}')
        await message.author.send('Import failed while reading the file.')
        return False

    await _activate_config(payload, 'ZIP values received. Starting now.')
    await _run_pending_start()
    return True


# ── Events ────────────────────────────────────────────────────
@client.event
async def on_ready():
    if state.import_timeout_task and not state.import_timeout_task.done():
        state.import_timeout_task.cancel()
    state.import_ready = False
    state.waiting_for_import = False
    state.default_start_allowed = False
    state.start_config_applied = False
    state.start_waiting = False
    state.pending_start_message = None
    state.pending_start_raw = ''

    # Restore persisted gem state so -farm gem survives bot restarts
    _cfg = load_config()
    state.gem_enabled = _cfg.get('gemEnabled', False)

    print('''
███╗░░██╗███████╗░█████╗░███╗░░██╗
████╗░██║██╔════╝██╔══██╗████╗░██║
██╔██╗██║█████╗░░██║░░██║██╔██╗██║
██║╚████║██╔══╝░░██║░░██║██║╚████║
██║░╚███║███████╗╚█████╔╝██║░╚███║
╚═╝░░╚══╝╚══════╝░╚════╝░╚═╝░░╚══╝

██╗░░██╗██╗░░░██╗██████╗░
██║░░██║██║░░░██║██╔══██╗
███████║██║░░░██║██████╦╝
██╔══██║██║░░░██║██╔══██╗
██║░░██║╚██████╔╝██████╦╝
╚═╝░░╚═╝░╚═════╝░╚═════╝░
''')
    print(f'  User    : {client.user}')
    print(f'  Prefix  : {PREFIX}')
    print(f'  Gem     : {state.gem_enabled}')
    print('')


@client.event
async def on_message(message):
    # The owner controls imports through DMs. Never accept files from anyone
    # else, and never let the self-bot process its own prompt/backup messages.
    can_import = is_allowed_actor(message.author.id)
    if can_import and state.start_waiting:
        if message.attachments:
            await _accept_import(message)
            return
        if (message.content or '').strip().lower() in ('none', 'null'):
            await _accept_import(message)
            return

    # ── OwO bot messages ──────────────────────────────────────
    if message.author.id == OWO_BOT_ID:
        if test92(message, client.user):
            return

        full = get_full_text(message)

        # ── Captcha ───────────────────────────────────────────
        if CAPTCHA_FLAG in full:
            print('[OwO] ⚠️  Captcha detected — stopping all loops!')
            await cmd_stop.stop_loop()
            await cmd_daily.stop_daily()
            with open('stats.json', 'r') as f:
                cfg = json.load(f)
            ping_id = cfg.get('pingID', '').strip()
            if ping_id:
                try:
                    await message.channel.send(f'<@{ping_id}> ⚠️ Captcha detected! Loop stopped.')
                    print(f'[OwO] Pinged user {ping_id}')
                except Exception as e:
                    print(f'[OwO] Ping failed: {e}')
            return

        if state.loop_channel and message.channel.id != state.loop_channel.id: return

        # ── Huntbot response handling ──────────────────────────
        # This must run before the generic OwO handlers so a completed
        # huntbot cycle can ping and immediately send the next command.
        if getattr(state, 'huntbot_running', False):
            if await cmd_huntbot.handle_huntbot_response(message):
                return

        # ── AutoQuest response handling ────────────────────────
        # This observes daily timers and quest progress without consuming
        # the message, so the existing gem/daily handlers still work too.
        if getattr(state, 'aq_running', False):
            await cmd_aq.handle_owo_message(full, message)

        # ── Daily responses ───────────────────────────────────
        if state.daily_running and 'Here is your daily cowoncy' in full:
            next_dt = parse_owo_time(full)
            if next_dt:
                save_next_daily(next_dt)
            else:
                print('[Daily] Could not parse timer from success message')
            return

        if state.daily_running and 'You need to wait' in full:
            next_dt = parse_owo_time(full)
            if next_dt:
                save_next_daily(next_dt)
            else:
                print('[Daily] Could not parse timer from already-claimed message')
            return

        # ── LootBox: inventory response ───────────────────────
        if state.lb_waiting_inv:
            # Parse item 050 (box) count from inventory message
            import re as _re
            _SUP = {'⁰':'0','¹':'1','²':'2','³':'3','⁴':'4',
                    '⁵':'5','⁶':'6','⁷':'7','⁸':'8','⁹':'9'}
            m = _re.search(r'`050`<:[^>]+>([⁰¹²³⁴⁵⁶⁷⁸⁹]+)', full)
            if m:
                state.lb_box_count = int(''.join(_SUP.get(c, c) for c in m.group(1)))
                state.lb_waiting_inv = False
                print(f'[LB] Box count parsed: {state.lb_box_count}')
            return

        # ── Gem: inventory response ───────────────────────────
        if state.waiting_for_inventory:
            parsed = cmd_gem.parse_inventory(full)
            if parsed:
                state.waiting_for_inventory = False
                cmd_gem.save_inventory(parsed)
                print('[Gem] Inventory response received and saved')
            return

        # ── Gem: detect missing shapes in OWO HUNT response ONLY ─
        # Fires when:
        #   1. gem is enabled + loop is running
        #   2. OwO message arrived within 12s of OUR "owo hunt" send
        #   3. Message looks like a hunt result (keyword guard vs battle/daily)
        # NOTE: no username check — OwO uses server nickname which we can't
        #       reliably read. The 12s time window is tight enough on its own.
        if state.gem_enabled and state.loop_running:
            # Weapon-crate notifications also contain "You found", but they
            # are not gem-buff hunt results and must never trigger a refill.
            if 'weapon crate' in full.casefold():
                print('[Gem] Ignored weapon-crate hunt notice')
                return

            # A cooldown belongs to this account only when OwO includes its
            # displayed name. Release the reservation without decrementing;
            # the next hunt will retry.
            if cmd_gem.is_self_slowdown(full, client.user, message.guild):
                cmd_gem.handle_slowdown()
                return

            # Handle "Already used or gem does not exist"
            if cmd_gem.handle_use_error(full, message.channel):
                # The command was rejected; keep counts unchanged and let
                # the next hunt choose the same ID again.
                state.gem_pending_use = []
                return

            # Any non-cooldown OwO response after a use is acceptance.
            if state.gem_pending_use:
                cmd_gem.commit_pending_use()

            elapsed = asyncio.get_event_loop().time() - state.last_hunt_time
            if 0 < elapsed < 12:
                # Hunt keyword guard — must match OwO hunt response, not battle/daily
                HUNT_KEYS = ['you found', 'empowered', 'hunt is', 'caught', 'ran away', 'escaped']
                if not any(k in full.lower() for k in HUNT_KEYS):
                    return  # not a hunt result — skip
                if not cmd_gem.is_own_owo_message(full, client.user, message.guild):
                    print('[Gem] Hunt response is for another display name — skipped')
                    return
                missing = cmd_gem.detect_missing_shapes(full)
                print(f'[Gem] Hunt msg detected  missing={missing}  elapsed={elapsed:.1f}s')
                if missing:
                    asyncio.create_task(cmd_gem.use_missing_gems_batch(message.channel, missing))
        return

    # ── Handle self-bot and authorized controller commands ───
    is_authorized_controller = is_allowed_actor(message.author.id)
    if not is_authorized_controller:
        return
    if not message.content.startswith(PREFIX):
        return

    raw = message.content[len(PREFIX):]
    cmd = raw.strip().lower()

    is_start_command = cmd == 'fstart' or cmd.startswith('fstart ')
    if is_start_command and not state.import_ready:
        if can_import and not state.start_waiting:
            state.start_waiting = True
            state.pending_start_message = message
            state.pending_start_raw = raw
            await _send_import_prompt()
            state.import_timeout_task = asyncio.create_task(_import_timeout())
            try:
                await message.channel.send(IMPORT_PROMPT)
            except Exception:
                pass
        return

    if is_start_command and state.import_ready:
        await _run_pending_start()
        return

    if cmd == 'fstart' or cmd.startswith('fstart '):
        if getattr(state, 'aq_running', False):
            try:
                await message.delete()
            except Exception:
                pass
            print('[AQ] Ignored -start while AutoQuest is active; use -stop first')
            return
        await cmd_start.handle(message, raw)

    elif cmd == 'stop':
        await cmd_stop.handle(message)

    elif cmd == 'farm battle':
        await cmd_farm.handle_battle(message)

    elif cmd == 'farm daily':
        await cmd_farm.handle_daily(message)

    elif cmd == 'farm hb' or cmd == 'farm huntbot':
        await cmd_farm.handle_huntbot(message)

    elif cmd == 'farm gem':
        await cmd_gem.handle(message)

    elif cmd == 'autoquest' or cmd.startswith('autoquest ') \
      or cmd == 'aq' or cmd.startswith('aq '):
        await cmd_aq.handle(message, raw)

    elif cmd.startswith('autolb ') or cmd == 'autolb' \
      or cmd.startswith('autolootbox ') or cmd == 'autolootbox':
        await cmd_lb.handle(message, raw)

    elif cmd == 'stats' or cmd == 'status':
        await cmd_stats.handle(message)

    elif cmd == 'help':
        await cmd_help.handle(message)

    elif cmd == 'say' or cmd.startswith('say '):
        # Only the configured controller can make the self-bot send arbitrary
        # text. The self-bot account itself cannot use this relay command.
        if not is_authorized_controller:
            return
        text = raw[3:].strip()
        if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
            text = text[1:-1].strip()
        if not text:
            return
        try:
            await message.delete()
        except Exception:
            pass
        await message.channel.send(text)

    elif cmd.startswith('speed'):
        await cmd_speed.handle(message, raw)

    elif cmd.startswith('notify ') or cmd.startswith('n '):
        parts = raw.split()
        if len(parts) < 2:
            return
        user_id_str = parts[1].strip().replace('<@', '').replace('>', '').replace('!', '')
        try:
            user_id = int(user_id_str)
        except ValueError:
            print(f'[OwO] Invalid user ID: {user_id_str}')
            try:
                await message.delete()
            except Exception:
                pass
            return

        member = None
        if message.guild:
            member = message.guild.get_member(user_id)
            if member is None:
                try:
                    member = await message.guild.fetch_member(user_id)
                except Exception:
                    member = None

        if message.guild and member is None:
            print(f'[OwO] User {user_id} not found in server — pingID not saved')
            try:
                await message.delete()
            except Exception:
                pass
            return

        with open('stats.json', 'r') as f:
            cfg = json.load(f)
        cfg['pingID'] = str(user_id)
        with open('stats.json', 'w') as f:
            json.dump(cfg, f, indent=2)
        print(f'[OwO] pingID set → {user_id} ({member.name if member else "unknown"})')
        try:
            await message.delete()
        except Exception:
            pass


# ── Run ───────────────────────────────────────────────────────
OWO_TOKEN = os.environ.get('token', '').strip()
if not OWO_TOKEN:
    raise RuntimeError('OWO_TOKEN secret is not configured')
client.run(OWO_TOKEN)