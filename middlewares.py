import logging
from datetime import datetime
import database as db
import cache

logger = logging.getLogger(__name__)

def check_maintenance(user_id: int) -> tuple:
    is_maintenance = db.get_setting('maintenance_mode', '0') == '1'
    if not is_maintenance:
        return False, None
    import config
    if user_id in config.ADMIN_IDS:
        return False, None
    msg = db.get_setting('maintenance_msg', '🛠️ Bot is under maintenance. Please try again later.')
    return True, msg

def check_banned(user_id: int) -> tuple:
    user = db.get_user(user_id)
    if user and user['is_banned']:
        ban_msg = db.get_setting('ban_message', '🚫 You have been banned from using this bot.')
        return True, ban_msg
    return False, None

def check_blocked(user_id: int) -> tuple:
    user = db.get_user(user_id)
    if not user:
        return False, None
    if user['block_until']:
        try:
            block_dt = datetime.fromisoformat(user['block_until'])
            if datetime.now() < block_dt:
                remaining = int((block_dt - datetime.now()).total_seconds())
                mins = remaining // 60
                secs = remaining % 60
                return True, f"⏳ Captcha blocked for {mins}m {secs}s"
            else:
                db.update_user(user_id, block_until=None, captcha_fails=0)
        except Exception:
            pass
    return False, None

def update_last_active(user_id: int):
    try:
        db.get_conn().execute("UPDATE users SET last_active=datetime('now') WHERE user_id=?", (user_id,))
        db.get_conn().commit()
    except Exception as e:
        logger.warning(f'update_last_active error: {e}')

def gate(bot, message_or_call, require_registered: bool = True) -> tuple:
    if hasattr(message_or_call, 'from_user'):
        user = message_or_call.from_user
    else:
        user = message_or_call
    user_id = user.id
    in_maintenance, maint_msg = check_maintenance(user_id)
    if in_maintenance:
        return False, maint_msg
    is_banned, ban_msg = check_banned(user_id)
    if is_banned:
        return False, ban_msg
    is_blocked, block_msg = check_blocked(user_id)
    if is_blocked:
        return False, block_msg
    update_last_active(user_id)
    return True, None
