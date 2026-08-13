import logging
import telebot
import database as db
import keyboards as kb
import cache
import config

logger = logging.getLogger(__name__)

def register_handlers(bot: telebot.TeleBot):

    def is_admin(uid): return uid in config.ADMIN_IDS

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_sec_logs_'))
    def cb_sec_logs(call):
        try:
            if not is_admin(call.from_user.id): return
            page = int(call.data.split('_')[-1])
            logs, total = db.get_admin_logs(page=page)
            pages = max(1, (total + 9) // 10)
            lines = []
            for l in logs:
                lines.append(f"👤 {l['admin_id']} | {l['action'][:20]} | {l['target'][:10]} | {str(l['created_at'])[:16]}")
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=3)
            nav = []
            if page > 1:
                nav.append(InlineKeyboardButton('◀️', callback_data=f'adm_sec_logs_{page-1}'))
            nav.append(InlineKeyboardButton(f'{page}/{pages}', callback_data='noop'))
            if page < pages:
                nav.append(InlineKeyboardButton('▶️', callback_data=f'adm_sec_logs_{page+1}'))
            if nav:
                markup.row(*nav)
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_security'))
            text = f"📋 Admin Logs (Page {page}/{pages}):\n\n" + '\n'.join(lines) if lines else "No logs yet."
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
            except Exception:
                bot.send_message(call.from_user.id, text, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_sec_logs error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_sec_blocked_'))
    def cb_sec_blocked(call):
        try:
            if not is_admin(call.from_user.id): return
            page = int(call.data.split('_')[-1])
            conn = db.get_conn()
            total = conn.execute("SELECT COUNT(*) FROM users WHERE block_until IS NOT NULL AND block_until > datetime('now')").fetchone()[0]
            pages = max(1, (total + 9) // 10)
            offset = (page - 1) * 10
            blocked = conn.execute("SELECT user_id, full_name, block_until FROM users WHERE block_until IS NOT NULL AND block_until > datetime('now') LIMIT 10 OFFSET ?", (offset,)).fetchall()
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=1)
            for u in blocked:
                markup.add(InlineKeyboardButton(
                    f"🔓 Unblock {u['full_name'] or u['user_id']}",
                    callback_data=f'adm_sec_unblock_{u["user_id"]}'
                ))
            nav = []
            if page > 1:
                nav.append(InlineKeyboardButton('◀️', callback_data=f'adm_sec_blocked_{page-1}'))
            nav.append(InlineKeyboardButton(f'{page}/{pages}', callback_data='noop'))
            if page < pages:
                nav.append(InlineKeyboardButton('▶️', callback_data=f'adm_sec_blocked_{page+1}'))
            if nav:
                markup.row(*nav)
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_security'))
            text = f"🚫 Blocked Users (Total: {total})"
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
            except Exception:
                bot.send_message(call.from_user.id, text, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_sec_blocked error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_sec_unblock_'))
    def cb_sec_unblock(call):
        try:
            if not is_admin(call.from_user.id): return
            uid = int(call.data.split('_')[-1])
            db.update_user(uid, block_until=None, captcha_fails=0)
            db.log_admin_action(call.from_user.id, 'unblock_user', str(uid))
            bot.answer_callback_query(call.id, f'🔓 User {uid} unblocked!')
            cb_sec_blocked(call)
        except Exception as e:
            logger.error(f'cb_sec_unblock error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_sec_addadmin')
    def cb_sec_addadmin(call):
        try:
            if not is_admin(call.from_user.id): return
            cache.set_state(call.from_user.id, {'adm_adding_admin': True})
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, "➕ Enter the Telegram User ID to grant admin access:")
        except Exception as e:
            logger.error(f'cb_sec_addadmin error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('adm_adding_admin')) and m.from_user.id in config.ADMIN_IDS)
    def handle_add_admin(message):
        try:
            admin_id = message.from_user.id
            cache.update_state(admin_id, 'adm_adding_admin', False)
            try:
                new_admin_id = int(message.text.strip())
            except ValueError:
                bot.send_message(admin_id, "❌ Invalid user ID.")
                return
            if new_admin_id not in config.ADMIN_IDS:
                config.ADMIN_IDS.append(new_admin_id)
                db.log_admin_action(admin_id, 'add_admin', str(new_admin_id))
                bot.send_message(admin_id, f"✅ User {new_admin_id} added as admin!\n⚠️ Note: Add to .env ADMIN_IDS for persistence.")
            else:
                bot.send_message(admin_id, f"ℹ️ User {new_admin_id} is already an admin.")
        except Exception as e:
            logger.error(f'handle_add_admin error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_sec_rmadmin')
    def cb_sec_rmadmin(call):
        try:
            if not is_admin(call.from_user.id): return
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=1)
            for aid in config.ADMIN_IDS:
                if aid != call.from_user.id:
                    markup.add(InlineKeyboardButton(f"➖ Remove {aid}", callback_data=f'adm_sec_rmadmin_confirm_{aid}'))
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_security'))
            bot.answer_callback_query(call.id)
            try:
                bot.edit_message_text("➖ Remove Admin — Select:", call.message.chat.id, call.message.message_id,
                                      reply_markup=markup)
            except Exception:
                bot.send_message(call.from_user.id, "➖ Remove Admin — Select:", reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_sec_rmadmin error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_sec_rmadmin_confirm_'))
    def cb_sec_rmadmin_confirm(call):
        try:
            if not is_admin(call.from_user.id): return
            target_id = int(call.data.split('_')[-1])
            if target_id in config.ADMIN_IDS:
                config.ADMIN_IDS.remove(target_id)
                db.log_admin_action(call.from_user.id, 'remove_admin', str(target_id))
                bot.answer_callback_query(call.id, f'✅ Admin {target_id} removed!')
                bot.send_message(call.from_user.id, f"✅ User {target_id} removed from admin list.\n⚠️ Update .env ADMIN_IDS for persistence.")
            else:
                bot.answer_callback_query(call.id, 'ℹ️ Not an admin.')
        except Exception as e:
            logger.error(f'cb_sec_rmadmin_confirm error: {e}')
