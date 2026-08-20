# ── Shared mutable state ─────────────────────────────────────
# All command modules import this file to read/write shared state.
# Never import command modules here — that causes circular imports.

# Hunt loop
loop_running = False
loop_task    = None
loop_channel = None

# Daily loop
daily_running = False
daily_task    = None
daily_channel = None

# Speed — hunt delay range (seconds)
# slow       : 28.0  – 34.75
# efficiency : 21.0  – 24.85  (default)
# fast       : 19.85 – 20.35
hunt_min = 21.0
hunt_max = 24.85

# Hunt limit / cycle
hunt_limit        = 0      # 0 = infinite
hunt_count        = 0      # hunts done this cycle
hunt_sell         = False  # send "owo sell all" when limit reached
hunt_rest_minutes = 15     # minutes to rest between cycles (min 10)

# Gem
gem_enabled              = False
gem_inventory_fetched    = False  # True once owo inventory sent this session
waiting_for_inventory    = False  # True while awaiting owo inventory response
last_hunt_time           = 0.0    # monotonic time of last "owo hunt" send (NOT battle)
gem_post_inventory_delay = False  # True right after inventory saved — sleep 3s before use
gem_pending_use          = []     # IDs reserved but not committed until OwO accepts them
gem_retry_next_hunt      = False  # Cooldown happened; retry on the next hunt response

# LootBox auto-loop
lb_running   = False
lb_task      = None
lb_channel   = None
lb_amount    = 0     # number user set (3–250)
lb_box_count = -1    # current box count from inventory; -1 = not yet known
lb_waiting_inv = False  # True while awaiting owo inventory for box count

# AutoQuest
aq_running          = False
aq_channel          = None
aq_mode             = None
aq_daily_current    = 0
aq_daily_target     = 0
aq_daily_waiting    = False
aq_daily_task       = None
aq_vote_current     = 0
aq_vote_target      = 0
aq_cookie_current   = 0
aq_cookie_target    = 0
aq_cookie_next_at   = None
aq_cookie_task      = None
aq_lootbox_current  = 0
aq_lootbox_target   = 0
aq_lootbox_active   = False
aq_hunt_owned       = False
aq_hunt_task        = None
aq_weapon_current   = 0
aq_weapon_target    = 0
aq_battle_active    = False
aq_battle_task      = None
aq_next_send_at     = 0.0     # monotonic deadline for the next AutoQuest command

# discord.Client instance — set by main.py after creation
client = None

# Runtime data import gate and owner backups
import_ready = False
waiting_for_import = False
default_start_allowed = False
start_config_applied = False
start_waiting = False
pending_start_message = None
pending_start_raw = ''
backup_task = None
import_timeout_task = None
