import logging
import telebot
import database as db
import cache
import config

logger = logging.getLogger(__name__)

def register_handlers(bot: telebot.TeleBot):

    def is_admin(uid): return uid in config.ADMIN_IDS

    def _prompt_setting(bot_obj, admin_id: int, key: str, description: str):
        cache.set_state(admin_id, {'adm_editing_setting_key': key, 'adm_waiting_setting_value': True})
        current = db.get_setting(key, 'Not set')
        bot_obj.send_message(admin_id,
                             f"⚙️ Edit: {description}\n\nCurrent: {current}\n\nEnter new value:")

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_set_botinfo')
    def cb_set_botinfo(call):
        try:
            if not is_admin(call.from_user.id): return
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=2)
            settings = [
                ('✏️ Welcome Msg', 'welcome_msg'), ('✏️ Help Text', 'help_text'),
                ('✏️ Support Link', 'support_link'), ('✏️ Dev Link', 'developer_link'),
                ('✏️ Channel Link', 'channel_link'),
            ]
            for label, key in settings:
                markup.add(InlineKeyboardButton(label, callback_data=f'adm_setting_edit_{key}'))
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_settings'))
            bot.edit_message_text("🤖 Bot Info Settings", call.message.chat.id, call.message.message_id,
                                  reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_set_botinfo error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_set_balance')
    def cb_set_balance(call):
        try:
            if not is_admin(call.from_user.id): return
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=2)
            settings = [
                ('🎁 Welcome Bonus', 'welcome_bonus'), ('L1 Referral', 'referral_l1'),
                ('L2 Referral', 'referral_l2'), ('L3 Referral', 'referral_l3'),
                ('Min Transfer', 'min_transfer'), ('Transfer Fee %', 'transfer_fee_pct'),
            ]
            for label, key in settings:
                markup.add(InlineKeyboardButton(label, callback_data=f'adm_setting_edit_{key}'))
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_settings'))
            bot.edit_message_text("💰 Balance Settings", call.message.chat.id, call.message.message_id,
                                  reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_set_balance error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_set_spin')
    def cb_set_spin(call):
        try:
            if not is_admin(call.from_user.id): return
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            spin_enabled = db.get_setting('spin_enabled', '1') == '1'
            markup = InlineKeyboardMarkup(row_width=2)
            toggle = '🔴 Disable Spin' if spin_enabled else '🟢 Enable Spin'
            markup.add(InlineKeyboardButton(toggle, callback_data='adm_spin_toggle'))
            markup.add(InlineKeyboardButton('✏️ Prizes Config', callback_data='adm_setting_edit_spin_prizes'))
            markup.add(InlineKeyboardButton('✏️ Cooldown Hours', callback_data='adm_setting_edit_spin_cooldown_hours'))
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_settings'))
            text = f"🎰 Spin Settings\nStatus: {'🟢 Enabled' if spin_enabled else '🔴 Disabled'}\n\nPrizes: {db.get_setting('spin_prizes')}"
            bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_set_spin error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_spin_toggle')
    def cb_spin_toggle(call):
        try:
            if not is_admin(call.from_user.id): return
            current = db.get_setting('spin_enabled', '1')
            new_val = '0' if current == '1' else '1'
            db.set_setting('spin_enabled', new_val)
            bot.answer_callback_query(call.id, '🟢 Spin enabled!' if new_val == '1' else '🔴 Spin disabled!')
            cb_set_spin(call)
        except Exception as e:
            logger.error(f'cb_spin_toggle error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_set_security')
    def cb_set_security(call):
        try:
            if not is_admin(call.from_user.id): return
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=2)
            captcha_on = db.get_setting('captcha_enabled', '1') == '1'
            force_on = db.get_setting('force_join_enabled', '0') == '1'
            markup.add(
                InlineKeyboardButton('🔴 Captcha Off' if captcha_on else '🟢 Captcha On', callback_data='adm_toggle_captcha'),
                InlineKeyboardButton('🔴 Force Join Off' if force_on else '🟢 Force Join On', callback_data='adm_toggle_force'),
                InlineKeyboardButton('✏️ Max Fails', callback_data='adm_setting_edit_max_captcha_fails'),
                InlineKeyboardButton('✏️ Block Minutes', callback_data='adm_setting_edit_captcha_block_minutes'),
                InlineKeyboardButton('✏️ Rate Limit', callback_data='adm_setting_edit_rate_limit_orders'),
            )
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_settings'))
            text = (f"🔐 Security Settings\n\n"
                    f"Captcha: {'🟢 ON' if captcha_on else '🔴 OFF'}\n"
                    f"Force Join: {'🟢 ON' if force_on else '🔴 OFF'}\n"
                    f"Max Fails: {db.get_setting('max_captcha_fails','3')}\n"
                    f"Block: {db.get_setting('captcha_block_minutes','10')}min\n"
                    f"Rate Limit: {db.get_setting('rate_limit_orders','5')}/min")
            bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_set_security error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_toggle_captcha')
    def cb_toggle_captcha(call):
        try:
            if not is_admin(call.from_user.id): return
            current = db.get_setting('captcha_enabled', '1')
            db.set_setting('captcha_enabled', '0' if current == '1' else '1')
            bot.answer_callback_query(call.id, 'Updated!')
            cb_set_security(call)
        except Exception as e:
            logger.error(f'cb_toggle_captcha error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_toggle_force')
    def cb_toggle_force(call):
        try:
            if not is_admin(call.from_user.id): return
            current = db.get_setting('force_join_enabled', '0')
            db.set_setting('force_join_enabled', '0' if current == '1' else '1')
            bot.answer_callback_query(call.id, 'Updated!')
            cb_set_security(call)
        except Exception as e:
            logger.error(f'cb_toggle_force error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_set_maintenance')
    def cb_set_maintenance(call):
        try:
            if not is_admin(call.from_user.id): return
            is_on = db.get_setting('maintenance_mode', '0') == '1'
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=2)
            markup.add(
                InlineKeyboardButton('🔴 Turn Off' if is_on else '🟢 Turn On', callback_data='adm_maintenance_toggle'),
                InlineKeyboardButton('✏️ Edit Message', callback_data='adm_setting_edit_maintenance_msg'),
            )
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_settings'))
            text = (f"🛠️ Maintenance Mode\n\nStatus: {'🔴 ON' if is_on else '🟢 OFF'}\n\n"
                    f"Message:\n{db.get_setting('maintenance_msg', '')}")
            bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_set_maintenance error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_maintenance_toggle')
    def cb_maintenance_toggle(call):
        try:
            if not is_admin(call.from_user.id): return
            current = db.get_setting('maintenance_mode', '0')
            new_val = '0' if current == '1' else '1'
            db.set_setting('maintenance_mode', new_val)
            db.log_admin_action(call.from_user.id, f'maintenance_{"on" if new_val=="1" else "off"}', '')
            bot.answer_callback_query(call.id, '🛠️ Maintenance ON!' if new_val == '1' else '✅ Maintenance OFF!')
            cb_set_maintenance(call)
        except Exception as e:
            logger.error(f'cb_maintenance_toggle error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_set_transfer')
    def cb_set_transfer(call):
        try:
            if not is_admin(call.from_user.id): return
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=2)
            markup.add(
                InlineKeyboardButton('✏️ Min Transfer', callback_data='adm_setting_edit_min_transfer'),
                InlineKeyboardButton('✏️ Fee %', callback_data='adm_setting_edit_transfer_fee_pct'),
            )
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_settings'))
            text = (f"💸 Transfer Settings\n\n"
                    f"Min Transfer: {db.get_setting('min_transfer','100')} Z\n"
                    f"Fee: {db.get_setting('transfer_fee_pct','2')}%")
            bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_set_transfer error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_set_leaderboard')
    def cb_set_leaderboard(call):
        try:
            if not is_admin(call.from_user.id): return
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=2)
            markup.add(
                InlineKeyboardButton('🥇 1st Prize', callback_data='adm_setting_edit_leaderboard_prize_1'),
                InlineKeyboardButton('🥈 2nd Prize', callback_data='adm_setting_edit_leaderboard_prize_2'),
                InlineKeyboardButton('🥉 3rd Prize', callback_data='adm_setting_edit_leaderboard_prize_3'),
            )
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_settings'))
            text = (f"🏆 Leaderboard Settings\n\n"
                    f"1st Prize: {db.get_setting('leaderboard_prize_1','500')} Z\n"
                    f"2nd Prize: {db.get_setting('leaderboard_prize_2','250')} Z\n"
                    f"3rd Prize: {db.get_setting('leaderboard_prize_3','100')} Z\n"
                    f"Reset: Every Monday 00:00")
            bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_set_leaderboard error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_set_channels')
    def cb_set_channels(call):
        try:
            if not is_admin(call.from_user.id): return
            channels = db.get_all_force_channels()
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=2)
            for ch in channels:
                toggle = '🟢' if ch['is_enabled'] else '🔴'
                markup.add(InlineKeyboardButton(
                    f"{toggle} {ch['channel_name']}",
                    callback_data=f'adm_ch_toggle_{ch["id"]}'
                ))
            markup.add(InlineKeyboardButton('➕ Add Channel', callback_data='adm_ch_add'))
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_settings'))
            try:
                bot.edit_message_text("📢 Force Join Channels", call.message.chat.id, call.message.message_id,
                                      reply_markup=markup)
            except Exception:
                bot.send_message(call.from_user.id, "📢 Force Join Channels", reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_set_channels error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_ch_add')
    def cb_ch_add(call):
        try:
            if not is_admin(call.from_user.id): return
            cache.set_state(call.from_user.id, {'adm_adding_channel': True})
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id,
                             "📢 Enter channel in format:\n@username|Display Name\n\nExample: @mynews|My News Channel")
        except Exception as e:
            logger.error(f'cb_ch_add error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('adm_adding_channel')) and m.from_user.id in config.ADMIN_IDS)
    def handle_ch_add(message):
        try:
            admin_id = message.from_user.id
            cache.update_state(admin_id, 'adm_adding_channel', False)
            parts = message.text.strip().split('|')
            if len(parts) != 2:
                bot.send_message(admin_id, "❌ Invalid format. Use: @username|Name")
                return
            ch_id, ch_name = parts[0].strip(), parts[1].strip()
            db.get_conn().execute('INSERT INTO force_join_channels(channel_id,channel_name,is_enabled) VALUES(?,?,1)',
                                  (ch_id, ch_name))
            db.get_conn().commit()
            bot.send_message(admin_id, f"✅ Channel {ch_name} added!")
        except Exception as e:
            logger.error(f'handle_ch_add error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_ch_toggle_'))
    def cb_ch_toggle(call):
        try:
            if not is_admin(call.from_user.id): return
            ch_id = int(call.data.split('_')[-1])
            conn = db.get_conn()
            row = conn.execute('SELECT is_enabled FROM force_join_channels WHERE id=?', (ch_id,)).fetchone()
            if not row: return
            new_val = 0 if row[0] else 1
            conn.execute('UPDATE force_join_channels SET is_enabled=? WHERE id=?', (new_val, ch_id))
            conn.commit()
            bot.answer_callback_query(call.id, 'Updated!')
            cb_set_channels(call)
        except Exception as e:
            logger.error(f'cb_ch_toggle error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_setting_edit_'))
    def cb_setting_edit(call):
        try:
            if not is_admin(call.from_user.id): return
            key = call.data[len('adm_setting_edit_'):]
            current = db.get_setting(key, 'Not set')
            cache.set_state(call.from_user.id, {'adm_editing_setting_key': key, 'adm_waiting_setting_value': True})
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, f"✏️ Edit: {key}\n\nCurrent: {current}\n\nEnter new value:")
        except Exception as e:
            logger.error(f'cb_setting_edit error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('adm_waiting_setting_value')) and m.from_user.id in config.ADMIN_IDS)
    def handle_setting_value(message):
        try:
            admin_id = message.from_user.id
            state = cache.get_state(admin_id)
            key = state.get('adm_editing_setting_key')
            cache.update_state(admin_id, 'adm_waiting_setting_value', False)
            db.set_setting(key, message.text.strip())
            cache.delete_prefix(f'setting_{key}')
            db.log_admin_action(admin_id, f'update_setting_{key}', message.text.strip()[:50])
            bot.send_message(admin_id, f"✅ Setting '{key}' updated!")
        except Exception as e:
            logger.error(f'handle_setting_value error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_api_url')
    def cb_api_url(call):
        try:
            if not is_admin(call.from_user.id): return
            cache.set_state(call.from_user.id, {'adm_editing_setting_key': 'smm_api_url', 'adm_waiting_setting_value': True})
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, "✏️ Enter new SMM API URL:")
        except Exception as e:
            logger.error(f'cb_api_url error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_api_key')
    def cb_api_key(call):
        try:
            if not is_admin(call.from_user.id): return
            cache.set_state(call.from_user.id, {'adm_editing_setting_key': 'smm_api_key', 'adm_waiting_setting_value': True})
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, "🔑 Enter new SMM API Key:")
        except Exception as e:
            logger.error(f'cb_api_key error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_api_test')
    def cb_api_test(call):
        try:
            if not is_admin(call.from_user.id): return
            bot.answer_callback_query(call.id, '🔄 Testing...')
            import api_handler
            ok, info = api_handler.test_connection()
            if ok:
                bot.send_message(call.from_user.id, f"✅ API Connected!\nBalance/Credit: {info}")
            else:
                bot.send_message(call.from_user.id, f"❌ API Failed: {info}")
        except Exception as e:
            logger.error(f'cb_api_test error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_api_stats')
    def cb_api_stats(call):
        try:
            if not is_admin(call.from_user.id): return
            conn = db.get_conn()
            today_orders = conn.execute("SELECT COUNT(*) FROM orders WHERE date(created_at)=date('now') AND api_order_id IS NOT NULL").fetchone()[0]
            completed_today = conn.execute("SELECT COUNT(*) FROM orders WHERE date(updated_at)=date('now') AND status='Completed'").fetchone()[0]
            text = (f"📊 API Usage Stats\n\n"
                    f"Orders placed today: {today_orders}\n"
                    f"Completed today: {completed_today}")
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, text)
        except Exception as e:
            logger.error(f'cb_api_stats error: {e}')
