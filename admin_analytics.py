import logging
import telebot
import database as db
import keyboards as kb
import config

logger = logging.getLogger(__name__)

def register_handlers(bot: telebot.TeleBot):

    def is_admin(uid): return uid in config.ADMIN_IDS

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_ana_users')
    def cb_ana_users(call):
        try:
            if not is_admin(call.from_user.id): return
            conn = db.get_conn()
            total = conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]
            today = conn.execute("SELECT COUNT(*) FROM users WHERE date(join_date)=date('now')").fetchone()[0]
            week = conn.execute("SELECT COUNT(*) FROM users WHERE join_date>=datetime('now','-7 days')").fetchone()[0]
            month = conn.execute("SELECT COUNT(*) FROM users WHERE join_date>=datetime('now','-30 days')").fetchone()[0]
            active_24h = conn.execute("SELECT COUNT(*) FROM users WHERE last_active>=datetime('now','-1 day')").fetchone()[0]
            vip = conn.execute('SELECT COUNT(*) FROM users WHERE is_vip=1').fetchone()[0]
            banned = conn.execute('SELECT COUNT(*) FROM users WHERE is_banned=1').fetchone()[0]
            bronze = conn.execute("SELECT COUNT(*) FROM users WHERE level='Bronze'").fetchone()[0]
            silver = conn.execute("SELECT COUNT(*) FROM users WHERE level='Silver'").fetchone()[0]
            gold = conn.execute("SELECT COUNT(*) FROM users WHERE level='Gold'").fetchone()[0]
            diamond = conn.execute("SELECT COUNT(*) FROM users WHERE level='Diamond'").fetchone()[0]
            legend = conn.execute("SELECT COUNT(*) FROM users WHERE level='Legend'").fetchone()[0]
            text = (f"👥 User Growth Analytics\n\n"
                    f"Total: {total:,}\nToday: +{today}\nThis Week: +{week}\nThis Month: +{month}\n\n"
                    f"Active 24h: {active_24h}\nVIP: {vip}\nBanned: {banned}\n\n"
                    f"Levels:\n🥉 Bronze: {bronze} | 🥈 Silver: {silver}\n🥇 Gold: {gold} | 💎 Diamond: {diamond} | 👑 Legend: {legend}")
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, text)
        except Exception as e:
            logger.error(f'cb_ana_users error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_ana_orders')
    def cb_ana_orders(call):
        try:
            if not is_admin(call.from_user.id): return
            conn = db.get_conn()
            total = conn.execute('SELECT COUNT(*) FROM orders').fetchone()[0]
            today = conn.execute("SELECT COUNT(*) FROM orders WHERE date(created_at)=date('now')").fetchone()[0]
            week = conn.execute("SELECT COUNT(*) FROM orders WHERE created_at>=datetime('now','-7 days')").fetchone()[0]
            pending = conn.execute("SELECT COUNT(*) FROM orders WHERE status='Pending'").fetchone()[0]
            inprogress = conn.execute("SELECT COUNT(*) FROM orders WHERE status='In progress'").fetchone()[0]
            completed = conn.execute("SELECT COUNT(*) FROM orders WHERE status='Completed'").fetchone()[0]
            cancelled = conn.execute("SELECT COUNT(*) FROM orders WHERE status='Cancelled'").fetchone()[0]
            partial = conn.execute("SELECT COUNT(*) FROM orders WHERE status='Partial'").fetchone()[0]
            platforms = conn.execute("SELECT platform, COUNT(*) as cnt FROM orders GROUP BY platform ORDER BY cnt DESC LIMIT 5").fetchall()
            plat_lines = '\n'.join(f"  {p['platform']}: {p['cnt']}" for p in platforms)
            text = (f"📦 Order Statistics\n\n"
                    f"Total: {total:,}\nToday: {today}\nThis Week: {week}\n\n"
                    f"🟡 Pending: {pending}\n🔵 In Progress: {inprogress}\n✅ Completed: {completed}\n❌ Cancelled: {cancelled}\n🟠 Partial: {partial}\n\n"
                    f"Top Platforms:\n{plat_lines}")
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, text)
        except Exception as e:
            logger.error(f'cb_ana_orders error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_ana_revenue')
    def cb_ana_revenue(call):
        try:
            if not is_admin(call.from_user.id): return
            conn = db.get_conn()
            total_revenue = conn.execute("SELECT COALESCE(SUM(total_spent),0) FROM users").fetchone()[0]
            today_revenue = conn.execute("SELECT COALESCE(SUM(cost),0) FROM orders WHERE date(created_at)=date('now') AND status!='Cancelled'").fetchone()[0]
            week_revenue = conn.execute("SELECT COALESCE(SUM(cost),0) FROM orders WHERE created_at>=datetime('now','-7 days') AND status!='Cancelled'").fetchone()[0]
            total_refunded = conn.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE type='refund'").fetchone()[0]
            total_bonuses = conn.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE type IN ('bonus','spin','gift','referral','prize')").fetchone()[0]
            text = (f"💰 Revenue Statistics\n\n"
                    f"Total Revenue: ⚡ {total_revenue:.2f} Z\n"
                    f"Today: ⚡ {today_revenue:.2f} Z\n"
                    f"This Week: ⚡ {week_revenue:.2f} Z\n\n"
                    f"Total Refunded: ⚡ {total_refunded:.2f} Z\n"
                    f"Total Bonuses Issued: ⚡ {total_bonuses:.2f} Z\n\n"
                    f"Net Revenue: ⚡ {total_revenue - total_refunded:.2f} Z")
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, text)
        except Exception as e:
            logger.error(f'cb_ana_revenue error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_ana_services')
    def cb_ana_services(call):
        try:
            if not is_admin(call.from_user.id): return
            conn = db.get_conn()
            top = conn.execute("SELECT service_name, COUNT(*) as cnt, COALESCE(SUM(cost),0) as revenue FROM orders GROUP BY service_name ORDER BY cnt DESC LIMIT 10").fetchall()
            lines = []
            for i, s in enumerate(top, 1):
                lines.append(f"{i}. {s['service_name'][:20]}\n   Orders: {s['cnt']} | Revenue: ⚡{s['revenue']:.1f}Z")
            text = "🌐 Top Services\n\n" + '\n'.join(lines) if lines else "No data yet."
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, text)
        except Exception as e:
            logger.error(f'cb_ana_services error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_ana_topusers')
    def cb_ana_topusers(call):
        try:
            if not is_admin(call.from_user.id): return
            top_spend = db.get_leaderboard('spend', 5)
            top_orders = db.get_leaderboard('orders', 5)
            spend_lines = '\n'.join(f"{i}. {r['full_name'] or r['username'] or r['user_id']} — ⚡{r['total_spent']:.1f}Z"
                                    for i, r in enumerate(top_spend, 1))
            order_lines = '\n'.join(f"{i}. {r['full_name'] or r['username'] or r['user_id']} — {r['total_orders']} orders"
                                    for i, r in enumerate(top_orders, 1))
            text = f"🏆 Top Users\n\n💰 By Spending:\n{spend_lines}\n\n📦 By Orders:\n{order_lines}"
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, text)
        except Exception as e:
            logger.error(f'cb_ana_topusers error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_ana_daily')
    def cb_ana_daily(call):
        try:
            if not is_admin(call.from_user.id): return
            conn = db.get_conn()
            stats = db.get_stats()
            today_orders = conn.execute("SELECT COUNT(*) FROM orders WHERE date(created_at)=date('now')").fetchone()[0]
            today_revenue = conn.execute("SELECT COALESCE(SUM(cost),0) FROM orders WHERE date(created_at)=date('now') AND status!='Cancelled'").fetchone()[0]
            today_users = stats['today_users']
            today_completed = conn.execute("SELECT COUNT(*) FROM orders WHERE date(updated_at)=date('now') AND status='Completed'").fetchone()[0]
            from datetime import datetime
            today_str = datetime.now().strftime('%Y-%m-%d')
            text = (f"📊 Daily Report — {today_str}\n\n"
                    f"👥 New Users: {today_users}\n"
                    f"📦 Orders Placed: {today_orders}\n"
                    f"✅ Completed: {today_completed}\n"
                    f"💰 Revenue: ⚡ {today_revenue:.2f} Z\n"
                    f"⏳ Pending: {stats['pending_orders']}\n"
                    f"🔥 Active Users: {stats['active_24h']}")
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, text)
        except Exception as e:
            logger.error(f'cb_ana_daily error: {e}')
