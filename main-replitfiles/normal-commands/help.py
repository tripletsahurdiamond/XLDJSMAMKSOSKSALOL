import asyncio
import json
import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


# ── -help handler ─────────────────────────────────────────────
async def handle(message):
    with open('stats.json', 'r') as f:
        cfg = json.load(f)

    prefix = cfg['prefix']
    lines = [
        '⚡ Neon Hub BETA v0.8',
        '',
        '',
        f'Prefix: {prefix}',
        '### **Main**',
        '`start` → Starts The AutoBot',
        '`stop` → Stops The AutoBot',
        '`status/stats` → Shows Bot Status',
        '`speed` → Change speed mode (slow/efficiently/fast)',
        '`autoquest/aq` → Run daily, cookie, lootbox, and crate quest automation',
        '`autoquest stop lootbox|battle` → Stop one AutoQuest objective',
        '',
        '### **Features**',
        '⚠️ Ban Bypass V0.85 [WIP]',
        '🚨 Auto Detects OwO Warnings',
        '✂️ Auto Cut After 1 Warning',
        '💎 Auto Use Gems',
#'📊 Zoo Value Tracking & Profit Calculator',
        '🎁 Auto Daily',
        '🛡️ Smart Dynamic Auto Sleep',
        '💡 Pings the main account, and make sure to solve it by yourself',
#'🔒 Fast And Secure',
#'⚡ Advanced Auto Sleep',
#'🔄 Auto HuntBot Integration with Auto Solver',

'Made by 𝑵𝒊𝒏𝒋𝒂?!! ⧓₊ | Solo Developer 🌟'
    ]

    try:
        await message.delete()
    except Exception:
        pass
    notif = await message.channel.send('\n'.join(lines))
    await asyncio.sleep(20)
    try:
        await notif.delete()
    except Exception:
        pass
