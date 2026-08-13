import logging
import telebot
import database as db
import keyboards as kb
import cache
import config

logger = logging.getLogger(__name__)

def register_handlers(bot: telebot.TeleBot):

    def is_admin(uid): return uid in config.ADMIN_IDS

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_ui_edit_'))
    def cb_ui_edit(call):
        try:
            if not is_admin(call.from_user.id): return
            key = call.data[len('adm_ui_edit_'):]
            current = db.get_setting(key, 'Not set')
            cache.set_state(call.from_user.id, {'adm_ui_editing_key': key, 'adm_ui_waiting': True})
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id,
                             f"📝 Edit: {key}\n\nCurrent value:\n{current}\n\n─────\nSend new text to update:")
        except Exception as e:
            logger.error(f'cb_ui_edit error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('adm_ui_waiting')) and m.from_user.id in config.ADMIN_IDS)
    def handle_ui_update(message):
        try:
            admin_id = message.from_user.id
            state = cache.get_state(admin_id)
            key = state.get('adm_ui_editing_key')
            cache.update_state(admin_id, 'adm_ui_waiting', False)
            new_value = message.text.strip()
            db.set_setting(key, new_value)
            cache.delete_prefix(f'ui_{key}')
            db.log_admin_action(admin_id, f'update_ui_{key}', new_value[:50])
            bot.send_message(admin_id,
                             f"✅ Updated!\n\nKey: {key}\nNew value:\n{new_value}",
                             reply_markup=kb.admin_ui_kb())
        except Exception as e:
            logger.error(f'handle_ui_update error: {e}')
