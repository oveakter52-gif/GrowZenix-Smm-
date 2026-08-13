import logging
import random
import string
from datetime import datetime, timedelta
import telebot
import database as db
import keyboards as kb
import cache
import config
import notifier

logger = logging.getLogger(__name__)

def register_handlers(bot: telebot.TeleBot):

    def is_admin(uid): return uid in config.ADMIN_IDS

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_fin_requests_'))
    def cb_fin_requests(call):
        try:
            if not is_admin(call.from_user.id): return
            page = int(call.data.split('_')[-1])
            requests, total = db.get_balance_requests(status='pending', page=page)
            pages = max(1, (total + 9) // 10)
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=1)
            for r in requests:
                user = db.get_user(r['user_id'])
                name = user['full_name'] if user else str(r['user_id'])
                markup.add(InlineKeyboardButton(
                    f"#{r['id']} | {name[:15]} | ⚡{r['amount']:.0f}Z | {str(r['created_at'])[:10]}",
                    callback_data=f'adm_req_view_{r["id"]}'
                ))
            nav = []
            if page > 1:
                nav.append(InlineKeyboardButton('◀️', callback_data=f'adm_fin_requests_{page-1}'))
            nav.append(InlineKeyboardButton(f'{page}/{pages}', callback_data='noop'))
            if page < pages:
                nav.append(InlineKeyboardButton('▶️', callback_data=f'adm_fin_requests_{page+1}'))
            if nav:
                markup.row(*nav)
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_finance'))
            text = f"📥 Pending Balance Requests (Page {page}/{pages}, Total: {total})"
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
            except Exception:
                bot.send_message(call.from_user.id, text, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_fin_requests error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_req_view_'))
    def cb_req_view(call):
        try:
            if not is_admin(call.from_user.id): return
            req_id = int(call.data.split('_')[-1])
            conn = db.get_conn()
            req = conn.execute('SELECT * FROM balance_requests WHERE id=?', (req_id,)).fetchone()
            if not req:
                bot.answer_callback_query(call.id, '❌ Not found.')
                return
            user = db.get_user(req['user_id'])
            name = user['full_name'] if user else str(req['user_id'])
            text = (f"📥 Balance Request #{req_id}\n\n"
                    f"User: {name} ({req['user_id']})\n"
                    f"Amount: ⚡ {req['amount']:.2f} Z\n"
                    f"Date: {str(req['created_at'])[:16]}\n"
                    f"Status: {req['status']}")
            if req['screenshot']:
                try:
                    bot.send_photo(call.from_user.id, req['screenshot'], caption=text,
                                   reply_markup=kb.balance_request_kb(req_id))
                    return
                except Exception:
                    pass
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id,
                                      reply_markup=kb.balance_request_kb(req_id))
            except Exception:
                bot.send_message(call.from_user.id, text, reply_markup=kb.balance_request_kb(req_id))
        except Exception as e:
            logger.error(f'cb_req_view error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_req_approve_'))
    def cb_req_approve(call):
        try:
            if not is_admin(call.from_user.id): return
            req_id = int(call.data.split('_')[-1])
            conn = db.get_conn()
            req = conn.execute('SELECT * FROM balance_requests WHERE id=?', (req_id,)).fetchone()
            if not req or req['status'] != 'pending':
                bot.answer_callback_query(call.id, '❌ Already processed.')
                return
            conn.execute("UPDATE balance_requests SET status='approved', reviewed_at=datetime('now') WHERE id=?", (req_id,))
            conn.commit()
            db.add_balance(req['user_id'], req['amount'], f'Balance request #{req_id} approved', 'credit')
            db.log_admin_action(call.from_user.id, f'approve_request_{req_id}', str(req['user_id']))
            notifier.notify_balance_added(req['user_id'], req['amount'])
            bot.answer_callback_query(call.id, f"✅ Approved ⚡{req['amount']:.0f}Z!")
            try:
                bot.edit_message_text(f"✅ Request #{req_id} approved — ⚡{req['amount']:.2f}Z added.",
                                      call.message.chat.id, call.message.message_id)
            except Exception:
                pass
        except Exception as e:
            logger.error(f'cb_req_approve error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_req_reject_'))
    def cb_req_reject(call):
        try:
            if not is_admin(call.from_user.id): return
            req_id = int(call.data.split('_')[-1])
            conn = db.get_conn()
            req = conn.execute('SELECT * FROM balance_requests WHERE id=?', (req_id,)).fetchone()
            if not req or req['status'] != 'pending':
                bot.answer_callback_query(call.id, '❌ Already processed.')
                return
            conn.execute("UPDATE balance_requests SET status='rejected', reviewed_at=datetime('now') WHERE id=?", (req_id,))
            conn.commit()
            db.log_admin_action(call.from_user.id, f'reject_request_{req_id}', str(req['user_id']))
            notifier.notify_balance_rejected(req['user_id'], req['amount'])
            bot.answer_callback_query(call.id, f"❌ Request #{req_id} rejected.")
            try:
                bot.edit_message_text(f"❌ Request #{req_id} rejected.",
                                      call.message.chat.id, call.message.message_id)
            except Exception:
                pass
        except Exception as e:
            logger.error(f'cb_req_reject error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_fin_gifts_'))
    def cb_fin_gifts(call):
        try:
            if not is_admin(call.from_user.id): return
            page = int(call.data.split('_')[-1])
            codes, total = db.get_gift_codes(page=page)
            pages = max(1, (total + 9) // 10)
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=1)
            for c in codes:
                status = '🟢' if c['is_active'] else '🔴'
                markup.add(InlineKeyboardButton(
                    f"{status} {c['code']} | ⚡{c['amount']:.0f}Z | {c['used_count']}/{c['max_uses']}",
                    callback_data=f"adm_gift_view_{c['id']}"
                ))
            markup.add(InlineKeyboardButton('➕ Cʀᴇᴀᴛᴇ Cᴏᴅᴇ', callback_data='adm_gift_create'))
            nav = []
            if page > 1:
                nav.append(InlineKeyboardButton('◀️', callback_data=f'adm_fin_gifts_{page-1}'))
            nav.append(InlineKeyboardButton(f'{page}/{pages}', callback_data='noop'))
            if page < pages:
                nav.append(InlineKeyboardButton('▶️', callback_data=f'adm_fin_gifts_{page+1}'))
            if nav:
                markup.row(*nav)
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_finance'))
            text = f"🎁 Gift Codes (Page {page}/{pages}, Total: {total})"
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
            except Exception:
                bot.send_message(call.from_user.id, text, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_fin_gifts error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_gift_view_'))
    def cb_gift_view(call):
        try:
            if not is_admin(call.from_user.id): return
            code_id = int(call.data.split('_')[-1])
            conn = db.get_conn()
            gift = conn.execute('SELECT * FROM gift_codes WHERE id=?', (code_id,)).fetchone()
            if not gift:
                bot.answer_callback_query(call.id, '❌ Not found.')
                return
            text = (f"🎁 Gift Code: {gift['code']}\n\n"
                    f"Amount: ⚡ {gift['amount']:.2f} Z\n"
                    f"Used: {gift['used_count']}/{gift['max_uses']}\n"
                    f"Active: {'✅' if gift['is_active'] else '❌'}\n"
                    f"Created: {str(gift['created_at'])[:10]}\n"
                    f"Expires: {gift['expires_at'] or 'Never'}")
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id,
                                      reply_markup=kb.gift_code_kb(code_id))
            except Exception:
                bot.send_message(call.from_user.id, text, reply_markup=kb.gift_code_kb(code_id))
        except Exception as e:
            logger.error(f'cb_gift_view error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_gift_create')
    def cb_gift_create(call):
        try:
            if not is_admin(call.from_user.id): return
            cache.set_state(call.from_user.id, {'adm_creating_gift': True, 'adm_gift_step': 'amount'})
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, "🎁 Create Gift Code\n\nStep 1: Enter amount (Z):")
        except Exception as e:
            logger.error(f'cb_gift_create error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('adm_creating_gift')) and m.from_user.id in config.ADMIN_IDS)
    def handle_gift_create_input(message):
        try:
            admin_id = message.from_user.id
            state = cache.get_state(admin_id)
            step = state.get('adm_gift_step')
            text = message.text.strip()

            if step == 'amount':
                try:
                    amount = float(text)
                    cache.update_state(admin_id, 'adm_gift_amount', amount)
                    cache.update_state(admin_id, 'adm_gift_step', 'max_uses')
                    bot.send_message(admin_id, "Step 2: Enter max uses (e.g. 100):")
                except ValueError:
                    bot.send_message(admin_id, "❌ Invalid amount. Try again:")
            elif step == 'max_uses':
                try:
                    max_uses = int(text)
                    cache.update_state(admin_id, 'adm_gift_max_uses', max_uses)
                    cache.update_state(admin_id, 'adm_gift_step', 'expires')
                    bot.send_message(admin_id, "Step 3: Enter expiry date (YYYY-MM-DD) or 'never':")
                except ValueError:
                    bot.send_message(admin_id, "❌ Invalid number. Try again:")
            elif step == 'expires':
                expires_at = None if text.lower() == 'never' else text
                state = cache.get_state(admin_id)
                code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=10))
                conn = db.get_conn()
                conn.execute('INSERT INTO gift_codes(code,amount,max_uses,expires_at) VALUES(?,?,?,?)',
                             (code, state.get('adm_gift_amount', 0), state.get('adm_gift_max_uses', 1), expires_at))
                conn.commit()
                cache.update_state(admin_id, 'adm_creating_gift', False)
                db.log_admin_action(admin_id, 'create_gift_code', code)
                bot.send_message(admin_id,
                                 f"✅ Gift code created!\n\nCode: {code}\nAmount: ⚡{state.get('adm_gift_amount',0):.0f}Z\nMax uses: {state.get('adm_gift_max_uses',1)}\nExpires: {expires_at or 'Never'}")
        except Exception as e:
            logger.error(f'handle_gift_create_input error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_gift_deactivate_'))
    def cb_gift_deactivate(call):
        try:
            if not is_admin(call.from_user.id): return
            code_id = int(call.data.split('_')[-1])
            db.get_conn().execute('UPDATE gift_codes SET is_active=0 WHERE id=?', (code_id,))
            db.get_conn().commit()
            db.log_admin_action(call.from_user.id, 'deactivate_gift', str(code_id))
            bot.answer_callback_query(call.id, '🔴 Code deactivated!')
            cb_gift_view(call)
        except Exception as e:
            logger.error(f'cb_gift_deactivate error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_gift_delete_'))
    def cb_gift_delete(call):
        try:
            if not is_admin(call.from_user.id): return
            code_id = int(call.data.split('_')[-1])
            db.get_conn().execute('DELETE FROM gift_codes WHERE id=?', (code_id,))
            db.get_conn().commit()
            db.log_admin_action(call.from_user.id, 'delete_gift', str(code_id))
            bot.answer_callback_query(call.id, '🗑️ Code deleted!')
            bot.edit_message_text("🗑️ Gift code deleted.", call.message.chat.id, call.message.message_id,
                                  reply_markup=kb.back_kb('adm_fin_gifts_1'))
        except Exception as e:
            logger.error(f'cb_gift_delete error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_fin_stats')
    def cb_fin_stats(call):
        try:
            if not is_admin(call.from_user.id): return
            conn = db.get_conn()
            total_issued = conn.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE type IN ('bonus','credit','referral','spin','gift','prize')").fetchone()[0]
            total_spent = conn.execute("SELECT COALESCE(SUM(total_spent),0) FROM users").fetchone()[0]
            total_refunded = conn.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE type='refund'").fetchone()[0]
            total_transfers = conn.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE type='transfer'").fetchone()[0]
            pending_req_total = conn.execute("SELECT COALESCE(SUM(amount),0) FROM balance_requests WHERE status='pending'").fetchone()[0]
            text = (f"📊 Finance Stats\n\n"
                    f"⚡ Total Issued: {total_issued:.2f} Z\n"
                    f"💸 Total Spent: {total_spent:.2f} Z\n"
                    f"🔄 Total Refunded: {total_refunded:.2f} Z\n"
                    f"💱 Total Transferred: {total_transfers:.2f} Z\n"
                    f"⏳ Pending Requests: {pending_req_total:.2f} Z")
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, text)
        except Exception as e:
            logger.error(f'cb_fin_stats error: {e}')
