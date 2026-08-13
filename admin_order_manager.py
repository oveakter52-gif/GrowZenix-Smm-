import logging
import telebot
import database as db
import keyboards as kb
import messages as msg
import cache
import config
import api_handler
import notifier

logger = logging.getLogger(__name__)

def register_handlers(bot: telebot.TeleBot):

    def is_admin(uid): return uid in config.ADMIN_IDS

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_orderlist_'))
    def cb_orderlist(call):
        try:
            if not is_admin(call.from_user.id): return
            parts = call.data.split('_')
            status = parts[2] if parts[2] != 'all' else None
            page = int(parts[3])
            orders, total = db.get_orders(status=status, page=page)
            pages = max(1, (total + 9) // 10)
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=1)
            for o in orders:
                oid = f"#NX-{o['order_id']:05d}"
                markup.add(InlineKeyboardButton(
                    f"{oid} | {o['service_name'][:12]} | {o['status']} | ⚡{o['cost']:.1f}Z",
                    callback_data=f"adm_order_view_{o['order_id']}"
                ))
            filter_key = parts[2]
            nav = []
            if page > 1:
                nav.append(InlineKeyboardButton('◀️', callback_data=f'adm_orderlist_{filter_key}_{page-1}'))
            nav.append(InlineKeyboardButton(f'{page}/{pages}', callback_data='noop'))
            if page < pages:
                nav.append(InlineKeyboardButton('▶️', callback_data=f'adm_orderlist_{filter_key}_{page+1}'))
            if nav:
                markup.row(*nav)
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_orders'))
            text = f"📦 Orders ({filter_key}, Page {page}/{pages}, Total: {total})"
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
            except Exception:
                bot.send_message(call.from_user.id, text, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_orderlist error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_order_search')
    def cb_order_search(call):
        try:
            if not is_admin(call.from_user.id): return
            cache.update_state(call.from_user.id, 'adm_searching_order', True)
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, "🔍 Enter Order ID (#NX-XXXXX) or user ID:")
        except Exception as e:
            logger.error(f'cb_order_search error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('adm_searching_order')) and m.from_user.id in config.ADMIN_IDS)
    def handle_order_search(message):
        try:
            admin_id = message.from_user.id
            query = message.text.strip()
            cache.update_state(admin_id, 'adm_searching_order', False)
            order = None
            if query.startswith('#NX-'):
                ok, num = validators_validate_order_id(query)
                if ok:
                    order = db.get_order(num)
            else:
                try:
                    uid = int(query)
                    orders, _ = db.get_orders(user_id=uid, page=1)
                    if orders:
                        order = orders[0]
                except ValueError:
                    pass
            if not order:
                bot.send_message(admin_id, "❌ Order not found.")
                return
            bot.send_message(admin_id, msg.order_card(order), parse_mode='HTML',
                             reply_markup=kb.admin_order_actions_kb(order['order_id']))
        except Exception as e:
            logger.error(f'handle_order_search error: {e}')

    def validators_validate_order_id(oid: str) -> tuple:
        import re
        oid = oid.strip()
        if not re.match(r'^#NX-\d{5}$', oid):
            return False, None
        return True, int(oid[4:])

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_order_view_'))
    def cb_order_view(call):
        try:
            if not is_admin(call.from_user.id): return
            order_id = int(call.data.split('_')[-1])
            order = db.get_order(order_id)
            if not order:
                bot.answer_callback_query(call.id, '❌ Order not found.')
                return
            try:
                bot.edit_message_text(msg.order_card(order), call.message.chat.id, call.message.message_id,
                                      parse_mode='HTML', reply_markup=kb.admin_order_actions_kb(order_id))
            except Exception:
                bot.send_message(call.from_user.id, msg.order_card(order), parse_mode='HTML',
                                 reply_markup=kb.admin_order_actions_kb(order_id))
        except Exception as e:
            logger.error(f'cb_order_view error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_order_complete_'))
    def cb_order_complete(call):
        try:
            if not is_admin(call.from_user.id): return
            order_id = int(call.data.split('_')[-1])
            order = db.get_order(order_id)
            if not order:
                bot.answer_callback_query(call.id, '❌ Order not found.')
                return
            db.update_order(order_id, status='Completed')
            conn = db.get_conn()
            conn.execute('UPDATE users SET completed_orders=completed_orders+1 WHERE user_id=?', (order['user_id'],))
            conn.commit()
            db.log_admin_action(call.from_user.id, 'complete_order', str(order_id))
            notifier.notify_order_completed(order['user_id'], order_id, order['service_name'])
            bot.answer_callback_query(call.id, '✅ Order marked complete!')
            order = db.get_order(order_id)
            try:
                bot.edit_message_text(msg.order_card(order), call.message.chat.id, call.message.message_id,
                                      parse_mode='HTML', reply_markup=kb.admin_order_actions_kb(order_id))
            except Exception:
                pass
        except Exception as e:
            logger.error(f'cb_order_complete error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_order_cancel_'))
    def cb_order_cancel_refund(call):
        try:
            if not is_admin(call.from_user.id): return
            order_id = int(call.data.split('_')[-1])
            order = db.get_order(order_id)
            if not order:
                bot.answer_callback_query(call.id, '❌ Order not found.')
                return
            if order['status'] not in ('Completed', 'Cancelled'):
                db.add_balance(order['user_id'], order['cost'], f'Refund for order #{order_id}', 'refund')
            db.update_order(order_id, status='Cancelled')
            conn = db.get_conn()
            conn.execute('UPDATE users SET cancelled_orders=cancelled_orders+1 WHERE user_id=?', (order['user_id'],))
            conn.commit()
            db.log_admin_action(call.from_user.id, 'cancel_refund_order', str(order_id))
            notifier.notify_order_failed(order['user_id'], order_id, order['service_name'], order['cost'])
            bot.answer_callback_query(call.id, '❌ Order cancelled + refunded!')
            order = db.get_order(order_id)
            try:
                bot.edit_message_text(msg.order_card(order), call.message.chat.id, call.message.message_id,
                                      parse_mode='HTML', reply_markup=kb.admin_order_actions_kb(order_id))
            except Exception:
                pass
        except Exception as e:
            logger.error(f'cb_order_cancel_refund error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_order_check_'))
    def cb_order_check_api(call):
        try:
            if not is_admin(call.from_user.id): return
            order_id = int(call.data.split('_')[-1])
            order = db.get_order(order_id)
            if not order or not order['api_order_id']:
                bot.answer_callback_query(call.id, '❌ No API order ID.')
                return
            result = api_handler.get_order_status(order['api_order_id'])
            if 'error' in result:
                bot.answer_callback_query(call.id, f"❌ API: {result['error']}")
                return
            bot.answer_callback_query(call.id, f"API Status: {result.get('status','N/A')}")
        except Exception as e:
            logger.error(f'cb_order_check_api error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_order_notify_'))
    def cb_order_notify_user(call):
        try:
            if not is_admin(call.from_user.id): return
            order_id = int(call.data.split('_')[-1])
            order = db.get_order(order_id)
            if not order:
                bot.answer_callback_query(call.id, '❌ Order not found.')
                return
            oid = f"#NX-{order_id:05d}"
            bot.send_message(order['user_id'],
                             f"📨 Update from Admin:\nYour order {oid} ({order['service_name']}) is now: {order['status']}")
            bot.answer_callback_query(call.id, '✅ User notified!')
        except Exception as e:
            logger.error(f'cb_order_notify_user error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_order_sync')
    def cb_order_sync(call):
        try:
            if not is_admin(call.from_user.id): return
            bot.answer_callback_query(call.id, '🔄 Syncing...')
            import threading
            threading.Thread(target=api_handler.sync_orders, daemon=True).start()
            bot.send_message(call.from_user.id, "🔄 Order sync started in background.")
            db.log_admin_action(call.from_user.id, 'sync_orders', '')
        except Exception as e:
            logger.error(f'cb_order_sync error: {e}')
