import logging
import time
import telebot
import database as db
import keyboards as kb
import messages as msg
import config

logger = logging.getLogger(__name__)
_start_time = time.time()

def register_handlers(bot: telebot.TeleBot):

    def is_admin(user_id: int) -> bool:
        return user_id in config.ADMIN_IDS

    def admin_gate(call_or_msg) -> bool:
        if hasattr(call_or_msg, 'from_user'):
            uid = call_or_msg.from_user.id
        else:
            uid = call_or_msg
        return uid in config.ADMIN_IDS

    @bot.message_handler(commands=['cpanel'])
    def cmd_admin(message):
        try:
            if not is_admin(message.from_user.id):
                return
            if message.chat.type != 'private':
                bot.reply_to(message, "⚠️ Admin commands only in private chat.")
                return
            stats = db.get_stats()
            uptime = _get_uptime()
            bot.send_message(message.from_user.id,
                             msg.admin_dashboard(stats, uptime),
                             parse_mode='HTML',
                             reply_markup=kb.admin_main_kb())
        except Exception as e:
            logger.error(f'cmd_admin error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_dashboard')
    def cb_dashboard(call):
        try:
            if not admin_gate(call):
                return
            stats = db.get_stats()
            uptime = _get_uptime()
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup()
            markup.add(InlineKeyboardButton('🔄 Rᴇғʀᴇsʜ', callback_data='adm_dashboard'),
                       InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_back'))
            try:
                bot.edit_message_text(msg.admin_dashboard(stats, uptime),
                                      call.message.chat.id, call.message.message_id,
                                      parse_mode='HTML', reply_markup=markup)
            except Exception:
                pass
            bot.answer_callback_query(call.id, 'Refreshed!')
        except Exception as e:
            logger.error(f'cb_dashboard error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_back')
    def cb_adm_back(call):
        try:
            if not admin_gate(call):
                return
            stats = db.get_stats()
            uptime = _get_uptime()
            try:
                bot.edit_message_text(msg.admin_dashboard(stats, uptime),
                                      call.message.chat.id, call.message.message_id,
                                      parse_mode='HTML', reply_markup=kb.admin_main_kb())
            except Exception:
                bot.send_message(call.from_user.id, msg.admin_dashboard(stats, uptime),
                                 parse_mode='HTML', reply_markup=kb.admin_main_kb())
        except Exception as e:
            logger.error(f'cb_adm_back error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_users')
    def cb_adm_users(call):
        try:
            if not admin_gate(call):
                return
            try:
                bot.edit_message_text("👥 User Manager", call.message.chat.id, call.message.message_id,
                                      reply_markup=kb.admin_users_kb())
            except Exception:
                bot.send_message(call.from_user.id, "👥 User Manager", reply_markup=kb.admin_users_kb())
        except Exception as e:
            logger.error(f'cb_adm_users error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_orders')
    def cb_adm_orders(call):
        try:
            if not admin_gate(call):
                return
            try:
                bot.edit_message_text("📦 Order Manager", call.message.chat.id, call.message.message_id,
                                      reply_markup=kb.admin_orders_kb())
            except Exception:
                bot.send_message(call.from_user.id, "📦 Order Manager", reply_markup=kb.admin_orders_kb())
        except Exception as e:
            logger.error(f'cb_adm_orders error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_services')
    def cb_adm_services(call):
        try:
            if not admin_gate(call):
                return
            try:
                bot.edit_message_text("🌐 Service Manager", call.message.chat.id, call.message.message_id,
                                      reply_markup=kb.admin_services_kb())
            except Exception:
                bot.send_message(call.from_user.id, "🌐 Service Manager", reply_markup=kb.admin_services_kb())
        except Exception as e:
            logger.error(f'cb_adm_services error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_finance')
    def cb_adm_finance(call):
        try:
            if not admin_gate(call):
                return
            try:
                bot.edit_message_text("💰 Finance Control", call.message.chat.id, call.message.message_id,
                                      reply_markup=kb.admin_finance_kb())
            except Exception:
                bot.send_message(call.from_user.id, "💰 Finance Control", reply_markup=kb.admin_finance_kb())
        except Exception as e:
            logger.error(f'cb_adm_finance error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_broadcast')
    def cb_adm_broadcast(call):
        try:
            if not admin_gate(call):
                return
            try:
                bot.edit_message_text("📢 Broadcast", call.message.chat.id, call.message.message_id,
                                      reply_markup=kb.admin_broadcast_kb())
            except Exception:
                bot.send_message(call.from_user.id, "📢 Broadcast", reply_markup=kb.admin_broadcast_kb())
        except Exception as e:
            logger.error(f'cb_adm_broadcast error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_settings')
    def cb_adm_settings(call):
        try:
            if not admin_gate(call):
                return
            try:
                bot.edit_message_text("⚙️ Bot Settings", call.message.chat.id, call.message.message_id,
                                      reply_markup=kb.admin_settings_kb())
            except Exception:
                bot.send_message(call.from_user.id, "⚙️ Bot Settings", reply_markup=kb.admin_settings_kb())
        except Exception as e:
            logger.error(f'cb_adm_settings error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_ui')
    def cb_adm_ui(call):
        try:
            if not admin_gate(call):
                return
            try:
                bot.edit_message_text("🎨 UI Customizer", call.message.chat.id, call.message.message_id,
                                      reply_markup=kb.admin_ui_kb())
            except Exception:
                bot.send_message(call.from_user.id, "🎨 UI Customizer", reply_markup=kb.admin_ui_kb())
        except Exception as e:
            logger.error(f'cb_adm_ui error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_analytics')
    def cb_adm_analytics(call):
        try:
            if not admin_gate(call):
                return
            try:
                bot.edit_message_text("📈 Analytics", call.message.chat.id, call.message.message_id,
                                      reply_markup=kb.admin_analytics_kb())
            except Exception:
                bot.send_message(call.from_user.id, "📈 Analytics", reply_markup=kb.admin_analytics_kb())
        except Exception as e:
            logger.error(f'cb_adm_analytics error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_security')
    def cb_adm_security(call):
        try:
            if not admin_gate(call):
                return
            try:
                bot.edit_message_text("🛡️ Security Center", call.message.chat.id, call.message.message_id,
                                      reply_markup=kb.admin_security_kb())
            except Exception:
                bot.send_message(call.from_user.id, "🛡️ Security Center", reply_markup=kb.admin_security_kb())
        except Exception as e:
            logger.error(f'cb_adm_security error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_api')
    def cb_adm_api(call):
        try:
            if not admin_gate(call):
                return
            url = db.get_setting('smm_api_url', '')
            key = db.get_setting('smm_api_key', '')
            masked_url = (url[:20] + '...') if url else 'Not set'
            masked_key = (key[:4] + '****') if key else 'Not set'
            text = (f"🔑 API Manager\n\n"
                    f"URL: {masked_url}\n"
                    f"Key: {masked_key}")
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id,
                                      reply_markup=kb.admin_api_kb(bool(url)))
            except Exception:
                bot.send_message(call.from_user.id, text, reply_markup=kb.admin_api_kb(bool(url)))
        except Exception as e:
            logger.error(f'cb_adm_api error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'noop')
    def cb_noop(call):
        bot.answer_callback_query(call.id)

def _get_uptime() -> str:
    elapsed = int(time.time() - _start_time)
    h = elapsed // 3600
    m = (elapsed % 3600) // 60
    s = elapsed % 60
    return f"{h}h {m}m {s}s"
