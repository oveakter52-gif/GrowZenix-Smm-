import logging
import telebot
import database as db
import keyboards as kb
import messages as msg
import cache
import config
import notifier

logger = logging.getLogger(__name__)

def register_handlers(bot: telebot.TeleBot):

    def is_admin(uid): return uid in config.ADMIN_IDS

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_userlist_'))
    def cb_userlist(call):
        try:
            if not is_admin(call.from_user.id): return
            parts = call.data.split('_')
            filter_type = parts[2]
            page = int(parts[3])
            users, total = db.get_users(filter_type=filter_type, page=page)
            pages = max(1, (total + 9) // 10)
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=1)
            for u in users:
                name = u['full_name'] or u['username'] or str(u['user_id'])
                label = f"{'🚫 ' if u['is_banned'] else ''}{'👑 ' if u['is_vip'] else ''}{name} | ⚡{u['balance']:.0f}Z"
                markup.add(InlineKeyboardButton(label, callback_data=f'adm_user_view_{u["user_id"]}'))
            nav = []
            if page > 1:
                nav.append(InlineKeyboardButton('◀️', callback_data=f'adm_userlist_{filter_type}_{page-1}'))
            nav.append(InlineKeyboardButton(f'{page}/{pages}', callback_data='noop'))
            if page < pages:
                nav.append(InlineKeyboardButton('▶️', callback_data=f'adm_userlist_{filter_type}_{page+1}'))
            if nav:
                markup.row(*nav)
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_users'))
            text = f"👥 {filter_type.title()} Users (Page {page}/{pages}, Total: {total})"
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
            except Exception:
                bot.send_message(call.from_user.id, text, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_userlist error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_user_search')
    def cb_user_search(call):
        try:
            if not is_admin(call.from_user.id): return
            cache.update_state(call.from_user.id, 'adm_searching_user', True)
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, "🔍 Enter user ID or @username:")
        except Exception as e:
            logger.error(f'cb_user_search error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('adm_searching_user')) and m.from_user.id in config.ADMIN_IDS)
    def handle_user_search(message):
        try:
            admin_id = message.from_user.id
            query = message.text.strip().lstrip('@')
            cache.update_state(admin_id, 'adm_searching_user', False)
            user = db.search_user(query)
            if not user:
                bot.send_message(admin_id, "❌ User not found.")
                return
            bot.send_message(admin_id, msg.user_card_admin(user), parse_mode='HTML',
                             reply_markup=kb.admin_user_actions_kb(user['user_id']))
        except Exception as e:
            logger.error(f'handle_user_search error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_user_view_'))
    def cb_user_view(call):
        try:
            if not is_admin(call.from_user.id): return
            uid = int(call.data.split('_')[-1])
            user = db.get_user(uid)
            if not user:
                bot.answer_callback_query(call.id, '❌ User not found.')
                return
            try:
                bot.edit_message_text(msg.user_card_admin(user), call.message.chat.id, call.message.message_id,
                                      parse_mode='HTML', reply_markup=kb.admin_user_actions_kb(uid))
            except Exception:
                bot.send_message(call.from_user.id, msg.user_card_admin(user), parse_mode='HTML',
                                 reply_markup=kb.admin_user_actions_kb(uid))
        except Exception as e:
            logger.error(f'cb_user_view error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_user_addzap_'))
    def cb_user_addzap(call):
        try:
            if not is_admin(call.from_user.id): return
            uid = int(call.data.split('_')[-1])
            cache.set_state(call.from_user.id, {'adm_addzap_uid': uid, 'adm_waiting_zap_amount': 'add'})
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, f"➕ Enter amount to add to user {uid}:")
        except Exception as e:
            logger.error(f'cb_user_addzap error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_user_rmzap_'))
    def cb_user_rmzap(call):
        try:
            if not is_admin(call.from_user.id): return
            uid = int(call.data.split('_')[-1])
            cache.set_state(call.from_user.id, {'adm_addzap_uid': uid, 'adm_waiting_zap_amount': 'remove'})
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, f"➖ Enter amount to remove from user {uid}:")
        except Exception as e:
            logger.error(f'cb_user_rmzap error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('adm_waiting_zap_amount')) and m.from_user.id in config.ADMIN_IDS)
    def handle_adm_zap_amount(message):
        try:
            admin_id = message.from_user.id
            state = cache.get_state(admin_id)
            uid = state.get('adm_addzap_uid')
            action = state.get('adm_waiting_zap_amount')
            try:
                amount = float(message.text.strip())
            except ValueError:
                bot.send_message(admin_id, "❌ Invalid amount.")
                return
            cache.update_state(admin_id, 'adm_waiting_zap_amount', None)
            if action == 'add':
                db.add_balance(uid, amount, f'Admin add: {admin_id}', 'admin_add')
                notifier.notify_balance_added(uid, amount)
                bot.send_message(admin_id, f"✅ Added ⚡ {amount} Z to user {uid}")
            else:
                ok = db.deduct_balance(uid, amount, f'Admin remove: {admin_id}')
                if ok:
                    bot.send_message(admin_id, f"✅ Removed ⚡ {amount} Z from user {uid}")
                else:
                    bot.send_message(admin_id, "❌ Insufficient balance or user not found.")
            db.log_admin_action(admin_id, f'{action}_zap_{amount}', str(uid))
        except Exception as e:
            logger.error(f'handle_adm_zap_amount error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_user_ban_'))
    def cb_user_ban(call):
        try:
            if not is_admin(call.from_user.id): return
            uid = int(call.data.split('_')[-1])
            user = db.get_user(uid)
            if not user: return
            new_ban = 0 if user['is_banned'] else 1
            db.update_user(uid, is_banned=new_ban)
            db.log_admin_action(call.from_user.id, 'ban' if new_ban else 'unban', str(uid))
            action = '🚫 Banned' if new_ban else '✅ Unbanned'
            bot.answer_callback_query(call.id, f'{action} user {uid}')
            user = db.get_user(uid)
            try:
                bot.edit_message_text(msg.user_card_admin(user), call.message.chat.id, call.message.message_id,
                                      parse_mode='HTML', reply_markup=kb.admin_user_actions_kb(uid))
            except Exception:
                pass
        except Exception as e:
            logger.error(f'cb_user_ban error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_user_vip_'))
    def cb_user_vip(call):
        try:
            if not is_admin(call.from_user.id): return
            uid = int(call.data.split('_')[-1])
            user = db.get_user(uid)
            if not user: return
            new_vip = 0 if user['is_vip'] else 1
            db.update_user(uid, is_vip=new_vip)
            db.log_admin_action(call.from_user.id, 'make_vip' if new_vip else 'remove_vip', str(uid))
            bot.answer_callback_query(call.id, '👑 VIP granted!' if new_vip else 'VIP removed.')
            user = db.get_user(uid)
            try:
                bot.edit_message_text(msg.user_card_admin(user), call.message.chat.id, call.message.message_id,
                                      parse_mode='HTML', reply_markup=kb.admin_user_actions_kb(uid))
            except Exception:
                pass
        except Exception as e:
            logger.error(f'cb_user_vip error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_user_msg_'))
    def cb_user_msg(call):
        try:
            if not is_admin(call.from_user.id): return
            uid = int(call.data.split('_')[-1])
            cache.set_state(call.from_user.id, {'adm_msg_uid': uid, 'adm_waiting_user_msg': True})
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, f"📨 Enter message to send to user {uid}:")
        except Exception as e:
            logger.error(f'cb_user_msg error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('adm_waiting_user_msg')) and m.from_user.id in config.ADMIN_IDS)
    def handle_adm_user_msg(message):
        try:
            admin_id = message.from_user.id
            state = cache.get_state(admin_id)
            uid = state.get('adm_msg_uid')
            cache.update_state(admin_id, 'adm_waiting_user_msg', False)
            try:
                bot.send_message(uid, f"📨 Message from Admin:\n\n{message.text}")
                bot.send_message(admin_id, f"✅ Message sent to user {uid}")
            except Exception:
                bot.send_message(admin_id, f"❌ Failed to send message to user {uid}")
            db.log_admin_action(admin_id, 'send_message', str(uid))
        except Exception as e:
            logger.error(f'handle_adm_user_msg error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_user_delete_'))
    def cb_user_delete(call):
        try:
            if not is_admin(call.from_user.id): return
            uid = int(call.data.split('_')[-1])
            conn = db.get_conn()
            conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
            conn.commit()
            db.log_admin_action(call.from_user.id, 'delete_user', str(uid))
            bot.answer_callback_query(call.id, f'🗑️ User {uid} deleted.')
            bot.edit_message_text(f"🗑️ User {uid} deleted.", call.message.chat.id, call.message.message_id,
                                  reply_markup=kb.back_kb('adm_users'))
        except Exception as e:
            logger.error(f'cb_user_delete error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_user_orders_'))
    def cb_adm_user_orders(call):
        try:
            if not is_admin(call.from_user.id): return
            parts = call.data.split('_')
            uid = int(parts[3])
            page = int(parts[4]) if len(parts) > 4 else 1
            orders, total = db.get_orders(user_id=uid, page=page)
            pages = max(1, (total + 9) // 10)
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=1)
            for o in orders:
                oid = f"#NX-{o['order_id']:05d}"
                markup.add(InlineKeyboardButton(
                    f"{oid} — {o['service_name'][:15]} — {o['status']}",
                    callback_data=f"adm_order_view_{o['order_id']}"
                ))
            nav = []
            if page > 1:
                nav.append(InlineKeyboardButton('◀️', callback_data=f'adm_user_orders_{uid}_{page-1}'))
            nav.append(InlineKeyboardButton(f'{page}/{pages}', callback_data='noop'))
            if page < pages:
                nav.append(InlineKeyboardButton('▶️', callback_data=f'adm_user_orders_{uid}_{page+1}'))
            if nav:
                markup.row(*nav)
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data=f'adm_user_view_{uid}'))
            text = f"📦 Orders for User {uid} (Page {page}/{pages}, Total: {total})"
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
            except Exception:
                bot.send_message(call.from_user.id, text, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_adm_user_orders error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_user_txs_'))
    def cb_adm_user_txs(call):
        try:
            if not is_admin(call.from_user.id): return
            parts = call.data.split('_')
            uid = int(parts[3])
            page = int(parts[4]) if len(parts) > 4 else 1
            txs, total = db.get_transactions(uid, page=page)
            pages = max(1, (total + 9) // 10)
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=3)
            lines = []
            for t in txs:
                sign = '+' if t['type'] not in ('debit',) else '-'
                lines.append(f"{sign}⚡{t['amount']:.1f} | {t['description'][:20]}")
            nav = []
            if page > 1:
                nav.append(InlineKeyboardButton('◀️', callback_data=f'adm_user_txs_{uid}_{page-1}'))
            nav.append(InlineKeyboardButton(f'{page}/{pages}', callback_data='noop'))
            if page < pages:
                nav.append(InlineKeyboardButton('▶️', callback_data=f'adm_user_txs_{uid}_{page+1}'))
            if nav:
                markup.row(*nav)
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data=f'adm_user_view_{uid}'))
            text = f"💸 Transactions for {uid} (Page {page}/{pages}):\n\n" + '\n'.join(lines) if lines else "No transactions."
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
            except Exception:
                bot.send_message(call.from_user.id, text, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_adm_user_txs error: {e}')
