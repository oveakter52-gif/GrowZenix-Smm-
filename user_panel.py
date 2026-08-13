import logging
import random
import time
from datetime import datetime, timedelta
import telebot
import database as db
import cache
import keyboards as kb
from keyboards import BTN_ORDER_NOW, BTN_BACK_SERVICES, BTN_MAIN_MENU, BTN_CANCEL_ORDER, BTN_HOME
import messages as msg
from fonts import sc
import validators
import security
import notifier
import order_queue
import middlewares
import config

logger = logging.getLogger(__name__)

_SERVICE_BTNS = {BTN_ORDER_NOW, BTN_BACK_SERVICES, BTN_MAIN_MENU, BTN_CANCEL_ORDER, BTN_HOME}

def _get_platform_from_text(text: str):
    if not text:
        return None
    platforms = db.get_platforms(enabled_only=True)
    for p in platforms:
        if text == f"{p['emoji']} {sc(p['name'])}":
            return p['name']
    return None

def register_handlers(bot: telebot.TeleBot):

    @bot.message_handler(commands=['start'])
    def cmd_start(message):
        try:
            user = message.from_user
            user_id = user.id
            user_db = db.get_user(user_id)

            if user_db and user_db['is_banned']:
                ban_msg = db.get_setting('ban_message', sc('You are banned.'))
                bot.send_message(user_id, ban_msg)
                return

            if user_db:
                is_blocked, block_msg = middlewares.check_blocked(user_id)
                if is_blocked:
                    bot.send_message(user_id, block_msg)
                    return

            captcha_enabled = db.get_setting('captcha_enabled', '1') == '1'
            if captcha_enabled:
                correct, options = security.generate_captcha(user_id)
                cache.update_state(user_id, 'captcha_pending', True)
                params = message.text.split(' ')
                ref_param = params[1] if len(params) > 1 else None
                if ref_param:
                    cache.update_state(user_id, 'ref_param', ref_param)
                bot.send_message(
                    user_id,
                    f"🔐 {sc('Security Check!')}\n\n{sc('Select the correct emoji to continue:')}\n👉 {sc('Pick:')} <b>{correct}</b>",
                    parse_mode='HTML',
                    reply_markup=kb.captcha_kb(options, user_id)
                )
                return

            _post_captcha(bot, user_id, message, tg_user=user)
        except Exception as e:
            logger.error(f'cmd_start error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('captcha_'))
    def cb_captcha(call):
        try:
            parts = call.data.split('_', 2)
            uid = int(parts[1])
            answer = parts[2]
            if call.from_user.id != uid:
                return
            if security.verify_captcha(uid, answer):
                cache.update_state(uid, 'captcha_pending', False)
                bot.answer_callback_query(call.id, f'✅ {sc("Correct!")}')
                try:
                    bot.delete_message(call.message.chat.id, call.message.message_id)
                except Exception:
                    pass
                _post_captcha(bot, uid, call.message, tg_user=call.from_user)
            else:
                fails = security.apply_captcha_fail(uid)
                max_fails = int(db.get_setting('max_captcha_fails', '3'))
                remaining = max_fails - (fails or 1)
                if remaining <= 0:
                    bot.answer_callback_query(call.id, f'🚫 {sc("Too many fails! Blocked.")}')
                    bot.edit_message_text(sc('You are blocked for captcha fails. Try again later.'),
                                          call.message.chat.id, call.message.message_id)
                else:
                    bot.answer_callback_query(call.id, f'❌ {sc("Wrong!")} {remaining} {sc("attempts left.")}')
                    correct2, options2 = security.generate_captcha(uid)
                    try:
                        bot.edit_message_text(
                            f"❌ {sc('Wrong answer!')} {remaining} {sc('tries left.')}\n\n{sc('Pick:')} <b>{correct2}</b>",
                            call.message.chat.id, call.message.message_id,
                            parse_mode='HTML',
                            reply_markup=kb.captcha_kb(options2, uid)
                        )
                    except Exception:
                        pass
        except Exception as e:
            logger.error(f'cb_captcha error: {e}')

    def _post_captcha(bot_obj, user_id: int, message, tg_user=None):
        try:
            force_join = db.get_setting('force_join_enabled', '0') == '1'
            if force_join:
                channels = db.get_force_channels()
                if channels:
                    not_joined = []
                    for ch in channels:
                        try:
                            member = bot_obj.get_chat_member(ch['channel_id'], user_id)
                            if member.status in ('left', 'kicked'):
                                not_joined.append(ch)
                        except Exception:
                            not_joined.append(ch)
                    if not_joined:
                        cache.update_state(user_id, 'force_join_pending', True)
                        if tg_user:
                            cache.update_state(user_id, 'tg_first', tg_user.first_name or '')
                            cache.update_state(user_id, 'tg_last', tg_user.last_name or '')
                            cache.update_state(user_id, 'tg_uname', tg_user.username or '')
                        bot_obj.send_message(
                            user_id,
                            f"📢 {sc('Please join our channels to use the bot:')}",
                            reply_markup=kb.join_channels_kb(not_joined)
                        )
                        return
            _complete_start(bot_obj, user_id, message, tg_user=tg_user)
        except Exception as e:
            logger.error(f'_post_captcha error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'check_joined')
    def cb_check_joined(call):
        try:
            user_id = call.from_user.id
            channels = db.get_force_channels()
            not_joined = []
            for ch in channels:
                try:
                    member = bot.get_chat_member(ch['channel_id'], user_id)
                    if member.status in ('left', 'kicked'):
                        not_joined.append(ch)
                except Exception:
                    not_joined.append(ch)
            if not_joined:
                bot.answer_callback_query(call.id, f'❌ {sc("You have not joined all channels!")}')
            else:
                bot.answer_callback_query(call.id, f'✅ {sc("Verified!")}')
                try:
                    bot.delete_message(call.message.chat.id, call.message.message_id)
                except Exception:
                    pass
                db.mark_force_join_verified(user_id)
                _complete_start(bot, user_id, call.message, tg_user=call.from_user)
        except Exception as e:
            logger.error(f'cb_check_joined error: {e}')

    def _complete_start(bot_obj, user_id: int, message, tg_user=None):
        try:
            if tg_user is None and hasattr(message, 'from_user') and message.from_user:
                tg_user = message.from_user
            # fallback: recover from cache if stored during force-join flow
            state = cache.get_state(user_id)
            if tg_user is None:
                first = state.get('tg_first', '')
                last  = state.get('tg_last', '')
                uname = state.get('tg_uname', '')
                username  = uname or None
                full_name = f"{first} {last}".strip() or 'User'
            else:
                username  = tg_user.username or None
                full_name = f"{tg_user.first_name or ''} {tg_user.last_name or ''}".strip() or 'User'

            state = cache.get_state(user_id)
            ref_param = state.get('ref_param')
            referred_by = None
            if ref_param and ref_param.startswith('ref_'):
                try:
                    ref_id = int(ref_param[4:])
                    if ref_id != user_id and db.get_user(ref_id):
                        referred_by = ref_id
                except ValueError:
                    pass

            is_new = db.create_user(user_id, username, full_name, referred_by)
            cache.clear_state(user_id)

            if is_new and referred_by:
                _process_referral(bot_obj, user_id, referred_by, full_name)

            welcome_bonus = float(db.get_setting('welcome_bonus', '50'))
            bot_obj.send_message(
                user_id,
                msg.welcome(full_name),
                parse_mode='HTML',
                reply_markup=kb.main_menu_kb()
            )
            if is_new and welcome_bonus > 0:
                bot_obj.send_message(user_id,
                                     f"🎁 {sc('Welcome bonus:')} ⚡ {welcome_bonus} Z {sc('added!')}")
        except Exception as e:
            logger.error(f'_complete_start error: {e}')

    def _process_referral(bot_obj, new_user_id: int, referrer_id: int, new_user_name: str):
        try:
            conn = db.get_conn()
            l1_bonus = float(db.get_setting('referral_l1', '100'))
            db.add_balance(referrer_id, l1_bonus, f'Referral L1 bonus for {new_user_name}', 'referral')
            conn.execute('INSERT INTO referrals(referrer_id,referred_id,level,bonus_amount) VALUES(?,?,1,?)',
                         (referrer_id, new_user_id, l1_bonus))
            conn.execute('UPDATE users SET ref_count=ref_count+1 WHERE user_id=?', (referrer_id,))
            conn.commit()
            notifier.notify_referral_bonus(referrer_id, new_user_name, l1_bonus, 1)

            referrer = db.get_user(referrer_id)
            if referrer and referrer['referred_by']:
                l2_id = referrer['referred_by']
                l2_bonus = float(db.get_setting('referral_l2', '25'))
                db.add_balance(l2_id, l2_bonus, 'Referral L2 bonus', 'referral')
                conn.execute('INSERT INTO referrals(referrer_id,referred_id,level,bonus_amount) VALUES(?,?,2,?)',
                             (l2_id, new_user_id, l2_bonus))
                conn.commit()
                notifier.notify_referral_bonus(l2_id, new_user_name, l2_bonus, 2)

                l2_user = db.get_user(l2_id)
                if l2_user and l2_user['referred_by']:
                    l3_id = l2_user['referred_by']
                    l3_bonus = float(db.get_setting('referral_l3', '10'))
                    db.add_balance(l3_id, l3_bonus, 'Referral L3 bonus', 'referral')
                    conn.execute('INSERT INTO referrals(referrer_id,referred_id,level,bonus_amount) VALUES(?,?,3,?)',
                                 (l3_id, new_user_id, l3_bonus))
                    conn.commit()
        except Exception as e:
            logger.error(f'_process_referral error: {e}')

    @bot.message_handler(func=lambda m: m.text == '🌐 ꜱᴇʀᴠɪᴄᴇꜱ')
    def menu_services(message):
        try:
            ok, err = middlewares.gate(bot, message)
            if not ok:
                bot.send_message(message.from_user.id, err)
                return
            user_id = message.from_user.id
            cache.set_state(user_id, {'in_platform_select': True})
            bot.send_message(user_id,
                             f"🌐 {sc('Select a platform:')}",
                             reply_markup=kb.platforms_reply_kb())
        except Exception as e:
            logger.error(f'menu_services error: {e}')

    @bot.message_handler(func=lambda m: m.text == BTN_HOME and
                          bool(cache.get_state(m.from_user.id).get('in_platform_select')))
    def handle_platform_home(message):
        try:
            user_id = message.from_user.id
            cache.clear_state(user_id)
            user = db.get_user(user_id)
            name = user['full_name'] if user else sc('User')
            bot.send_message(user_id, msg.main_menu(name),
                             parse_mode='HTML', reply_markup=kb.main_menu_kb())
        except Exception as e:
            logger.error(f'handle_platform_home error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('in_platform_select'))
                          and m.text not in _SERVICE_BTNS)
    def handle_platform_select(message):
        try:
            user_id = message.from_user.id
            platform = _get_platform_from_text(message.text)
            if not platform:
                return
            services = db.get_services(platform=platform, enabled_only=True)
            if not services:
                bot.send_message(user_id,
                                 f"❌ {sc('No services available for this platform.')}",
                                 reply_markup=kb.platforms_reply_kb())
                return
            cache.set_state(user_id, {'in_platform_select': False, 'service_platform': platform})
            bot.send_message(user_id,
                             f"🌐 {sc(platform)} {sc('Services:')}",
                             reply_markup=kb.services_kb(platform))
        except Exception as e:
            logger.error(f'handle_platform_select error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('services_'))
    def cb_services_page(call):
        try:
            parts = call.data.split('_')
            platform = parts[1]
            page = int(parts[2])
            bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id,
                                          reply_markup=kb.services_kb(platform, page))
        except Exception as e:
            logger.error(f'cb_services_page error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'back_platforms')
    def cb_back_platforms(call):
        try:
            user_id = call.from_user.id
            try:
                bot.delete_message(call.message.chat.id, call.message.message_id)
            except Exception:
                pass
            cache.set_state(user_id, {'in_platform_select': True})
            bot.send_message(user_id,
                             f"🌐 {sc('Select a platform:')}",
                             reply_markup=kb.platforms_reply_kb())
        except Exception as e:
            logger.error(f'cb_back_platforms error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('service_') and not c.data.startswith('services_'))
    def cb_select_service(call):
        try:
            svc_id = int(call.data.split('_')[1])
            svc = db.get_service(svc_id)
            if not svc:
                bot.answer_callback_query(call.id, f'❌ {sc("Service not found.")}')
                return
            cache.set_state(call.from_user.id, {
                'selected_service': svc_id,
                'service_selected': True,
                'service_platform': svc['platform'],
            })
            bot.answer_callback_query(call.id)
            bot.send_message(
                call.from_user.id,
                msg.service_card(svc),
                parse_mode='HTML',
                reply_markup=kb.service_selected_kb()
            )
        except Exception as e:
            logger.error(f'cb_select_service error: {e}')

    @bot.message_handler(func=lambda m: m.text == BTN_ORDER_NOW)
    def handle_order_now(message):
        try:
            user_id = message.from_user.id
            ok, err = middlewares.gate(bot, message)
            if not ok:
                bot.send_message(user_id, err, reply_markup=kb.main_menu_kb())
                return
            state = cache.get_state(user_id)
            svc_id = state.get('selected_service')
            svc = db.get_service(svc_id) if svc_id else None
            if not svc:
                bot.send_message(user_id,
                                 f"❌ {sc('Session expired. Please select a service again.')}",
                                 reply_markup=kb.main_menu_kb())
                cache.clear_state(user_id)
                return
            cache.update_state(user_id, 'service_selected', False)
            cache.update_state(user_id, 'waiting_link', True)
            bot.send_message(
                user_id,
                f"🔗 {sc('Send the')} <b>{sc(svc['platform'])}</b> {sc('link for your order:')}\n\n"
                f"📌 {sc('Service:')} {sc(svc['name'])}",
                parse_mode='HTML',
                reply_markup=kb.order_input_kb()
            )
        except Exception as e:
            logger.error(f'handle_order_now error: {e}')

    @bot.message_handler(func=lambda m: m.text == BTN_BACK_SERVICES)
    def handle_back_services(message):
        try:
            user_id = message.from_user.id
            cache.set_state(user_id, {'in_platform_select': True})
            bot.send_message(user_id,
                             f"🌐 {sc('Select a platform:')}",
                             reply_markup=kb.platforms_reply_kb())
        except Exception as e:
            logger.error(f'handle_back_services error: {e}')

    @bot.message_handler(func=lambda m: m.text == BTN_MAIN_MENU)
    def handle_main_menu_btn(message):
        try:
            user_id = message.from_user.id
            cache.clear_state(user_id)
            user = db.get_user(user_id)
            name = user['full_name'] if user else sc('User')
            bot.send_message(user_id,
                             msg.main_menu(name),
                             parse_mode='HTML',
                             reply_markup=kb.main_menu_kb())
        except Exception as e:
            logger.error(f'handle_main_menu_btn error: {e}')

    @bot.message_handler(func=lambda m: m.text == BTN_CANCEL_ORDER and (
        bool(cache.get_state(m.from_user.id).get('waiting_link')) or
        bool(cache.get_state(m.from_user.id).get('waiting_qty'))
    ))
    def handle_cancel_order(message):
        try:
            user_id = message.from_user.id
            cache.clear_state(user_id)
            bot.send_message(user_id,
                             f"❌ {sc('Order cancelled.')}",
                             reply_markup=kb.main_menu_kb())
        except Exception as e:
            logger.error(f'handle_cancel_order error: {e}')

    @bot.message_handler(func=lambda m: (
        bool(cache.get_state(m.from_user.id).get('waiting_link')) and
        m.text not in _SERVICE_BTNS
    ))
    def handle_order_link(message):
        try:
            user_id = message.from_user.id
            state = cache.get_state(user_id)
            svc_id = state.get('selected_service')
            svc = db.get_service(svc_id) if svc_id else None
            if not svc:
                bot.send_message(user_id,
                                 f"❌ {sc('Session expired. Please select a service again.')}",
                                 reply_markup=kb.main_menu_kb())
                cache.clear_state(user_id)
                return
            link = message.text.strip()
            ok, err = validators.validate_url(link, svc['platform'])
            if not ok:
                bot.send_message(user_id,
                                 f"❌ {sc(err)}\n{sc('Please send a valid link:')}",
                                 reply_markup=kb.order_input_kb())
                return
            existing = db.get_conn().execute(
                "SELECT order_id FROM orders WHERE user_id=? AND link=? AND status IN ('Pending','In progress')",
                (user_id, link)
            ).fetchone()
            if existing:
                bot.send_message(user_id,
                                 f"⚠️ {sc('You already have an active order for this link.')}",
                                 reply_markup=kb.order_input_kb())
                return
            cache.update_state(user_id, 'waiting_link', False)
            cache.update_state(user_id, 'order_link', link)
            cache.update_state(user_id, 'waiting_qty', True)
            bot.send_message(
                user_id,
                f"✅ {sc('Link accepted!')}\n\n"
                f"🔢 {sc('Enter quantity')} ({sc('min:')} {svc['min_qty']:,}, {sc('max:')} {svc['max_qty']:,}):",
                reply_markup=kb.order_input_kb()
            )
        except Exception as e:
            logger.error(f'handle_order_link error: {e}')

    @bot.message_handler(func=lambda m: (
        bool(cache.get_state(m.from_user.id).get('waiting_qty')) and
        m.text not in _SERVICE_BTNS
    ))
    def handle_order_qty(message):
        try:
            user_id = message.from_user.id
            state = cache.get_state(user_id)
            svc_id = state.get('selected_service')
            svc = db.get_service(svc_id) if svc_id else None
            if not svc:
                cache.clear_state(user_id)
                bot.send_message(user_id, f"❌ {sc('Session expired.')}", reply_markup=kb.main_menu_kb())
                return
            ok, result = validators.validate_quantity(message.text, svc['min_qty'], svc['max_qty'])
            if not ok:
                bot.send_message(
                    user_id,
                    f"❌ {sc(result)}\n{sc('Enter quantity')} ({svc['min_qty']:,} - {svc['max_qty']:,}):",
                    reply_markup=kb.order_input_kb()
                )
                return
            qty = result
            user = db.get_user(user_id)
            level = user['level'] if user else 'Bronze'
            discount = db.get_level_discount(level)
            base_cost = svc['price_per_unit'] * qty / 1000
            cost = base_cost * (1 - discount / 100)
            cache.update_state(user_id, 'order_qty', qty)
            cache.update_state(user_id, 'order_cost', cost)
            cache.update_state(user_id, 'waiting_qty', False)
            link = state.get('order_link', '')
            bot.send_message(
                user_id,
                msg.order_summary(svc, link, qty, cost, discount),
                parse_mode='HTML',
                reply_markup=kb.order_confirm_kb(svc_id)
            )
            bot.send_message(user_id, f"👆 {sc('Confirm or cancel above.')}", reply_markup=kb.main_menu_kb())
        except Exception as e:
            logger.error(f'handle_order_qty error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('order_confirm_'))
    def cb_order_confirm(call):
        try:
            user_id = call.from_user.id
            ok, err = middlewares.gate(bot, call)
            if not ok:
                bot.answer_callback_query(call.id, err)
                return
            rate_ok = security.check_rate_limit(user_id, int(db.get_setting('rate_limit_orders', '5')))
            if not rate_ok:
                bot.answer_callback_query(call.id, f'⚠️ {sc("Too many orders. Wait a minute.")}')
                return
            svc_id = int(call.data.split('_')[2])
            state = cache.get_state(user_id)
            svc = db.get_service(svc_id)
            if not svc:
                bot.answer_callback_query(call.id, f'❌ {sc("Service not found.")}')
                return
            link = state.get('order_link', '')
            qty = state.get('order_qty', 0)
            cost = state.get('order_cost', 0)
            user = db.get_user(user_id)
            if not user or user['balance'] < cost:
                needed = cost - (user['balance'] if user else 0)
                bot.answer_callback_query(call.id,
                                          f'❌ {sc("Insufficient balance. Need")} ⚡{needed:.2f} Z {sc("more.")}')
                bot.send_message(
                    user_id,
                    f"❌ {sc('Insufficient balance.')}\n{sc('You need')} ⚡ {needed:.2f} Z {sc('more.')}\n\n"
                    f"{sc('Use')} ⚡ {sc('Wallet to add balance.')}",
                    reply_markup=kb.main_menu_kb()
                )
                return
            ok_deduct = db.deduct_balance(user_id, cost, f'Order: {svc["name"]}')
            if not ok_deduct:
                bot.answer_callback_query(call.id, f'❌ {sc("Balance error.")}')
                return
            order_id = db.create_order(user_id, svc['platform'], svc['name'],
                                       svc['api_service_id'], link, qty, cost)
            cache.clear_state(user_id)
            order_queue.enqueue(order_id, user_id, svc['api_service_id'], link, qty)
            _check_level_up(user_id)
            bot.answer_callback_query(call.id, f'✅ {sc("Order placed!")}')
            bot.edit_message_text(
                msg.order_placed(order_id, svc['name'], cost),
                call.message.chat.id, call.message.message_id,
                parse_mode='HTML'
            )
        except Exception as e:
            logger.error(f'cb_order_confirm error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'order_cancel')
    def cb_order_cancel(call):
        try:
            cache.clear_state(call.from_user.id)
            bot.answer_callback_query(call.id, f'❌ {sc("Order cancelled.")}')
            bot.edit_message_text(f"❌ {sc('Order cancelled.')}",
                                  call.message.chat.id, call.message.message_id)
        except Exception as e:
            logger.error(f'cb_order_cancel error: {e}')

    def _check_level_up(user_id: int):
        try:
            user = db.get_user(user_id)
            if not user:
                return
            new_level = db.compute_level(user['completed_orders'])
            if new_level != user['level']:
                db.update_user(user_id, level=new_level)
                discount = db.get_level_discount(new_level)
                notifier.notify_level_up(user_id, new_level, discount)
        except Exception as e:
            logger.error(f'_check_level_up error: {e}')

    @bot.message_handler(func=lambda m: m.text == '👤 ᴘʀᴏғɪʟᴇ')
    def menu_profile(message):
        try:
            ok, err = middlewares.gate(bot, message)
            if not ok:
                bot.send_message(message.from_user.id, err)
                return
            user_id = message.from_user.id
            user = db.get_user(user_id)
            if not user:
                bot.send_message(user_id, f"{sc('Please use /start first.')}")
                return
            bot.send_message(user_id, msg.profile_card(user), parse_mode='HTML',
                             reply_markup=kb.profile_kb(user_id))
        except Exception as e:
            logger.error(f'menu_profile error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('my_orders_'))
    def cb_my_orders(call):
        try:
            page = int(call.data.split('_')[-1])
            user_id = call.from_user.id
            orders, total = db.get_orders(user_id=user_id, page=page)
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=1)
            if not orders:
                text = f"📦 {sc('My Orders')}\n\n😔 {sc('No orders yet.')}"
                markup.add(InlineKeyboardButton(f'🔙 {sc("Back")}', callback_data='profile_back'))
                try:
                    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
                except Exception:
                    bot.send_message(user_id, text, reply_markup=markup)
                return
            pages = max(1, (total + 9) // 10)
            for o in orders:
                oid = f"#NX-{o['order_id']:05d}"
                markup.add(InlineKeyboardButton(
                    f"{oid} — {sc(o['service_name'][:18])} — {sc(o['status'])}",
                    callback_data=f"view_order_{o['order_id']}_{page}"
                ))
            nav = []
            if page > 1:
                nav.append(InlineKeyboardButton('◀️', callback_data=f'my_orders_{page-1}'))
            nav.append(InlineKeyboardButton(f'{page}/{pages}', callback_data='noop'))
            if page < pages:
                nav.append(InlineKeyboardButton('▶️', callback_data=f'my_orders_{page+1}'))
            if nav:
                markup.row(*nav)
            markup.add(InlineKeyboardButton(f'🔙 {sc("Back")}', callback_data='profile_back'))
            text = f"📦 {sc('My Orders')} ({sc('Page')} {page}/{pages}, {sc('Total:')} {total})"
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
            except Exception:
                bot.send_message(user_id, text, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_my_orders error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('view_order_'))
    def cb_view_order(call):
        try:
            parts = call.data.split('_')
            order_id = int(parts[2])
            back_page = int(parts[3]) if len(parts) > 3 else 1
            user_id = call.from_user.id
            order = db.get_order(order_id)
            if not order or order['user_id'] != user_id:
                bot.answer_callback_query(call.id, f'❌ {sc("Order not found.")}')
                return
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup()
            markup.add(InlineKeyboardButton(f'🔙 {sc("Back")}', callback_data=f'my_orders_{back_page}'))
            bot.edit_message_text(msg.order_card(order), call.message.chat.id, call.message.message_id,
                                  parse_mode='HTML', reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_view_order error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('my_txs_'))
    def cb_my_txs(call):
        try:
            page = int(call.data.split('_')[-1])
            user_id = call.from_user.id
            txs, total = db.get_transactions(user_id, page=page)
            pages = max(1, (total + 9) // 10)
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=1)
            lines = []
            for t in txs:
                sign = '+' if t['type'] not in ('debit',) else '-'
                lines.append(f"{sign}⚡{t['amount']:.1f} | {sc(t['description'][:20])} | {str(t['created_at'])[:10]}")
            nav = []
            if page > 1:
                nav.append(InlineKeyboardButton('◀️', callback_data=f'my_txs_{page-1}'))
            nav.append(InlineKeyboardButton(f'{page}/{pages}', callback_data='noop'))
            if page < pages:
                nav.append(InlineKeyboardButton('▶️', callback_data=f'my_txs_{page+1}'))
            if nav:
                markup.row(*nav)
            markup.add(InlineKeyboardButton(f'🔙 {sc("Back")}', callback_data='profile_back'))
            text = (f"💸 {sc('Transactions')} ({sc('Page')} {page}/{pages}):\n\n" + '\n'.join(lines)
                    if lines else sc('No transactions.'))
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
            except Exception:
                bot.send_message(user_id, text, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_my_txs error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'my_rank')
    def cb_my_rank(call):
        try:
            user_id = call.from_user.id
            r1 = db.get_user_rank(user_id, 'refs')
            r2 = db.get_user_rank(user_id, 'spend')
            r3 = db.get_user_rank(user_id, 'orders')
            text = (f"🏆 {sc('Your Global Ranks:')}\n\n"
                    f"👥 {sc('By Referrals:')} #{r1}\n"
                    f"💰 {sc('By Spending:')} #{r2}\n"
                    f"📦 {sc('By Orders:')} #{r3}")
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup()
            markup.add(InlineKeyboardButton(f'🔙 {sc("Back")}', callback_data='profile_back'))
            bot.answer_callback_query(call.id)
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
            except Exception:
                bot.send_message(user_id, text, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_my_rank error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'profile_back')
    def cb_profile_back(call):
        try:
            user_id = call.from_user.id
            user = db.get_user(user_id)
            if not user:
                return
            try:
                bot.edit_message_text(msg.profile_card(user), call.message.chat.id, call.message.message_id,
                                      parse_mode='HTML', reply_markup=kb.profile_kb(user_id))
            except Exception:
                bot.send_message(user_id, msg.profile_card(user), parse_mode='HTML',
                                 reply_markup=kb.profile_kb(user_id))
        except Exception as e:
            logger.error(f'cb_profile_back error: {e}')

    @bot.message_handler(func=lambda m: m.text == '⚡ ᴡᴀʟʟᴇᴛ')
    def menu_wallet(message):
        try:
            ok, err = middlewares.gate(bot, message)
            if not ok:
                bot.send_message(message.from_user.id, err)
                return
            user_id = message.from_user.id
            user = db.get_user(user_id)
            if not user:
                bot.send_message(user_id, f"{sc('Use /start first.')}")
                return
            bot.send_message(user_id, msg.wallet_card(user), parse_mode='HTML', reply_markup=kb.wallet_kb())
        except Exception as e:
            logger.error(f'menu_wallet error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'wallet_add')
    def cb_wallet_add(call):
        try:
            user_id = call.from_user.id
            cache.set_state(user_id, {'waiting_add_amount': True})
            bot.answer_callback_query(call.id)
            bot.send_message(user_id,
                             f"💰 {sc('Enter the amount you want to add (minimum 1):')}")
        except Exception as e:
            logger.error(f'cb_wallet_add error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('waiting_add_amount')))
    def handle_add_amount(message):
        try:
            user_id = message.from_user.id
            ok, result = validators.validate_amount(message.text, 1)
            if not ok:
                bot.send_message(user_id, f"❌ {sc(str(result))}")
                return
            cache.update_state(user_id, 'waiting_add_amount', False)
            cache.update_state(user_id, 'add_amount', result)
            cache.update_state(user_id, 'waiting_add_screenshot', True)
            bot.send_message(user_id,
                             f"📸 {sc('Please send a screenshot of your payment for')} ⚡ {result} Z:")
        except Exception as e:
            logger.error(f'handle_add_amount error: {e}')

    @bot.message_handler(content_types=['photo'],
                         func=lambda m: bool(cache.get_state(m.from_user.id).get('waiting_add_screenshot')))
    def handle_add_screenshot(message):
        try:
            user_id = message.from_user.id
            state = cache.get_state(user_id)
            amount = state.get('add_amount', 0)
            photo_id = message.photo[-1].file_id
            conn = db.get_conn()
            cur = conn.execute('INSERT INTO balance_requests(user_id,amount,screenshot) VALUES(?,?,?)',
                               (user_id, amount, photo_id))
            conn.commit()
            req_id = cur.lastrowid
            cache.clear_state(user_id)
            user = db.get_user(user_id)
            name = user['full_name'] if user else str(user_id)
            for admin_id in config.ADMIN_IDS:
                notifier.notify_admin_balance_request(admin_id, user_id, name, amount, req_id, photo_id)
            bot.send_message(
                user_id,
                f"✅ {sc('Balance request submitted!')}\n"
                f"💰 {sc('Amount:')} ⚡ {amount} Z\n"
                f"{sc('You will be notified once reviewed.')}",
                reply_markup=kb.main_menu_kb()
            )
        except Exception as e:
            logger.error(f'handle_add_screenshot error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'wallet_redeem')
    def cb_wallet_redeem(call):
        try:
            user_id = call.from_user.id
            cache.set_state(user_id, {'waiting_gift_code': True})
            bot.answer_callback_query(call.id)
            bot.send_message(user_id, f"🎁 {sc('Enter your gift code:')}")
        except Exception as e:
            logger.error(f'cb_wallet_redeem error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('waiting_gift_code')))
    def handle_gift_code(message):
        try:
            user_id = message.from_user.id
            code = message.text.strip().upper()
            conn = db.get_conn()
            gift = conn.execute('SELECT * FROM gift_codes WHERE code=? AND is_active=1', (code,)).fetchone()
            if not gift:
                bot.send_message(user_id, f"❌ {sc('Invalid or inactive code.')}")
                cache.clear_state(user_id)
                return
            if gift['expires_at']:
                try:
                    if datetime.now() > datetime.fromisoformat(gift['expires_at']):
                        bot.send_message(user_id, f"❌ {sc('This code has expired.')}")
                        cache.clear_state(user_id)
                        return
                except Exception:
                    pass
            if gift['used_count'] >= gift['max_uses']:
                bot.send_message(user_id, f"❌ {sc('This code has reached its usage limit.')}")
                cache.clear_state(user_id)
                return
            existing = conn.execute('SELECT id FROM code_redemptions WHERE code_id=? AND user_id=?',
                                    (gift['id'], user_id)).fetchone()
            if existing:
                bot.send_message(user_id, f"❌ {sc('You have already redeemed this code.')}")
                cache.clear_state(user_id)
                return
            conn.execute('INSERT INTO code_redemptions(code_id,user_id) VALUES(?,?)', (gift['id'], user_id))
            conn.execute('UPDATE gift_codes SET used_count=used_count+1 WHERE id=?', (gift['id'],))
            conn.commit()
            db.add_balance(user_id, gift['amount'], f'Gift code: {code}', 'gift')
            cache.clear_state(user_id)
            notifier.notify_gift_redeemed(user_id, gift['amount'], code)
        except Exception as e:
            logger.error(f'handle_gift_code error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'wallet_transfer')
    def cb_wallet_transfer(call):
        try:
            user_id = call.from_user.id
            cache.set_state(user_id, {'waiting_transfer_id': True})
            bot.answer_callback_query(call.id)
            bot.send_message(user_id, f"💸 {sc('Enter the receiver Telegram User ID:')}")
        except Exception as e:
            logger.error(f'cb_wallet_transfer error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('waiting_transfer_id')))
    def handle_transfer_id(message):
        try:
            user_id = message.from_user.id
            try:
                recv_id = int(message.text.strip())
            except ValueError:
                bot.send_message(user_id, f"❌ {sc('Invalid user ID.')}")
                return
            if recv_id == user_id:
                bot.send_message(user_id, f"❌ {sc('Cannot transfer to yourself.')}")
                return
            recv = db.get_user(recv_id)
            if not recv:
                bot.send_message(user_id, f"❌ {sc('User not found.')}")
                return
            min_transfer = float(db.get_setting('min_transfer', '100'))
            cache.update_state(user_id, 'waiting_transfer_id', False)
            cache.update_state(user_id, 'transfer_recv_id', recv_id)
            cache.update_state(user_id, 'waiting_transfer_amount', True)
            bot.send_message(
                user_id,
                f"✅ {sc('Receiver:')} {sc(recv['full_name'])}\n"
                f"💸 {sc('Enter amount to transfer (min:')} {min_transfer} Z):"
            )
        except Exception as e:
            logger.error(f'handle_transfer_id error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('waiting_transfer_amount')))
    def handle_transfer_amount(message):
        try:
            user_id = message.from_user.id
            state = cache.get_state(user_id)
            min_transfer = float(db.get_setting('min_transfer', '100'))
            ok, amount = validators.validate_amount(message.text, min_transfer)
            if not ok:
                bot.send_message(user_id, f"❌ {sc(str(amount))}")
                return
            fee_pct = float(db.get_setting('transfer_fee_pct', '2'))
            fee = amount * fee_pct / 100
            total_deduct = amount + fee
            user = db.get_user(user_id)
            if not user or user['balance'] < total_deduct:
                bot.send_message(
                    user_id,
                    f"❌ {sc('Insufficient balance. Need')} ⚡ {total_deduct:.2f} Z "
                    f"({sc('includes')} {fee:.2f} Z {sc('fee.')})."
                )
                return
            recv_id = state.get('transfer_recv_id')
            recv = db.get_user(recv_id)
            cache.update_state(user_id, 'waiting_transfer_amount', False)
            cache.update_state(user_id, 'transfer_amount', amount)
            cache.update_state(user_id, 'transfer_fee', fee)
            bot.send_message(
                user_id,
                f"💸 {sc('Transfer Summary:')}\n\n"
                f"{sc('To:')} {sc(recv['full_name'])}\n"
                f"{sc('Amount:')} ⚡ {amount:.2f} Z\n"
                f"{sc('Fee')} ({fee_pct}%): ⚡ {fee:.2f} Z\n"
                f"{sc('Total:')} ⚡ {total_deduct:.2f} Z",
                reply_markup=kb.transfer_confirm_kb(recv_id, amount, fee)
            )
        except Exception as e:
            logger.error(f'handle_transfer_amount error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('transfer_confirm_'))
    def cb_transfer_confirm(call):
        try:
            user_id = call.from_user.id
            state = cache.get_state(user_id)
            parts = call.data.split('_')
            recv_id = int(parts[2])
            amount = state.get('transfer_amount', float(parts[3]))
            fee = state.get('transfer_fee', 0)
            total_deduct = amount + fee
            user = db.get_user(user_id)
            if not user or user['balance'] < total_deduct:
                bot.answer_callback_query(call.id, f'❌ {sc("Insufficient balance.")}')
                return
            recv = db.get_user(recv_id)
            if not recv:
                bot.answer_callback_query(call.id, f'❌ {sc("Receiver not found.")}')
                return
            ok = db.deduct_balance(user_id, total_deduct, f'Transfer to {recv["full_name"]}')
            if not ok:
                bot.answer_callback_query(call.id, f'❌ {sc("Transfer failed.")}')
                return
            db.add_balance(recv_id, amount, f'Transfer from {user["full_name"]}', 'transfer')
            cache.clear_state(user_id)
            bot.answer_callback_query(call.id, f'✅ {sc("Transfer successful!")}')
            bot.edit_message_text(
                f"✅ {sc('Transferred')} ⚡ {amount:.2f} Z {sc('to')} {sc(recv['full_name'])}!",
                call.message.chat.id, call.message.message_id
            )
            notifier.notify_transfer_sent(user_id, recv['full_name'], amount, fee)
            notifier.notify_transfer_received(recv_id, user['full_name'], amount)
        except Exception as e:
            logger.error(f'cb_transfer_confirm error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'transfer_cancel')
    def cb_transfer_cancel(call):
        try:
            cache.clear_state(call.from_user.id)
            bot.answer_callback_query(call.id, f'❌ {sc("Transfer cancelled.")}')
            bot.edit_message_text(f"❌ {sc('Transfer cancelled.')}",
                                  call.message.chat.id, call.message.message_id)
        except Exception as e:
            logger.error(f'cb_transfer_cancel error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('wallet_history_'))
    def cb_wallet_history(call):
        try:
            page = int(call.data.split('_')[-1])
            user_id = call.from_user.id
            txs, total = db.get_transactions(user_id, page=page)
            pages = max(1, (total + 9) // 10)
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=3)
            lines = []
            for t in txs:
                sign = '+' if t['type'] not in ('debit',) else '-'
                lines.append(f"{sign}⚡{t['amount']:.1f} {sc(t['description'][:16])} {str(t['created_at'])[:10]}")
            nav = []
            if page > 1:
                nav.append(InlineKeyboardButton('◀️', callback_data=f'wallet_history_{page-1}'))
            nav.append(InlineKeyboardButton(f'{page}/{pages}', callback_data='noop'))
            if page < pages:
                nav.append(InlineKeyboardButton('▶️', callback_data=f'wallet_history_{page+1}'))
            if nav:
                markup.row(*nav)
            markup.add(InlineKeyboardButton(f'🔙 {sc("Back")}', callback_data='wallet_back'))
            text = (f"💸 {sc('Transaction History')} ({sc('Page')} {page}/{pages}):\n\n" + '\n'.join(lines)
                    if lines else f"{sc('No transactions yet.')}")
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
            except Exception:
                bot.send_message(user_id, text, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_wallet_history error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'wallet_back')
    def cb_wallet_back(call):
        try:
            user_id = call.from_user.id
            user = db.get_user(user_id)
            if not user:
                return
            try:
                bot.edit_message_text(msg.wallet_card(user), call.message.chat.id, call.message.message_id,
                                      parse_mode='HTML', reply_markup=kb.wallet_kb())
            except Exception:
                bot.send_message(user_id, msg.wallet_card(user), parse_mode='HTML', reply_markup=kb.wallet_kb())
        except Exception as e:
            logger.error(f'cb_wallet_back error: {e}')

    @bot.message_handler(func=lambda m: m.text == '👫 ʀᴇғᴇʀʀᴀʟ')
    def menu_referral(message):
        try:
            ok, err = middlewares.gate(bot, message)
            if not ok:
                bot.send_message(message.from_user.id, err)
                return
            user_id = message.from_user.id
            user = db.get_user(user_id)
            if not user:
                bot.send_message(user_id, f"{sc('Use /start first.')}")
                return
            me = bot.get_me()
            ref_link = f"https://t.me/{me.username}?start=ref_{user_id}"
            bot.send_message(user_id, msg.referral_card(user, me.username),
                             parse_mode='HTML', reply_markup=kb.referral_kb(ref_link))
        except Exception as e:
            logger.error(f'menu_referral error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'ref_back')
    def cb_ref_back(call):
        try:
            user_id = call.from_user.id
            user = db.get_user(user_id)
            if not user:
                return
            me = bot.get_me()
            ref_link = f"https://t.me/{me.username}?start=ref_{user_id}"
            try:
                bot.edit_message_text(msg.referral_card(user, me.username),
                                      call.message.chat.id, call.message.message_id,
                                      parse_mode='HTML',
                                      reply_markup=kb.referral_kb(ref_link))
            except Exception:
                bot.send_message(user_id, msg.referral_card(user, me.username),
                                 parse_mode='HTML', reply_markup=kb.referral_kb(ref_link))
        except Exception as e:
            logger.error(f'cb_ref_back error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('ref_team_'))
    def cb_ref_team(call):
        try:
            page = int(call.data.split('_')[-1])
            user_id = call.from_user.id
            conn = db.get_conn()
            total = conn.execute('SELECT COUNT(*) FROM referrals WHERE referrer_id=? AND level=1', (user_id,)).fetchone()[0]
            pages = max(1, (total + 9) // 10)
            offset = (page - 1) * 10
            refs = conn.execute('''SELECT u.full_name, u.username, u.join_date, u.level
                                   FROM referrals r JOIN users u ON r.referred_id=u.user_id
                                   WHERE r.referrer_id=? AND r.level=1
                                   ORDER BY r.created_at DESC LIMIT 10 OFFSET ?''', (user_id, offset)).fetchall()
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=3)
            lines = []
            for r in refs:
                name = sc(str(r['full_name'] or r['username'] or 'Unknown'))
                lines.append(f"👤 {name} | {sc(r['level'])} | {str(r['join_date'])[:10]}")
            if not lines:
                markup.add(InlineKeyboardButton(f'🔙 {sc("Back")}', callback_data='ref_back'))
                text = f"👥 {sc('My Team')}\n\n😔 {sc('No referrals yet. Share your link to invite friends!')}"
            else:
                nav = []
                if page > 1:
                    nav.append(InlineKeyboardButton('◀️', callback_data=f'ref_team_{page-1}'))
                nav.append(InlineKeyboardButton(f'{page}/{pages}', callback_data='noop'))
                if page < pages:
                    nav.append(InlineKeyboardButton('▶️', callback_data=f'ref_team_{page+1}'))
                if nav:
                    markup.row(*nav)
                markup.add(InlineKeyboardButton(f'🔙 {sc("Back")}', callback_data='ref_back'))
                text = (f"👥 {sc('My Team')} ({sc('Page')} {page}/{pages}, {sc('Total:')} {total}):\n\n"
                        + '\n'.join(lines))
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
            except Exception:
                bot.send_message(user_id, text, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_ref_team error: {e}')

    @bot.message_handler(func=lambda m: m.text == '🏆 ʟᴇᴀᴅᴇʀʙᴏᴀʀᴅ')
    def menu_leaderboard(message):
        try:
            ok, err = middlewares.gate(bot, message)
            if not ok:
                bot.send_message(message.from_user.id, err)
                return
            _show_leaderboard(bot, message.from_user.id, 'refs', 1, send=True)
        except Exception as e:
            logger.error(f'menu_leaderboard error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('leaderboard_'))
    def cb_leaderboard(call):
        try:
            parts = call.data.split('_')
            tab = parts[1]
            page = int(parts[2]) if len(parts) > 2 else 1
            _show_leaderboard(bot, call.from_user.id, tab, page, call=call)
        except Exception as e:
            logger.error(f'cb_leaderboard error: {e}')

    def _show_leaderboard(bot_obj, user_id, tab, page, send=False, call=None):
        try:
            rows = db.get_leaderboard(by=tab, limit=10)
            text = msg.leaderboard_card(rows, tab, page)
            markup = kb.leaderboard_kb(tab, page)
            if send:
                bot_obj.send_message(user_id, text, parse_mode='HTML', reply_markup=markup)
            elif call:
                try:
                    bot_obj.edit_message_text(text, call.message.chat.id, call.message.message_id,
                                              parse_mode='HTML', reply_markup=markup)
                except Exception:
                    bot_obj.send_message(user_id, text, parse_mode='HTML', reply_markup=markup)
        except Exception as e:
            logger.error(f'_show_leaderboard error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'leaderboard_close')
    def cb_leaderboard_close(call):
        try:
            bot.answer_callback_query(call.id)
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception as e:
            logger.error(f'cb_leaderboard_close error: {e}')

    @bot.message_handler(func=lambda m: m.text == '🎰 ᴅᴀɪʟʏ ꜱᴘɪɴ')
    def menu_spin(message):
        try:
            ok, err = middlewares.gate(bot, message)
            if not ok:
                bot.send_message(message.from_user.id, err)
                return
            user_id = message.from_user.id
            if db.get_setting('spin_enabled', '1') != '1':
                bot.send_message(user_id, f"🎰 {sc('Daily spin is currently disabled.')}")
                return
            user = db.get_user(user_id)
            if not user:
                bot.send_message(user_id, f"{sc('Use /start first.')}")
                return
            cooldown = int(db.get_setting('spin_cooldown_hours', '24'))
            if user['spin_last_used']:
                try:
                    last = datetime.fromisoformat(user['spin_last_used'])
                    diff = (datetime.now() - last).total_seconds()
                    if diff < cooldown * 3600:
                        remaining = int(cooldown * 3600 - diff)
                        h = remaining // 3600
                        m = (remaining % 3600) // 60
                        bot.send_message(user_id,
                                         f"⏳ {sc('Next spin available in')} {h}h {m}m")
                        return
                except Exception:
                    pass
            bot.send_message(
                user_id,
                f"🎰 {sc('Ready to spin?')}\n\n{sc('Press the button below!')}",
                reply_markup=kb.spin_kb()
            )
        except Exception as e:
            logger.error(f'menu_spin error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'spin_now')
    def cb_spin_now(call):
        try:
            user_id = call.from_user.id
            ok, err = middlewares.gate(bot, call)
            if not ok:
                bot.answer_callback_query(call.id, err)
                return
            user = db.get_user(user_id)
            if not user:
                return
            cooldown = int(db.get_setting('spin_cooldown_hours', '24'))
            if user['spin_last_used']:
                try:
                    last = datetime.fromisoformat(user['spin_last_used'])
                    if (datetime.now() - last).total_seconds() < cooldown * 3600:
                        bot.answer_callback_query(call.id, f'⏳ {sc("Not yet!")}')
                        return
                except Exception:
                    pass
            prizes_raw = db.get_setting('spin_prizes', '10:40,25:30,50:15,100:10,500:4,0:1')
            prizes = []
            for pair in prizes_raw.split(','):
                try:
                    amount, prob = pair.split(':')
                    prizes.append((float(amount), int(prob)))
                except Exception:
                    pass
            if not prizes:
                prizes = [(10, 40), (25, 30), (50, 15), (100, 10), (500, 4), (0, 1)]
            total_weight = sum(p[1] for p in prizes)
            rand = random.randint(1, total_weight)
            cumulative = 0
            won = 0
            for amount, prob in prizes:
                cumulative += prob
                if rand <= cumulative:
                    won = amount
                    break
            db.update_user(user_id, spin_last_used=datetime.now().isoformat())
            if won > 0:
                db.add_balance(user_id, won, 'Daily spin reward', 'spin')
            bot.answer_callback_query(call.id, f"🎰 {sc('You won')} ⚡ {won} Z!")
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            spin_done_markup = InlineKeyboardMarkup()
            spin_done_markup.add(InlineKeyboardButton(f'✅ {sc("Close")}', callback_data='spin_close'))
            bot.edit_message_text(msg.spin_result(won), call.message.chat.id, call.message.message_id,
                                  parse_mode='HTML', reply_markup=spin_done_markup)
        except Exception as e:
            logger.error(f'cb_spin_now error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'spin_close')
    def cb_spin_close(call):
        try:
            bot.answer_callback_query(call.id)
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception as e:
            logger.error(f'cb_spin_close error: {e}')

    @bot.message_handler(func=lambda m: m.text == '🎁 ᴛʀᴀᴄᴋ ᴏʀᴅᴇʀ')
    def menu_track(message):
        try:
            ok, err = middlewares.gate(bot, message)
            if not ok:
                bot.send_message(message.from_user.id, err)
                return
            user_id = message.from_user.id
            cache.set_state(user_id, {'waiting_track_id': True})
            bot.send_message(user_id,
                             f"🎁 {sc('Enter your order ID (e.g. #NX-00001 or just 1):')}")
        except Exception as e:
            logger.error(f'menu_track error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('waiting_track_id')))
    def handle_track_id(message):
        try:
            user_id = message.from_user.id
            raw = message.text.strip().upper().replace('#NX-', '').replace('NX-', '')
            try:
                order_id = int(raw)
            except ValueError:
                bot.send_message(user_id, f"❌ {sc('Invalid order ID.')}")
                return
            order = db.get_order(order_id)
            if not order or order['user_id'] != user_id:
                bot.send_message(user_id, f"❌ {sc('Order not found.')}")
                cache.clear_state(user_id)
                return
            if order['api_order_id'] and order['status'] not in ('Completed', 'Cancelled'):
                try:
                    import api_handler
                    live = api_handler.get_order_status(order['api_order_id'])
                    if 'error' not in live:
                        status_map = {
                            'Completed': 'Completed', 'completed': 'Completed',
                            'In progress': 'In progress', 'Pending': 'Pending',
                            'Canceled': 'Cancelled', 'Partial': 'Partial',
                        }
                        new_status = status_map.get(live.get('status', ''), order['status'])
                        if new_status != order['status']:
                            db.update_order(order_id, status=new_status,
                                            start_count=live.get('start_count', order['start_count']),
                                            remains=live.get('remains', order['remains']))
                            order = db.get_order(order_id)
                except Exception:
                    pass
            cache.clear_state(user_id)
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            track_markup = InlineKeyboardMarkup()
            track_markup.add(InlineKeyboardButton(f'🔄 {sc("Track Another")}', callback_data='track_another'))
            track_markup.add(InlineKeyboardButton(f'📦 {sc("My Orders")}', callback_data='my_orders_1'))
            bot.send_message(user_id, msg.order_card(order), parse_mode='HTML', reply_markup=track_markup)
        except Exception as e:
            logger.error(f'handle_track_id error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'track_another')
    def cb_track_another(call):
        try:
            user_id = call.from_user.id
            cache.set_state(user_id, {'waiting_track_id': True})
            bot.answer_callback_query(call.id)
            bot.send_message(user_id, f"🎁 {sc('Enter your order ID (e.g. #NX-00001 or just 1):')}")
        except Exception as e:
            logger.error(f'cb_track_another error: {e}')

    @bot.message_handler(func=lambda m: m.text == '📢 ɴᴇᴡꜱ')
    def menu_news(message):
        try:
            link = db.get_setting('channel_link', 'https://t.me/channel')
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup()
            markup.add(InlineKeyboardButton(f'📢 {sc("Open Channel")}', url=link))
            bot.send_message(message.from_user.id,
                             f"📢 {sc('Check our latest news and updates:')}",
                             reply_markup=markup)
        except Exception as e:
            logger.error(f'menu_news error: {e}')

    @bot.message_handler(func=lambda m: m.text == '📊 ʜᴇʟᴘ & ꜱᴜᴘᴘᴏʀᴛ')
    def menu_help(message):
        try:
            help_text = db.get_setting('help_text', sc('Welcome! Contact support if you need help.'))
            bot.send_message(
                message.from_user.id,
                f"📊 {sc('Help & Support')}\n\n{sc(help_text)}",
                reply_markup=kb.help_kb()
            )
        except Exception as e:
            logger.error(f'menu_help error: {e}')
