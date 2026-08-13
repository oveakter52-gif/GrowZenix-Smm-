import logging
import telebot
import database as db
import keyboards as kb
import cache
import config
import api_handler

logger = logging.getLogger(__name__)

def register_handlers(bot: telebot.TeleBot):

    def is_admin(uid): return uid in config.ADMIN_IDS

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_svc_list_'))
    def cb_svc_list(call):
        try:
            if not is_admin(call.from_user.id): return
            page = int(call.data.split('_')[-1])
            svcs = db.get_services(enabled_only=False)
            per_page = 10
            total = len(svcs)
            pages = max(1, (total + per_page - 1) // per_page)
            start = (page - 1) * per_page
            chunk = svcs[start:start + per_page]
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=1)
            for s in chunk:
                toggle = '🟢' if s['is_enabled'] else '🔴'
                markup.add(InlineKeyboardButton(
                    f"{toggle} #{s['id']} {s['name'][:20]} — {s['price_per_unit']}Z",
                    callback_data=f"adm_svc_view_{s['id']}"
                ))
            nav = []
            if page > 1:
                nav.append(InlineKeyboardButton('◀️', callback_data=f'adm_svc_list_{page-1}'))
            nav.append(InlineKeyboardButton(f'{page}/{pages}', callback_data='noop'))
            if page < pages:
                nav.append(InlineKeyboardButton('▶️', callback_data=f'adm_svc_list_{page+1}'))
            if nav:
                markup.row(*nav)
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_services'))
            text = f"🌐 Services (Page {page}/{pages}, Total: {total})"
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
            except Exception:
                bot.send_message(call.from_user.id, text, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_svc_list error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_svc_view_'))
    def cb_svc_view(call):
        try:
            if not is_admin(call.from_user.id): return
            svc_id = int(call.data.split('_')[-1])
            svc = db.get_service(svc_id)
            if not svc:
                bot.answer_callback_query(call.id, '❌ Not found.')
                return
            text = (f"🌐 Service #{svc_id}\n\n"
                    f"Platform: {svc['platform']}\n"
                    f"Name: {svc['name']}\n"
                    f"API ID: {svc['api_service_id']}\n"
                    f"Price: {svc['price_per_unit']} Z/unit\n"
                    f"Min: {svc['min_qty']:,} | Max: {svc['max_qty']:,}\n"
                    f"Speed: {svc['speed']} | Quality: {svc['quality']}\n"
                    f"Status: {'🟢 Enabled' if svc['is_enabled'] else '🔴 Disabled'}")
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id,
                                      reply_markup=kb.admin_service_actions_kb(svc_id))
            except Exception:
                bot.send_message(call.from_user.id, text, reply_markup=kb.admin_service_actions_kb(svc_id))
        except Exception as e:
            logger.error(f'cb_svc_view error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_svc_toggle_'))
    def cb_svc_toggle(call):
        try:
            if not is_admin(call.from_user.id): return
            svc_id = int(call.data.split('_')[-1])
            svc = db.get_service(svc_id)
            if not svc: return
            new_enabled = 0 if svc['is_enabled'] else 1
            db.get_conn().execute('UPDATE services SET is_enabled=? WHERE id=?', (new_enabled, svc_id))
            db.get_conn().commit()
            db.log_admin_action(call.from_user.id, f'toggle_service_{svc_id}', str(new_enabled))
            bot.answer_callback_query(call.id, '🟢 Enabled!' if new_enabled else '🔴 Disabled!')
            svc = db.get_service(svc_id)
            text = (f"🌐 Service #{svc_id}\n\nName: {svc['name']}\n"
                    f"Status: {'🟢 Enabled' if svc['is_enabled'] else '🔴 Disabled'}")
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id,
                                      reply_markup=kb.admin_service_actions_kb(svc_id))
            except Exception:
                pass
        except Exception as e:
            logger.error(f'cb_svc_toggle error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_svc_delete_'))
    def cb_svc_delete(call):
        try:
            if not is_admin(call.from_user.id): return
            svc_id = int(call.data.split('_')[-1])
            db.get_conn().execute('DELETE FROM services WHERE id=?', (svc_id,))
            db.get_conn().commit()
            db.log_admin_action(call.from_user.id, 'delete_service', str(svc_id))
            bot.answer_callback_query(call.id, '🗑️ Service deleted.')
            bot.edit_message_text(f"🗑️ Service #{svc_id} deleted.",
                                  call.message.chat.id, call.message.message_id,
                                  reply_markup=kb.back_kb('adm_svc_list_1'))
        except Exception as e:
            logger.error(f'cb_svc_delete error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_svc_edit_'))
    def cb_svc_edit(call):
        try:
            if not is_admin(call.from_user.id): return
            parts = call.data.split('_')
            field = parts[3]
            svc_id = int(parts[4])
            prompts = {
                'name': 'Enter new service name:',
                'price': 'Enter new price per unit (Z):',
                'minmax': 'Enter min and max (e.g. 100 10000):',
            }
            cache.set_state(call.from_user.id, {
                'adm_editing_svc': svc_id,
                'adm_editing_svc_field': field,
                'adm_waiting_svc_input': True,
            })
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, prompts.get(field, 'Enter new value:'))
        except Exception as e:
            logger.error(f'cb_svc_edit error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('adm_waiting_svc_input')) and m.from_user.id in config.ADMIN_IDS)
    def handle_svc_edit_input(message):
        try:
            admin_id = message.from_user.id
            state = cache.get_state(admin_id)
            svc_id = state.get('adm_editing_svc')
            field = state.get('adm_editing_svc_field')
            cache.update_state(admin_id, 'adm_waiting_svc_input', False)
            conn = db.get_conn()
            if field == 'name':
                conn.execute('UPDATE services SET name=? WHERE id=?', (message.text.strip(), svc_id))
            elif field == 'price':
                try:
                    price = float(message.text.strip())
                    conn.execute('UPDATE services SET price_per_unit=? WHERE id=?', (price, svc_id))
                except ValueError:
                    bot.send_message(admin_id, "❌ Invalid price.")
                    return
            elif field == 'minmax':
                try:
                    parts = message.text.strip().split()
                    min_qty, max_qty = int(parts[0]), int(parts[1])
                    conn.execute('UPDATE services SET min_qty=?, max_qty=? WHERE id=?', (min_qty, max_qty, svc_id))
                except (ValueError, IndexError):
                    bot.send_message(admin_id, "❌ Invalid format. Use: 100 10000")
                    return
            conn.commit()
            db.log_admin_action(admin_id, f'edit_svc_{field}', str(svc_id))
            bot.send_message(admin_id, f"✅ Service #{svc_id} {field} updated!")
        except Exception as e:
            logger.error(f'handle_svc_edit_input error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_svc_add')
    def cb_svc_add(call):
        try:
            if not is_admin(call.from_user.id): return
            cache.set_state(call.from_user.id, {'adm_adding_svc': {}, 'adm_svc_add_step': 'platform'})
            bot.answer_callback_query(call.id)
            platforms = db.get_platforms(enabled_only=False)
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=2)
            for p in platforms:
                markup.add(InlineKeyboardButton(f"{p['emoji']} {p['name']}", callback_data=f'adm_svcadd_plat_{p["name"]}'))
            bot.send_message(call.from_user.id, "➕ Add Service\n\nStep 1: Select platform:", reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_svc_add error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_svcadd_plat_'))
    def cb_svcadd_platform(call):
        try:
            if not is_admin(call.from_user.id): return
            platform = call.data[len('adm_svcadd_plat_'):]
            cache.update_state(call.from_user.id, 'adm_adding_svc_platform', platform)
            cache.update_state(call.from_user.id, 'adm_svc_add_step', 'name')
            cache.update_state(call.from_user.id, 'adm_waiting_svc_add', True)
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id, f"Platform: {platform}\n\nStep 2: Enter service name:")
        except Exception as e:
            logger.error(f'cb_svcadd_platform error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('adm_waiting_svc_add')) and m.from_user.id in config.ADMIN_IDS)
    def handle_svc_add_input(message):
        try:
            admin_id = message.from_user.id
            state = cache.get_state(admin_id)
            step = state.get('adm_svc_add_step', 'name')
            text = message.text.strip()

            steps_order = ['name', 'api_service_id', 'price', 'min_qty', 'max_qty', 'description']
            prompts = {
                'name': 'Step 2: Service name accepted.\n\nStep 3: Enter API Service ID:',
                'api_service_id': 'Step 4: Enter price per unit (Z per 1000):',
                'price': 'Step 5: Enter minimum quantity:',
                'min_qty': 'Step 6: Enter maximum quantity:',
                'max_qty': 'Step 7: Enter description (or "skip"):',
                'description': None,
            }

            if step == 'name':
                cache.update_state(admin_id, 'adm_svc_add_name', text)
                cache.update_state(admin_id, 'adm_svc_add_step', 'api_service_id')
                bot.send_message(admin_id, prompts['name'])
            elif step == 'api_service_id':
                cache.update_state(admin_id, 'adm_svc_add_api_id', text)
                cache.update_state(admin_id, 'adm_svc_add_step', 'price')
                bot.send_message(admin_id, prompts['api_service_id'])
            elif step == 'price':
                try:
                    price = float(text)
                    cache.update_state(admin_id, 'adm_svc_add_price', price)
                    cache.update_state(admin_id, 'adm_svc_add_step', 'min_qty')
                    bot.send_message(admin_id, prompts['price'])
                except ValueError:
                    bot.send_message(admin_id, "❌ Invalid price. Try again:")
            elif step == 'min_qty':
                try:
                    cache.update_state(admin_id, 'adm_svc_add_min', int(text))
                    cache.update_state(admin_id, 'adm_svc_add_step', 'max_qty')
                    bot.send_message(admin_id, prompts['min_qty'])
                except ValueError:
                    bot.send_message(admin_id, "❌ Invalid number. Try again:")
            elif step == 'max_qty':
                try:
                    cache.update_state(admin_id, 'adm_svc_add_max', int(text))
                    cache.update_state(admin_id, 'adm_svc_add_step', 'description')
                    bot.send_message(admin_id, prompts['max_qty'])
                except ValueError:
                    bot.send_message(admin_id, "❌ Invalid number. Try again:")
            elif step == 'description':
                desc = '' if text.lower() == 'skip' else text
                state = cache.get_state(admin_id)
                conn = db.get_conn()
                conn.execute('''INSERT INTO services(platform,name,api_service_id,price_per_unit,min_qty,max_qty,description,speed,quality,is_enabled)
                                VALUES(?,?,?,?,?,?,?,?,?,1)''',
                             (state.get('adm_adding_svc_platform', ''), state.get('adm_svc_add_name', ''),
                              state.get('adm_svc_add_api_id', ''), state.get('adm_svc_add_price', 0),
                              state.get('adm_svc_add_min', 100), state.get('adm_svc_add_max', 10000),
                              desc, 'Fast', 'High'))
                conn.commit()
                cache.update_state(admin_id, 'adm_waiting_svc_add', False)
                db.log_admin_action(admin_id, 'add_service', state.get('adm_svc_add_name', ''))
                bot.send_message(admin_id, f"✅ Service '{state.get('adm_svc_add_name')}' added!")
        except Exception as e:
            logger.error(f'handle_svc_add_input error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_platforms')
    def cb_platforms_mgr(call):
        try:
            if not is_admin(call.from_user.id): return
            platforms = db.get_platforms(enabled_only=False)
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=2)
            for p in platforms:
                toggle = '🟢' if p['is_enabled'] else '🔴'
                markup.add(InlineKeyboardButton(
                    f"{toggle} {p['emoji']} {p['name']}",
                    callback_data=f'adm_plat_toggle_{p["id"]}'
                ))
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_services'))
            try:
                bot.edit_message_text("🌐 Manage Platforms:", call.message.chat.id, call.message.message_id,
                                      reply_markup=markup)
            except Exception:
                bot.send_message(call.from_user.id, "🌐 Manage Platforms:", reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_platforms_mgr error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_plat_toggle_'))
    def cb_plat_toggle(call):
        try:
            if not is_admin(call.from_user.id): return
            plat_id = int(call.data.split('_')[-1])
            conn = db.get_conn()
            row = conn.execute('SELECT is_enabled FROM platforms WHERE id=?', (plat_id,)).fetchone()
            if not row: return
            new_val = 0 if row[0] else 1
            conn.execute('UPDATE platforms SET is_enabled=? WHERE id=?', (new_val, plat_id))
            conn.commit()
            bot.answer_callback_query(call.id, '🟢 Enabled!' if new_val else '🔴 Disabled!')
            platforms = db.get_platforms(enabled_only=False)
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=2)
            for p in platforms:
                toggle = '🟢' if p['is_enabled'] else '🔴'
                markup.add(InlineKeyboardButton(f"{toggle} {p['emoji']} {p['name']}",
                                                callback_data=f'adm_plat_toggle_{p["id"]}'))
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_services'))
            bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_plat_toggle error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_svc_sync')
    def cb_svc_sync(call):
        try:
            if not is_admin(call.from_user.id): return
            bot.answer_callback_query(call.id, '🔄 Syncing from API...')
            services = api_handler.get_services_from_api()
            if not services:
                bot.send_message(call.from_user.id, "❌ No services from API or API not configured.")
                return
            conn = db.get_conn()
            added = 0
            for s in services:
                existing = conn.execute('SELECT id FROM services WHERE api_service_id=?',
                                        (str(s.get('service', '')),)).fetchone()
                if not existing:
                    conn.execute('''INSERT INTO services(platform,name,api_service_id,price_per_unit,min_qty,max_qty,description,is_enabled)
                                    VALUES(?,?,?,?,?,?,?,0)''',
                                 (s.get('category', 'Other'), s.get('name', '')[:100],
                                  str(s.get('service', '')), float(s.get('rate', 0)),
                                  int(s.get('min', 100)), int(s.get('max', 10000)),
                                  s.get('description', '')[:200]))
                    added += 1
            conn.commit()
            db.log_admin_action(call.from_user.id, 'sync_services', f'{added} added')
            bot.send_message(call.from_user.id,
                             f"✅ Sync complete! {added} new services added (disabled by default).")
        except Exception as e:
            logger.error(f'cb_svc_sync error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data == 'adm_svc_bulk')
    def cb_svc_bulk(call):
        try:
            if not is_admin(call.from_user.id): return
            platforms = db.get_platforms(enabled_only=False)
            from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
            markup = InlineKeyboardMarkup(row_width=2)
            for p in platforms:
                markup.add(InlineKeyboardButton(f"{p['emoji']} {p['name']}", callback_data=f'adm_bulk_plat_{p["name"]}'))
            markup.add(InlineKeyboardButton('🔙 Bᴀᴄᴋ', callback_data='adm_services'))
            try:
                bot.edit_message_text("💰 Bulk Price Edit — Select platform:", call.message.chat.id, call.message.message_id,
                                      reply_markup=markup)
            except Exception:
                bot.send_message(call.from_user.id, "💰 Bulk Price Edit — Select platform:", reply_markup=markup)
        except Exception as e:
            logger.error(f'cb_svc_bulk error: {e}')

    @bot.callback_query_handler(func=lambda c: c.data.startswith('adm_bulk_plat_'))
    def cb_bulk_platform(call):
        try:
            if not is_admin(call.from_user.id): return
            platform = call.data[len('adm_bulk_plat_'):]
            cache.set_state(call.from_user.id, {'adm_bulk_platform': platform, 'adm_waiting_bulk_price': True})
            bot.answer_callback_query(call.id)
            bot.send_message(call.from_user.id,
                             f"💰 Bulk price edit for {platform}\n\nEnter multiplier (e.g. 1.2 = +20%, 0.9 = -10%):")
        except Exception as e:
            logger.error(f'cb_bulk_platform error: {e}')

    @bot.message_handler(func=lambda m: bool(cache.get_state(m.from_user.id).get('adm_waiting_bulk_price')) and m.from_user.id in config.ADMIN_IDS)
    def handle_bulk_price(message):
        try:
            admin_id = message.from_user.id
            state = cache.get_state(admin_id)
            platform = state.get('adm_bulk_platform')
            try:
                multiplier = float(message.text.strip())
            except ValueError:
                bot.send_message(admin_id, "❌ Invalid multiplier.")
                return
            cache.update_state(admin_id, 'adm_waiting_bulk_price', False)
            conn = db.get_conn()
            conn.execute('UPDATE services SET price_per_unit=ROUND(price_per_unit*?,4) WHERE platform=?',
                         (multiplier, platform))
            conn.commit()
            count = conn.execute('SELECT COUNT(*) FROM services WHERE platform=?', (platform,)).fetchone()[0]
            db.log_admin_action(admin_id, f'bulk_price_{platform}', f'x{multiplier}')
            bot.send_message(admin_id, f"✅ Updated {count} services in {platform} by x{multiplier}")
        except Exception as e:
            logger.error(f'handle_bulk_price error: {e}')
