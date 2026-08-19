
import asyncio
import random
import json
import re
import sys
import os
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import state

_SUP = {'⁰':'0','¹':'1','²':'2','³':'3','⁴':'4','⁵':'5','⁶':'6','⁷':'7','⁸':'8','⁹':'9'}

def _sup_to_int(s):
    return int(''.join(_SUP.get(c, c) for c in s)) if s else 1

def _name_to_shape(emoji_name):
    n = emoji_name.lower()
    if any(x in n for x in ['cgem1','ugem1','rgem1','egem1','mgem1','lgem1','fgem1']):
        return 'gem'
    if any(x in n for x in ['cgem3','ugem3','rgem3','egem3','mgem3','lgem3','fgem3']):
        return 'orb'
    if any(x in n for x in ['cgem4','ugem4','rgem4','egem4','mgem4','lgem4','fgem4']):
        return 'heart'
    if any(x in n for x in ['cgem5','ugem5','rgem5','egem5','mgem5','lgem5','fgem5',
                            'cstar','ustar','rstar','estar','mstar','lstar','fstar']):
        return 'star'
    return None

def _get_ignored_ids():
    try:
        with open('stats.json', 'r') as f:
            cfg = json.load(f)
        return set(cfg.get('ignoredIds', []))
    except Exception:
        return set()


last_use_time = 0.0


def test92(message, client_user=None):
    content = message.content
    if client_user is None:
        client_user = getattr(message.guild, 'me', None) if getattr(message, 'guild', None) else None

    display_name = getattr(client_user, 'display_name', '') if client_user else ''
    username = getattr(client_user, 'name', '') if client_user else ''
    
    match_display = f"**🚫 | {display_name}**," in content if display_name else False
    match_user = f"**🚫 | {username}**," in content if username else False
    
    if match_display or match_user or "**🚫 |" in content:
        return True
    return False


async def handle(message):
    with open('stats.json', 'r') as f:
        cfg = json.load(f)
    current = cfg.get('gemEnabled', False)
    new_val = not current
    cfg['gemEnabled'] = new_val
    cfg.pop('sendinventory', None)
    
    with open('stats.json', 'w') as f:
        json.dump(cfg, f, indent=2)
    state.gem_enabled = new_val
    state.gem_inventory_fetched = False
    state.waiting_for_inventory = False

    # Turning gems on while the hunt loop is already running must refresh
    # inventory immediately, before the next hunt can spend anything.
    if new_val and state.loop_running and state.loop_channel:
        state.gem_inventory_fetched = True
        state.waiting_for_inventory = True
        try:
            await state.loop_channel.send('owo inventory')
            print('[Gem] Gem enabled during loop — inventory requested immediately')
        except Exception as e:
            state.waiting_for_inventory = False
            print(f'[Gem] Inventory request failed: {e}')

    try:
        await message.delete()
    except Exception:
        pass


def detect_missing_shapes(full_text):
    text_lower = full_text.lower()
    
    try:
        with open('stats.json', 'r') as f:
            cfg = json.load(f)
        state.gem_enabled = cfg.get('gemEnabled', True)
        if not state.gem_enabled:
            return []
    except Exception:
        pass

    active_gems = re.findall(r'<a?:\w+:(\d+)>(?:`\[\d+/\d+\]`|\s*`\d+/\d+`)', full_text)
    if ("empowered by" in text_lower and len(active_gems) >= 3):
        return []

    try:
        with open('stats.json', 'r') as f:
            cfg = json.load(f)
        shape_emojis = cfg.get('gemShapeEmojis', {})
        
        found_emojis = re.findall(
            r'<a?:(\w+):(\d+)>(?:\s*`\[(\d+)/(\d+)\]`)?',
            full_text
        )
        
        active_shapes = set()
        for emoji_name, emoji_id, current_amount, max_amount in found_emojis:
            # An emoji with [0/525] is not an active buff anymore.
            if current_amount and int(current_amount) <= 0:
                continue
            shape = _name_to_shape(emoji_name)
            if shape:
                active_shapes.add(shape)
            for s, ids in shape_emojis.items():
                if str(emoji_id) in ids:
                    active_shapes.add(s)

        # OwO's hunt buffs use these three gem shapes. Stars and other
        # inventory items are not hunt gems and must never be consumed.
        missing = [shape for shape in ['gem', 'orb', 'heart'] if shape not in active_shapes]
        return missing
    except Exception as e:
        print(f'[Gem] Detection error: {e}')
        return []


def _pick_best_ids(inventory, needed_shapes):
    selected = []
    ignored = _get_ignored_ids()
    
    for shape in needed_shapes:
        if shape not in inventory:
            continue
            
        available_slots = [
            slot for slot in inventory[shape] 
            if slot.get('count', 0) >= 1 and slot.get('id') not in ignored
        ]
        
        if available_slots:
            available_slots.sort(key=lambda x: x['id'], reverse=True)
            best_slot = available_slots[0]
            selected.append(best_slot['id'])

    return selected, inventory


async def use_missing_gems_batch(channel, missing_shapes):
    global last_use_time
    now = datetime.now().timestamp()
    if now - last_use_time < 8:
        return

    if not missing_shapes:
        return

    # Do not issue another command while the previous one is awaiting an
    # OwO response. A cooldown response will clear this reservation and let
    # the next hunt retry it.
    if state.gem_pending_use:
        print('[Gem] Use already pending — waiting for OwO response')
        return

    try:
        with open('stats.json', 'r') as f:
            cfg = json.load(f)
        inventory = cfg.get('gemInventory', {'gem': [], 'orb': [], 'heart': []})
    except Exception as e:
        print(f'[Gem] Inventory load error: {e}')
        return

    ids_to_use, inventory = _pick_best_ids(inventory, missing_shapes)

    if not ids_to_use:
        return

    await asyncio.sleep(random.uniform(1.8, 3.0))
    cmd = 'owo use ' + ' '.join(map(str, ids_to_use))
    await channel.send(cmd)
    # Reserve only. Counts are committed after a non-cooldown OwO response.
    state.gem_pending_use = ids_to_use
    last_use_time = datetime.now().timestamp()
    print(f"[Gem] Sent refill command: {cmd}")


def parse_inventory(full_text):
    result = {'gem': [], 'orb': [], 'heart': []}
    ignored = _get_ignored_ids()
    seen_ids = set()

    pat_emoji = re.compile(
        r'`(\d+)`\s*<a?:(\w+):(\d+)>\s*([⁰¹²³⁴⁵⁶⁷⁸⁹]*)?',
        re.IGNORECASE
    )
    for m in pat_emoji.finditer(full_text):
        try:
            item_id = int(m.group(1))
            if item_id in ignored or item_id in seen_ids:
                continue
            emoji_name = m.group(2)
            count = _sup_to_int(m.group(4) or '1')
            shape = _name_to_shape(emoji_name)
            if shape and count > 0:
                result[shape].append({'id': item_id, 'count': count})
                seen_ids.add(item_id)
        except Exception:
            continue

    pat_plain = re.compile(
        r'`?(\d{2,3})([a-zA-Z][a-zA-Z0-9]*)([⁰¹²³⁴⁵⁶⁷⁸⁹]*)`?',
        re.IGNORECASE
    )
    for m in pat_plain.finditer(full_text):
        try:
            item_id = int(m.group(1))
            if item_id in ignored or item_id in seen_ids:
                continue
            name = m.group(2)
            count = _sup_to_int(m.group(3) or '1')
            shape = _name_to_shape(name)
            if shape and count > 0:
                result[shape].append({'id': item_id, 'count': count})
                seen_ids.add(item_id)
        except Exception:
            continue

    return result if any(result.values()) else {}


def save_inventory(parsed):
    try:
        ignored = _get_ignored_ids()
        with open('stats.json', 'r') as f:
            cfg = json.load(f)
        cfg.setdefault('gemInventory', {'gem': [], 'orb': [], 'heart': []})
        for shape in ['gem', 'orb', 'heart']:
            cfg['gemInventory'].setdefault(shape, [])
            if parsed.get(shape):
                cfg['gemInventory'][shape] = [
                    s for s in parsed[shape]
                    if s.get('count', 0) > 0 and s.get('id') not in ignored
                ]
        cfg.pop('sendinventory', None)
        with open('stats.json', 'w') as f:
            json.dump(cfg, f, indent=2)
        print(f'[Gem] Inventory saved → '
              f'gem={len(cfg["gemInventory"]["gem"])} '
              f'orb={len(cfg["gemInventory"]["orb"])} '
              f'heart={len(cfg["gemInventory"]["heart"])}')
    except Exception as e:
        print(f'[Gem] Save error: {e}')


def handle_use_error(full_text, channel=None):
    if not full_text:
        return False
    text = full_text.lower() if isinstance(full_text, str) else str(full_text).lower()
    if 'already used' in text or 'does not exist' in text:
        print('[Gem] OwO reported "Already used or gem does not exist" – '
              'inventory will be refreshed on next -start')
        return True
    return False


def _self_names(client_user=None, guild=None):
    names = set()
    for obj in (client_user, getattr(guild, 'me', None)):
        if not obj:
            continue
        for attr in ('display_name', 'global_name', 'name', 'nick'):
            value = getattr(obj, attr, None)
            if value:
                names.add(str(value).casefold())
    return {name for name in names if name.strip()}


def is_own_owo_message(full_text, client_user=None, guild=None):
    """Require OwO's message to contain this account's displayed name."""
    names = _self_names(client_user, guild)
    return bool(names) and any(name in full_text.casefold() for name in names)


def is_self_slowdown(full_text, client_user=None, guild=None):
    text = full_text.casefold()
    if 'please slow down' not in text:
        return False
    return is_own_owo_message(full_text, client_user, guild)


def handle_slowdown():
    """Release the reservation without decrementing inventory."""
    global last_use_time
    if not state.gem_pending_use:
        return False
    print(f'[Gem] Self cooldown detected — keeping IDs unchanged; retrying next hunt: {state.gem_pending_use}')
    state.gem_pending_use = []
    state.gem_retry_next_hunt = True
    last_use_time = 0.0
    return True


def commit_pending_use():
    """Commit reserved IDs only after OwO did not reject the command."""
    pending = list(state.gem_pending_use)
    if not pending:
        return False
    try:
        with open('stats.json', 'r') as f:
            cfg = json.load(f)
        inventory = cfg.setdefault('gemInventory', {'gem': [], 'orb': [], 'heart': []})
        for item_id in pending:
            for shape in ('gem', 'orb', 'heart'):
                for slot in inventory.setdefault(shape, []):
                    if int(slot.get('id', -1)) == int(item_id) and slot.get('count', 0) > 0:
                        slot['count'] -= 1
                        break
                inventory[shape] = [slot for slot in inventory[shape] if slot.get('count', 0) > 0]
        with open('stats.json', 'w') as f:
            json.dump(cfg, f, indent=2)
        print(f'[Gem] Accepted by OwO — committed IDs: {pending}')
    except Exception as e:
        print(f'[Gem] Commit error: {e}')
    state.gem_pending_use = []
    state.gem_retry_next_hunt = False
    return True