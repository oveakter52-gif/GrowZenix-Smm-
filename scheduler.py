import logging
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger
import api_handler
import database as db
import notifier
import cache
from fonts import sc

logger = logging.getLogger(__name__)
_scheduler: BackgroundScheduler = None
_bot = None

def start(bot=None):
    global _scheduler, _bot
    _bot = bot
    _scheduler = BackgroundScheduler()
    _scheduler.add_job(_sync_orders, IntervalTrigger(minutes=5), id='sync_orders', replace_existing=True)
    _scheduler.add_job(_update_leaderboard_cache, IntervalTrigger(hours=1), id='leaderboard_cache', replace_existing=True)
    _scheduler.add_job(_check_blocked_users, IntervalTrigger(minutes=10), id='check_blocked', replace_existing=True)
    _scheduler.add_job(_weekly_leaderboard_reset, CronTrigger(day_of_week='mon', hour=0, minute=0), id='weekly_reset', replace_existing=True)
    _scheduler.add_job(_check_force_join_leaves, IntervalTrigger(minutes=30), id='force_join_check', replace_existing=True)
    _scheduler.start()
    logger.info('Scheduler started')

def stop():
    if _scheduler:
        _scheduler.shutdown(wait=False)

def _sync_orders():
    try:
        api_handler.sync_orders()
        _check_order_notifications()
    except Exception as e:
        logger.error(f'sync_orders error: {e}')

def _check_order_notifications():
    try:
        conn = db.get_conn()
        recently_updated = conn.execute(
            "SELECT * FROM orders WHERE updated_at >= datetime('now','-6 minutes') AND updated_at != created_at"
        ).fetchall()
        for order in recently_updated:
            uid = order['user_id']
            oid = order['order_id']
            if order['status'] == 'Completed':
                notifier.notify_order_completed(uid, oid, order['service_name'])
            elif order['status'] == 'Cancelled':
                notifier.notify_order_failed(uid, oid, order['service_name'], order['cost'])
    except Exception as e:
        logger.error(f'check_order_notifications error: {e}')

def _update_leaderboard_cache():
    try:
        for by in ['refs', 'spend', 'orders']:
            rows = db.get_leaderboard(by=by, limit=10)
            cache.set(f'leaderboard_{by}', rows, ttl=3700)
    except Exception as e:
        logger.error(f'leaderboard cache error: {e}')

def _check_blocked_users():
    try:
        from datetime import datetime
        conn = db.get_conn()
        conn.execute("UPDATE users SET block_until=NULL, captcha_fails=0 WHERE block_until IS NOT NULL AND block_until <= datetime('now')")
        conn.commit()
    except Exception as e:
        logger.error(f'check_blocked error: {e}')

def _weekly_leaderboard_reset():
    try:
        prizes = {
            1: float(db.get_setting('leaderboard_prize_1', '500')),
            2: float(db.get_setting('leaderboard_prize_2', '250')),
            3: float(db.get_setting('leaderboard_prize_3', '100')),
        }
        for rank, prize in prizes.items():
            rows = db.get_leaderboard('spend', limit=rank)
            if len(rows) >= rank:
                user = rows[rank - 1]
                db.add_balance(user['user_id'], prize, f'Leaderboard rank #{rank} weekly prize', 'prize')
                notifier.notify_leaderboard_prize(user['user_id'], rank, prize)
        logger.info('Weekly leaderboard reset done')
    except Exception as e:
        logger.error(f'weekly reset error: {e}')

def _check_force_join_leaves():
    try:
        if not _bot:
            return
        if db.get_setting('force_join_enabled', '0') != '1':
            return
        if db.get_setting('force_join_leave_check', '1') != '1':
            return
        channels = db.get_force_channels()
        if not channels:
            return
        penalty = float(db.get_setting('force_join_penalty_points', '100'))
        users = db.get_verified_force_join_users()
        for user_row in users:
            uid = user_row['user_id']
            left_channels = []
            for ch in channels:
                try:
                    member = _bot.get_chat_member(ch['channel_id'], uid)
                    if member.status in ('left', 'kicked'):
                        left_channels.append(ch)
                except Exception:
                    pass
            if not left_channels:
                continue
            db.apply_force_join_penalty(uid, penalty)
            for ch in left_channels:
                try:
                    _bot.ban_chat_member(ch['channel_id'], uid)
                except Exception:
                    pass
            ch_names = ', '.join(f"@{ch['channel_id'].lstrip('@')}" for ch in left_channels)
            try:
                _bot.send_message(
                    uid,
                    f"🚫 {sc('You left')} {ch_names}.\n\n"
                    f"⛔ {sc('Your account has been blocked.')}\n"
                    f"💸 {sc('Penalty:')} {penalty} Z {sc('points deducted.')}\n\n"
                    f"⚠️ {sc('You have also been banned from the channel.')}"
                )
            except Exception:
                pass
            logger.info(f'Force-join penalty applied to user {uid} for leaving {ch_names}')
    except Exception as e:
        logger.error(f'check_force_join_leaves error: {e}')

def schedule_broadcast(func, run_date):
    if _scheduler:
        _scheduler.add_job(func, 'date', run_date=run_date)
