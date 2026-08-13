import time
import random
import threading
import hashlib
import logging
import sqlite3
from datetime import datetime
import database as db
import cache

logger = logging.getLogger(__name__)

_rate_lock = threading.Lock()
_rate_data: dict = {}

CAPTCHA_EMOJIS = ['🐶', '🐱', '🐭', '🐹', '🦊', '🐻', '🐼', '🐨', '🐯', '🦁',
                  '🐮', '🐷', '🐸', '🐙', '🦋', '🌸', '🌺', '🌻', '🎃', '⭐',
                  '🍕', '🎈', '🚀', '💎', '🌈']

def generate_captcha(user_id: int) -> tuple:
    correct = random.choice(CAPTCHA_EMOJIS)
    options = [correct]
    pool = [e for e in CAPTCHA_EMOJIS if e != correct]
    options += random.sample(pool, 4)
    random.shuffle(options)
    cache.set(f'captcha_{user_id}', correct, ttl=300)
    return correct, options

def verify_captcha(user_id: int, answer: str) -> bool:
    correct = cache.get(f'captcha_{user_id}')
    if correct is None:
        return False
    cache.delete(f'captcha_{user_id}')
    return answer == correct

def check_rate_limit(user_id: int, max_per_minute: int = 5) -> bool:
    now = time.time()
    with _rate_lock:
        if user_id not in _rate_data:
            _rate_data[user_id] = []
        _rate_data[user_id] = [t for t in _rate_data[user_id] if now - t < 60]
        if len(_rate_data[user_id]) >= max_per_minute:
            return False
        _rate_data[user_id].append(now)
        return True

def is_blocked(user: sqlite3.Row) -> tuple:
    if user is None:
        return False, None
    if user['block_until']:
        try:
            block_dt = datetime.fromisoformat(user['block_until'])
            if datetime.now() < block_dt:
                remaining = int((block_dt - datetime.now()).total_seconds())
                return True, remaining
            else:
                db.update_user(user['user_id'], block_until=None, captcha_fails=0)
        except Exception:
            pass
    return False, None

def apply_captcha_fail(user_id: int):
    user = db.get_user(user_id)
    if not user:
        return
    fails = user['captcha_fails'] + 1
    max_fails = int(db.get_setting('max_captcha_fails', '3'))
    block_mins = int(db.get_setting('captcha_block_minutes', '10'))
    if fails >= max_fails:
        from datetime import timedelta
        block_until = (datetime.now() + timedelta(minutes=block_mins)).isoformat()
        db.update_user(user_id, captcha_fails=fails, block_until=block_until)
    else:
        db.update_user(user_id, captcha_fails=fails)
    return fails

def hash_value(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()
