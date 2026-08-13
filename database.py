import sqlite3
import threading
import logging
from config import DB_PATH

logger = logging.getLogger(__name__)
_local = threading.local()

def get_conn() -> sqlite3.Connection:
    if not hasattr(_local, 'conn') or _local.conn is None:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('PRAGMA synchronous=NORMAL')
        conn.execute('PRAGMA cache_size=10000')
        conn.row_factory = sqlite3.Row
        _local.conn = conn
    return _local.conn

def init_db():
    conn = get_conn()
    c = conn.cursor()
    c.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            full_name TEXT,
            balance REAL DEFAULT 0,
            total_spent REAL DEFAULT 0,
            total_orders INTEGER DEFAULT 0,
            completed_orders INTEGER DEFAULT 0,
            cancelled_orders INTEGER DEFAULT 0,
            ref_count INTEGER DEFAULT 0,
            referred_by INTEGER,
            level TEXT DEFAULT 'Bronze',
            is_banned INTEGER DEFAULT 0,
            is_vip INTEGER DEFAULT 0,
            join_date TEXT DEFAULT (datetime('now')),
            last_active TEXT DEFAULT (datetime('now')),
            captcha_fails INTEGER DEFAULT 0,
            block_until TEXT,
            spin_last_used TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_users_id ON users(user_id);

        CREATE TABLE IF NOT EXISTS orders (
            order_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            platform TEXT,
            service_name TEXT,
            api_service_id TEXT,
            link TEXT,
            quantity INTEGER,
            cost REAL,
            api_order_id TEXT,
            status TEXT DEFAULT 'Pending',
            start_count INTEGER DEFAULT 0,
            remains INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now')),
            updated_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY(user_id) REFERENCES users(user_id)
        );
        CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id);
        CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
        CREATE INDEX IF NOT EXISTS idx_orders_date ON orders(created_at);

        CREATE TABLE IF NOT EXISTS services (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            platform TEXT,
            name TEXT,
            api_service_id TEXT,
            price_per_unit REAL DEFAULT 0,
            min_qty INTEGER DEFAULT 100,
            max_qty INTEGER DEFAULT 10000,
            speed TEXT DEFAULT 'Fast',
            quality TEXT DEFAULT 'High',
            description TEXT DEFAULT '',
            is_enabled INTEGER DEFAULT 1,
            display_order INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS platforms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE,
            emoji TEXT DEFAULT '🌐',
            is_enabled INTEGER DEFAULT 1,
            display_order INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            type TEXT,
            amount REAL,
            description TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_tx_user ON transactions(user_id);

        CREATE TABLE IF NOT EXISTS referrals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            referrer_id INTEGER,
            referred_id INTEGER,
            level INTEGER DEFAULT 1,
            bonus_amount REAL DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS gift_codes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE,
            amount REAL,
            max_uses INTEGER DEFAULT 1,
            used_count INTEGER DEFAULT 0,
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT (datetime('now')),
            expires_at TEXT
        );

        CREATE TABLE IF NOT EXISTS code_redemptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code_id INTEGER,
            user_id INTEGER,
            redeemed_at TEXT DEFAULT (datetime('now')),
            UNIQUE(code_id, user_id)
        );

        CREATE TABLE IF NOT EXISTS bot_settings (
            key TEXT PRIMARY KEY,
            value TEXT,
            updated_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS broadcast_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message TEXT,
            sent_count INTEGER DEFAULT 0,
            fail_count INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS admin_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER,
            action TEXT,
            target TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS balance_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount REAL,
            screenshot TEXT,
            status TEXT DEFAULT 'pending',
            created_at TEXT DEFAULT (datetime('now')),
            reviewed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS force_join_channels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel_id TEXT,
            channel_name TEXT,
            is_enabled INTEGER DEFAULT 1
        );
    ''')
    # Add force_join_verified column if it doesn't exist (safe migration)
    try:
        conn.execute('ALTER TABLE users ADD COLUMN force_join_verified INTEGER DEFAULT 0')
        conn.commit()
    except Exception:
        pass
    conn.commit()
    _seed_defaults()

def _seed_defaults():
    defaults = {
        'welcome_bonus': '50',
        'referral_l1': '100',
        'referral_l2': '25',
        'referral_l3': '10',
        'referee_bonus': '0',
        'min_transfer': '100',
        'transfer_fee_pct': '2',
        'spin_enabled': '1',
        'spin_cooldown_hours': '24',
        'spin_prizes': '10:40,25:30,50:15,100:10,500:4,0:1',
        'captcha_enabled': '1',
        'max_captcha_fails': '3',
        'captcha_block_minutes': '10',
        'force_join_enabled': '0',
        'rate_limit_orders': '5',
        'maintenance_mode': '0',
        'maintenance_msg': 'Bot is under maintenance. Please try again later.',
        'support_link': 'https://t.me/support',
        'developer_link': 'https://t.me/developer',
        'channel_link': 'https://t.me/channel',
        'welcome_msg': 'Welcome to ⚡ NEXUS SMM!',
        'help_text': 'Contact support for help.',
        'leaderboard_reset_day': '1',
        'leaderboard_prize_1': '500',
        'leaderboard_prize_2': '250',
        'leaderboard_prize_3': '100',
        'notify_new_user': '0',
        'smm_api_url': '',
        'smm_api_key': '',
        'force_join_penalty_points': '100',
        'force_join_leave_check': '1',
    }
    conn = get_conn()
    for key, val in defaults.items():
        conn.execute('INSERT OR IGNORE INTO bot_settings(key,value) VALUES(?,?)', (key, val))
    platforms_default = [
        ('Telegram', '📱'), ('YouTube', '▶️'), ('Instagram', '📸'),
        ('TikTok', '🎵'), ('Twitter', '🐦'), ('Facebook', '📘'),
        ('Discord', '💬'), ('Spotify', '🎧'),
    ]
    for i, (name, emoji) in enumerate(platforms_default):
        conn.execute('INSERT OR IGNORE INTO platforms(name,emoji,display_order) VALUES(?,?,?)', (name, emoji, i))
    conn.commit()

def get_setting(key: str, default: str = '') -> str:
    conn = get_conn()
    row = conn.execute('SELECT value FROM bot_settings WHERE key=?', (key,)).fetchone()
    return row[0] if row else default

def set_setting(key: str, value: str):
    conn = get_conn()
    conn.execute('INSERT OR REPLACE INTO bot_settings(key,value,updated_at) VALUES(?,?,datetime("now"))', (key, value))
    conn.commit()

def get_user(user_id: int) -> sqlite3.Row:
    return get_conn().execute('SELECT * FROM users WHERE user_id=?', (user_id,)).fetchone()

def create_user(user_id: int, username: str, full_name: str, referred_by: int = None) -> bool:
    try:
        conn = get_conn()
        bonus = float(get_setting('welcome_bonus', '50'))
        conn.execute('''INSERT OR IGNORE INTO users(user_id,username,full_name,balance,referred_by)
                        VALUES(?,?,?,?,?)''', (user_id, username, full_name, bonus, referred_by))
        if conn.execute('SELECT changes()').fetchone()[0] > 0:
            conn.execute('INSERT INTO transactions(user_id,type,amount,description) VALUES(?,?,?,?)',
                         (user_id, 'bonus', bonus, 'Welcome bonus'))
            conn.commit()
            return True
        conn.commit()
        return False
    except Exception as e:
        logger.error(f'create_user error: {e}')
        return False

def update_user(user_id: int, **kwargs):
    if not kwargs:
        return
    conn = get_conn()
    sets = ', '.join(f'{k}=?' for k in kwargs)
    vals = list(kwargs.values()) + [user_id]
    conn.execute(f'UPDATE users SET {sets} WHERE user_id=?', vals)
    conn.commit()

def add_balance(user_id: int, amount: float, desc: str, tx_type: str = 'credit'):
    conn = get_conn()
    conn.execute('UPDATE users SET balance=balance+? WHERE user_id=?', (amount, user_id))
    conn.execute('INSERT INTO transactions(user_id,type,amount,description) VALUES(?,?,?,?)',
                 (user_id, tx_type, amount, desc))
    conn.commit()

def deduct_balance(user_id: int, amount: float, desc: str) -> bool:
    conn = get_conn()
    row = conn.execute('SELECT balance FROM users WHERE user_id=?', (user_id,)).fetchone()
    if not row or row[0] < amount:
        return False
    conn.execute('UPDATE users SET balance=balance-?, total_spent=total_spent+? WHERE user_id=?',
                 (amount, amount, user_id))
    conn.execute('INSERT INTO transactions(user_id,type,amount,description) VALUES(?,?,?,?)',
                 (user_id, 'debit', amount, desc))
    conn.commit()
    return True

def create_order(user_id: int, platform: str, service_name: str, api_service_id: str,
                 link: str, quantity: int, cost: float) -> int:
    conn = get_conn()
    cur = conn.execute('''INSERT INTO orders(user_id,platform,service_name,api_service_id,link,quantity,cost)
                          VALUES(?,?,?,?,?,?,?)''',
                       (user_id, platform, service_name, api_service_id, link, quantity, cost))
    conn.execute('UPDATE users SET total_orders=total_orders+1 WHERE user_id=?', (user_id,))
    conn.commit()
    return cur.lastrowid

def get_order(order_id: int) -> sqlite3.Row:
    return get_conn().execute('SELECT * FROM orders WHERE order_id=?', (order_id,)).fetchone()

def update_order(order_id: int, **kwargs):
    if not kwargs:
        return
    conn = get_conn()
    kwargs['updated_at'] = 'datetime("now")'
    sets = ', '.join(f'{k}=?' if v != 'datetime("now")' else f'{k}=datetime("now")' for k, v in kwargs.items())
    vals = [v for v in kwargs.values() if v != 'datetime("now")']
    vals.append(order_id)
    conn.execute(f'UPDATE orders SET {sets} WHERE order_id=?', vals)
    conn.commit()

def get_orders(user_id: int = None, status: str = None, page: int = 1, per_page: int = 10) -> tuple:
    conn = get_conn()
    wheres, params = [], []
    if user_id:
        wheres.append('user_id=?'); params.append(user_id)
    if status:
        wheres.append('status=?'); params.append(status)
    where = 'WHERE ' + ' AND '.join(wheres) if wheres else ''
    total = conn.execute(f'SELECT COUNT(*) FROM orders {where}', params).fetchone()[0]
    offset = (page - 1) * per_page
    rows = conn.execute(f'SELECT * FROM orders {where} ORDER BY created_at DESC LIMIT ? OFFSET ?',
                        params + [per_page, offset]).fetchall()
    return rows, total

def get_services(platform: str = None, enabled_only: bool = True) -> list:
    conn = get_conn()
    wheres, params = [], []
    if platform:
        wheres.append('platform=?'); params.append(platform)
    if enabled_only:
        wheres.append('is_enabled=1')
    where = 'WHERE ' + ' AND '.join(wheres) if wheres else ''
    return conn.execute(f'SELECT * FROM services {where} ORDER BY display_order', params).fetchall()

def get_service(service_id: int) -> sqlite3.Row:
    return get_conn().execute('SELECT * FROM services WHERE id=?', (service_id,)).fetchone()

def get_platforms(enabled_only: bool = True) -> list:
    conn = get_conn()
    where = 'WHERE is_enabled=1' if enabled_only else ''
    return conn.execute(f'SELECT * FROM platforms {where} ORDER BY display_order').fetchall()

def get_users(filter_type: str = 'all', page: int = 1, per_page: int = 10) -> tuple:
    conn = get_conn()
    filters = {
        'all': '', 'today': "WHERE date(join_date)=date('now')",
        'active': "WHERE last_active >= datetime('now','-1 day')",
        'banned': 'WHERE is_banned=1', 'vip': 'WHERE is_vip=1',
    }
    where = filters.get(filter_type, '')
    total = conn.execute(f'SELECT COUNT(*) FROM users {where}').fetchone()[0]
    offset = (page - 1) * per_page
    rows = conn.execute(f'SELECT * FROM users {where} ORDER BY join_date DESC LIMIT ? OFFSET ?',
                        [per_page, offset]).fetchall()
    return rows, total

def search_user(query: str) -> sqlite3.Row:
    conn = get_conn()
    try:
        uid = int(query)
        row = conn.execute('SELECT * FROM users WHERE user_id=?', (uid,)).fetchone()
        if row:
            return row
    except ValueError:
        pass
    return conn.execute('SELECT * FROM users WHERE username LIKE ?', (f'%{query}%',)).fetchone()

def get_transactions(user_id: int, page: int = 1, per_page: int = 10) -> tuple:
    conn = get_conn()
    total = conn.execute('SELECT COUNT(*) FROM transactions WHERE user_id=?', (user_id,)).fetchone()[0]
    offset = (page - 1) * per_page
    rows = conn.execute('SELECT * FROM transactions WHERE user_id=? ORDER BY created_at DESC LIMIT ? OFFSET ?',
                        (user_id, per_page, offset)).fetchall()
    return rows, total

def get_leaderboard(by: str = 'ref_count', limit: int = 10) -> list:
    conn = get_conn()
    col = {'refs': 'ref_count', 'spend': 'total_spent', 'orders': 'total_orders'}.get(by, 'ref_count')
    return conn.execute(f'SELECT * FROM users ORDER BY {col} DESC LIMIT ?', (limit,)).fetchall()

def get_user_rank(user_id: int, by: str = 'ref_count') -> int:
    conn = get_conn()
    col = {'refs': 'ref_count', 'spend': 'total_spent', 'orders': 'total_orders'}.get(by, 'ref_count')
    row = conn.execute(f'SELECT COUNT(*)+1 FROM users WHERE {col} > (SELECT {col} FROM users WHERE user_id=?)', (user_id,)).fetchone()
    return row[0] if row else 0

def get_balance_requests(status: str = 'pending', page: int = 1, per_page: int = 10) -> tuple:
    conn = get_conn()
    total = conn.execute('SELECT COUNT(*) FROM balance_requests WHERE status=?', (status,)).fetchone()[0]
    offset = (page - 1) * per_page
    rows = conn.execute('SELECT * FROM balance_requests WHERE status=? ORDER BY created_at DESC LIMIT ? OFFSET ?',
                        (status, per_page, offset)).fetchall()
    return rows, total

def get_gift_codes(page: int = 1, per_page: int = 10) -> tuple:
    conn = get_conn()
    total = conn.execute('SELECT COUNT(*) FROM gift_codes').fetchone()[0]
    offset = (page - 1) * per_page
    rows = conn.execute('SELECT * FROM gift_codes ORDER BY created_at DESC LIMIT ? OFFSET ?',
                        (per_page, offset)).fetchall()
    return rows, total

def get_stats() -> dict:
    conn = get_conn()
    stats = {}
    stats['total_users'] = conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]
    stats['today_users'] = conn.execute("SELECT COUNT(*) FROM users WHERE date(join_date)=date('now')").fetchone()[0]
    stats['active_24h'] = conn.execute("SELECT COUNT(*) FROM users WHERE last_active>=datetime('now','-1 day')").fetchone()[0]
    stats['total_orders'] = conn.execute('SELECT COUNT(*) FROM orders').fetchone()[0]
    stats['pending_orders'] = conn.execute("SELECT COUNT(*) FROM orders WHERE status='Pending'").fetchone()[0]
    stats['completed_orders'] = conn.execute("SELECT COUNT(*) FROM orders WHERE status='Completed'").fetchone()[0]
    stats['failed_orders'] = conn.execute("SELECT COUNT(*) FROM orders WHERE status IN ('Cancelled','Partial')").fetchone()[0]
    stats['total_zap_issued'] = conn.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE type IN ('bonus','credit','referral','spin','gift')").fetchone()[0]
    stats['total_zap_spent'] = conn.execute("SELECT COALESCE(SUM(total_spent),0) FROM users").fetchone()[0]
    stats['pending_requests'] = conn.execute("SELECT COUNT(*) FROM balance_requests WHERE status='pending'").fetchone()[0]
    return stats

def log_admin_action(admin_id: int, action: str, target: str = ''):
    conn = get_conn()
    conn.execute('INSERT INTO admin_logs(admin_id,action,target) VALUES(?,?,?)', (admin_id, action, target))
    conn.commit()

def get_admin_logs(page: int = 1, per_page: int = 10) -> tuple:
    conn = get_conn()
    total = conn.execute('SELECT COUNT(*) FROM admin_logs').fetchone()[0]
    offset = (page - 1) * per_page
    rows = conn.execute('SELECT * FROM admin_logs ORDER BY created_at DESC LIMIT ? OFFSET ?',
                        (per_page, offset)).fetchall()
    return rows, total

def get_force_channels() -> list:
    return get_conn().execute('SELECT * FROM force_join_channels WHERE is_enabled=1').fetchall()

def get_all_force_channels() -> list:
    return get_conn().execute('SELECT * FROM force_join_channels').fetchall()

def get_verified_force_join_users() -> list:
    return get_conn().execute(
        'SELECT user_id FROM users WHERE force_join_verified=1 AND is_banned=0'
    ).fetchall()

def mark_force_join_verified(user_id: int):
    conn = get_conn()
    conn.execute('UPDATE users SET force_join_verified=1 WHERE user_id=?', (user_id,))
    conn.commit()

def apply_force_join_penalty(user_id: int, points: float):
    conn = get_conn()
    if points > 0:
        conn.execute('UPDATE users SET balance=MAX(0, balance-?) WHERE user_id=?', (points, user_id))
        conn.execute('INSERT INTO transactions(user_id,type,amount,description) VALUES(?,?,?,?)',
                     (user_id, 'penalty', -points, 'Force-join channel leave penalty'))
    conn.execute('UPDATE users SET is_banned=1 WHERE user_id=?', (user_id,))
    conn.commit()

def compute_level(total_orders: int) -> str:
    if total_orders >= 501:
        return 'Legend'
    elif total_orders >= 101:
        return 'Diamond'
    elif total_orders >= 51:
        return 'Gold'
    elif total_orders >= 11:
        return 'Silver'
    return 'Bronze'

def get_level_discount(level: str) -> float:
    discounts = {'Bronze': 0, 'Silver': 5, 'Gold': 10, 'Diamond': 15, 'Legend': 20}
    return discounts.get(level, 0)

def get_level_emoji(level: str) -> str:
    emojis = {'Bronze': '🥉', 'Silver': '🥈', 'Gold': '🥇', 'Diamond': '💎', 'Legend': '👑'}
    return emojis.get(level, '🥉')
