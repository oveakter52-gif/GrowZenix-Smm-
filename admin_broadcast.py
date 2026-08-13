import logging
import threading
import time
import telebot
import database as db
import keyboards as kb
import cache
import config

logger = logging.getLogger(__name__)

def register_handlers(bot: telebot.TeleBot):

    def is_admin(uid): return uid in config.ADMIN_IDS

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_bc_send')
    def cb_bc_send(call):
        try:
            if not is_admin(call.from_user.id): return
            try:
                bot.edit_message_text("📢 Select broadcast target:", call.message.chat.id, call.message.message_id,
                                      reply_markup=kb.broadcast_target_kb())
            except Exception:
                bot.send_message(call.from_user.id, "📢 Select broadcast target:", reply_markup=kb.broadcast_target_kb())
        except Exception as e:
            logger.error(f'cb_bc_send error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('bc_target_'))
    def cb_bc_target(call):
        try:
            if not is_admin(call.from_user.id): return
            target = call.data[len('bc_target_'):]
            cache.set_state(call.from_user.id, {'adm_bc_target': target, 'adm_waiting_bc_msg': True})
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id,
                             f"📢 Target: {target}\n\nNow send the message to broadcast (text, photo, video, or document):")
        except Exception as e:
            logger.error(f'cb_bc_target error: {e}')

    def _handle_broadcast_msg(message, content_type: str):
        try:
            admin_id = message.from_user.id
            state = cache.get_state(admin_id)
            target = state.get('adm_bc_target', 'all')
            cache.update_state(admin_id, 'adm_waiting_bc_msg', False)
            cache.update_state(admin_id, 'adm_bc_msg_id', message.message_id)
            cache.update_state(admin_id, 'adm_bc_content_type', content_type)

            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=2)
            markup.add(
                InlineKeyboardButton('✅ Sᴇɴᴅ', callback_data=f'bc_confirm_{target}'),
                InlineKeyboardButton('❌ Cᴀɴᴄᴇʟ', callback_data='adm_broadcast'),
            )
            bot.send_message(admin_id, f"📢 Preview above. Send to: {target}?", reply_markup=markup)
        except Exception as e:
            logger.error(f'_handle_broadcast_msg error: {e}')

    @bot.message_handler(content_types=['text'],
                         func=lambda m: bool(cache.get_state(m.from_user.id).get('adm_waiting_bc_msg')) and m.from_user.id in config.ADMIN_IDS)
    def handle_bc_text(message):
        _handle_broadcast_msg(message, 'text')

    @bot.message_handler(content_types=['photo'],
                         func=lambda m: bool(cache.get_state(m.from_user.id).get('adm_waiting_bc_msg')) and m.from_user.id in config.ADMIN_IDS)
    def handle_bc_photo(message):
        _handle_broadcast_msg(message, 'photo')

    @bot.message_handler(content_types=['video'],
                         func=lambda m: bool(cache.get_state(m.from_user.id).get('adm_waiting_bc_msg')) and m.from_user.id in config.ADMIN_IDS)
    def handle_bc_video(message):
        _handle_broadcast_msg(message, 'video')

    @bot.message_handler(content_types=['document'],
                         func=lambda m: bool(cache.get_state(m.from_user.id).get('adm_waiting_bc_msg')) and m.from_user.id in config.ADMIN_IDS)
    def handle_bc_doc(message):
        _handle_broadcast_msg(message, 'document')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('bc_confirm_'))
    def cb_bc_confirm(call):
        try:
            if not is_admin(call.from_user.id): return
            target = call.data[len('bc_confirm_'):]
            admin_id = call.from_user.id
            state = cache.get_state(admin_id)
            msg_id = state.get('adm_bc_msg_id')
            content_type = state.get('adm_bc_content_type', 'text')
            cache.clear_state(admin_id)
            bot.answer_callback_query(call.id, '📢 Sending broadcast...')
            bot.send_message(admin_id, "📢 Broadcast started! Sending...")
            threading.Thread(target=_send_broadcast,
                             args=(bot, admin_id, call.message.chat.id, msg_id, target, content_type),
                             daemon=True).start()
        except Exception as e:
            logger.error(f'cb_bc_confirm error: {e}')

    def _get_target_users(target: str) -> list:
        conn = db.get_conn()
        if target == 'all':
            return [r[0] for r in conn.execute('SELECT user_id FROM users WHERE is_banned=0').fetchall()]
        elif target == 'active':
            return [r[0] for r in conn.execute("SELECT user_id FROM users WHERE is_banned=0 AND last_active>=datetime('now','-1 day')").fetchall()]
        elif target == 'vip':
            return [r[0] for r in conn.execute('SELECT user_id FROM users WHERE is_vip=1 AND is_banned=0').fetchall()]
        elif target == 'gold':
            return [r[0] for r in conn.execute("SELECT user_id FROM users WHERE level IN ('Gold','Diamond','Legend') AND is_banned=0").fetchall()]
        return [r[0] for r in conn.execute('SELECT user_id FROM users WHERE is_banned=0').fetchall()]

    def _send_broadcast(bot_obj, admin_id: int, chat_id: int, msg_id: int, target: str, content_type: str):
        try:
            user_ids = _get_target_users(target)
            sent = 0
            failed = 0
            total = len(user_ids)
            status_msg = bot_obj.send_message(admin_id, f"📊 Sending to {total} users... 0/{total}")

            for i, uid in enumerate(user_ids, 1):
                try:
                    bot_obj.forward_message(uid, chat_id, msg_id)
                    sent += 1
                except Exception:
                    failed += 1
                if i % 50 == 0:
                    try:
                        bot_obj.edit_message_text(f"📊 Sending... {i}/{total} (✅{sent} ❌{failed})",
                                                   admin_id, status_msg.message_id)
                    except Exception:
                        pass
                time.sleep(0.05)

            conn = db.get_conn()
            conn.execute('INSERT INTO broadcast_logs(message,sent_count,fail_count) VALUES(?,?,?)',
                         (f'Target:{target}', sent, failed))
            conn.commit()
            db.log_admin_action(admin_id, f'broadcast_{target}', f'{sent}/{total}')
            try:
                bot_obj.edit_message_text(f"✅ Broadcast complete!\n\n"
                                           f"Target: {target}\nTotal: {total}\nSent: ✅{sent}\nFailed: ❌{failed}",
                                           admin_id, status_msg.message_id)
            except Exception:
                bot_obj.send_message(admin_id, f"✅ Broadcast done! Sent: {sent}/{total}")
        except Exception as e:
            logger.error(f'_send_broadcast error: {e}')
            try:
                bot_obj.send_message(admin_id, f"❌ Broadcast error: {e}")
            except Exception:
                pass

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_bc_history_'))
    def cb_bc_history(call):
        try:
            if not is_admin(call.from_user.id): return
            page = int(call.data.split('_')[-1])
            conn = db.get_conn()
            total = conn.execute('SELECT COUNT(*) FROM broadcast_logs').fetchone()[0]
            pages = max(1, (total + 9) // 10)
            offset = (page - 1) * 10
            logs = conn.execute('SELECT * FROM broadcast_logs ORDER BY created_at DESC LIMIT 10 OFFSET ?',
                                (offset,)).fetchall()
            lines = []
            for l in logs:
                lines.append(f"📢 {l['message'][:20]} | ✅{l['sent_count']} ❌{l['fail_count']} | {str(l['created_at'])[:10]}")
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=3)
            nav = []
            if page > 1:
                nav.append(InlineKeyboardButton('◀️', callback_data=f'adm_bc_history_{page-1}'))
            nav.append(InlineKeyboardButton(f'{page}/{pages}', callback_data='noop'))
            if page < pages:
                nav.append(InlineKeyboardButton('▶️', callback_data=f'adm_bc_history_{page+1}'))
            if nav:
                markup.row(*nav)
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_broadcast'))
            text = f"📋 Broadcast History (Page {page}/{pages}):\n\n" + '\n'.join(lines) if lines else "No broadcasts yet."
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
            except Exception:
                bot.send_message(call.from_user.id, text, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_bc_history error: {e}')
