import json
import telebot
from telebot import types
import database as db
from fonts import sc
from theme import PRIMARY, SUCCESS, DANGER, WARNING

BTN_ORDER_NOW      = '⚡ ᴏʀᴅᴇʀ ɴᴏᴡ'
BTN_BACK_SERVICES  = '🔙 ʙᴀᴄᴋ ᴛᴏ ꜱᴇʀᴠɪᴄᴇꜱ'
BTN_MAIN_MENU      = '🏠 ᴍᴀɪɴ ᴍᴇɴᴜ'
BTN_CANCEL_ORDER   = '❌ ᴄᴀɴᴄᴇʟ ᴏʀᴅᴇʀ'
BTN_HOME           = '🏠 ʜᴏᴍᴇ'

def styled_kb(rows: list, resize: bool = True) -> types.ReplyKeyboardMarkup:
    """Build a ReplyKeyboardMarkup from a list of rows.

    rows — list of rows; each row is a list of dicts: {"text": str, "style": str|None}
    The "style" key is ignored at runtime (Telegram Bot API rejects it).
    It is kept as readable metadata only.
    """
    kb = types.ReplyKeyboardMarkup(resize_keyboard=resize, row_width=10)
    for row in rows:
        kb.row(*[types.KeyboardButton(btn["text"]) for btn in row])
    return kb

def main_menu_kb() -> str:
    return styled_kb([
        [{"text": "🌐 ꜱᴇʀᴠɪᴄᴇꜱ",          "style": PRIMARY},
         {"text": "👤 ᴘʀᴏғɪʟᴇ"}],
        [{"text": "⚡ ᴡᴀʟʟᴇᴛ",              "style": SUCCESS},
         {"text": "👫 ʀᴇғᴇʀʀᴀʟ",            "style": WARNING}],
        [{"text": "🏆 ʟᴇᴀᴅᴇʀʙᴏᴀʀᴅ"},
         {"text": "🎰 ᴅᴀɪʟʏ ꜱᴘɪɴ",          "style": SUCCESS}],
        [{"text": "🎁 ᴛʀᴀᴄᴋ ᴏʀᴅᴇʀ"},
         {"text": "📢 ɴᴇᴡꜱ"}],
        [{"text": "📊 ʜᴇʟᴘ & ꜱᴜᴘᴘᴏʀᴛ"}],
    ])

def service_selected_kb() -> str:
    return styled_kb([
        [{"text": BTN_ORDER_NOW,     "style": PRIMARY}],
        [{"text": BTN_BACK_SERVICES},
         {"text": BTN_MAIN_MENU}],
        [{"text": BTN_CANCEL_ORDER,  "style": DANGER}],
    ])

def order_input_kb() -> str:
    return styled_kb([
        [{"text": BTN_CANCEL_ORDER, "style": DANGER}],
    ])

def platforms_reply_kb() -> str:
    platforms = db.get_platforms(enabled_only=True)
    rows = []
    btns = [{"text": f"{p['emoji']} {sc(p['name'])}", "style": PRIMARY} for p in platforms]
    for i in range(0, len(btns), 2):
        rows.append(btns[i:i + 2])
    rows.append([{"text": BTN_HOME, "style": DANGER}])
    return styled_kb(rows)

def services_kb(platform: str, page: int = 1) -> types.InlineKeyboardMarkup:
    services = db.get_services(platform=platform, enabled_only=True)
    kb = types.InlineKeyboardMarkup(row_width=1)
    per_page = 6
    start = (page - 1) * per_page
    chunk = services[start:start + per_page]
    for s in chunk:
        kb.add(types.InlineKeyboardButton(
            f"#{s['id']} {sc(s['name'])} — {s['price_per_unit']}Z",
            callback_data=f"service_{s['id']}"
        ))
    nav = []
    if page > 1:
        nav.append(types.InlineKeyboardButton('◀️', callback_data=f'services_{platform}_{page-1}'))
    if start + per_page < len(services):
        nav.append(types.InlineKeyboardButton('▶️', callback_data=f'services_{platform}_{page+1}'))
    if nav:
        kb.row(*nav)
    kb.add(types.InlineKeyboardButton(f'🔙 {sc("Back")}', callback_data='back_platforms'))
    return kb

def order_confirm_kb(service_id: int) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'✅ {sc("Confirm")}', callback_data=f'order_confirm_{service_id}'),
        types.InlineKeyboardButton(f'❌ {sc("Cancel")}', callback_data='order_cancel'),
    )
    return kb

def profile_kb(user_id: int) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'📦 {sc("My Orders")}', callback_data='my_orders_1'),
        types.InlineKeyboardButton(f'💸 {sc("Transactions")}', callback_data='my_txs_1'),
        types.InlineKeyboardButton(f'🏆 {sc("My Rank")}', callback_data='my_rank'),
        types.InlineKeyboardButton(f'💬 {sc("Support")}', url=db.get_setting('support_link', 'https://t.me/support')),
    )
    return kb

def wallet_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'📥 {sc("Add Balance")}', callback_data='wallet_add'),
        types.InlineKeyboardButton(f'🎁 {sc("Redeem Code")}', callback_data='wallet_redeem'),
        types.InlineKeyboardButton(f'💸 {sc("Transfer Zap")}', callback_data='wallet_transfer'),
        types.InlineKeyboardButton(f'📊 {sc("History")}', callback_data='wallet_history_1'),
    )
    return kb

def referral_kb(ref_link: str = '') -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    if ref_link:
        share_text = "Join NEXUS SMM and earn free Zap points!"
        share_url = f"https://t.me/share/url?url={ref_link}&text={share_text}"
        kb.row(
            types.InlineKeyboardButton(f'📤 {sc("Share Link")}', url=share_url),
            types.InlineKeyboardButton(
                f'📋 {sc("Copy Link")}',
                copy_text=types.CopyTextButton(text=ref_link)
            ),
        )
    kb.row(
        types.InlineKeyboardButton(f'👥 {sc("My Team")}', callback_data='ref_team_1'),
        types.InlineKeyboardButton(f'🏆 {sc("Leaderboard")}', callback_data='leaderboard_refs_1'),
    )
    return kb

def leaderboard_kb(tab: str = 'refs', page: int = 1) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=3)
    tabs = [
        (f'👥 {sc("Refs")}', 'refs'),
        (f'💰 {sc("Spend")}', 'spend'),
        (f'📦 {sc("Orders")}', 'orders'),
    ]
    btns = []
    for label, t in tabs:
        prefix = '✅ ' if t == tab else ''
        btns.append(types.InlineKeyboardButton(f'{prefix}{label}', callback_data=f'leaderboard_{t}_1'))
    kb.row(*btns)
    kb.add(types.InlineKeyboardButton(f'🔙 {sc("Close")}', callback_data='leaderboard_close'))
    return kb

def spin_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton(f'🎰 {sc("Spin Now!")}', callback_data='spin_now'))
    return kb

def captcha_kb(options: list, user_id: int) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=5)
    btns = [types.InlineKeyboardButton(opt, callback_data=f'captcha_{user_id}_{opt}') for opt in options]
    kb.add(*btns)
    return kb

def join_channels_kb(channels: list) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=1)
    for ch in channels:
        kb.add(types.InlineKeyboardButton(f'📢 {sc(ch["channel_name"])}',
                                          url=f'https://t.me/{ch["channel_id"].lstrip("@")}'))
    kb.add(types.InlineKeyboardButton(f'✅ {sc("I ve Joined")}', callback_data='check_joined'))
    return kb

def pagination_kb(current: int, total: int, pages: int, prefix: str) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=3)
    nav = []
    if current > 1:
        nav.append(types.InlineKeyboardButton(f'◀️ {sc("Prev")}', callback_data=f'{prefix}_{current-1}'))
    nav.append(types.InlineKeyboardButton(f'{current}/{pages}', callback_data='noop'))
    if current < pages:
        nav.append(types.InlineKeyboardButton(f'{sc("Next")} ▶️', callback_data=f'{prefix}_{current+1}'))
    if nav:
        kb.row(*nav)
    return kb

def order_detail_kb(order_id: int, page: int = 1) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton(f'🔙 {sc("Back")}', callback_data=f'my_orders_{page}'))
    return kb

def help_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'💬 {sc("Bot Support")}', url=db.get_setting('support_link', 'https://t.me/support')),
        types.InlineKeyboardButton(f'🛠️ {sc("Help")}', url=db.get_setting('developer_link', 'https://t.me/developer')),
        types.InlineKeyboardButton(f'📢 {sc("Channel")}', url=db.get_setting('channel_link', 'https://t.me/channel')),
    )
    return kb

def transfer_confirm_kb(receiver_id: int, amount: float, fee: float) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'✅ {sc("Confirm")}', callback_data=f'transfer_confirm_{receiver_id}_{amount}'),
        types.InlineKeyboardButton(f'❌ {sc("Cancel")}', callback_data='transfer_cancel'),
    )
    return kb

def admin_main_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'📊 {sc("Dashboard")}',    callback_data='adm_dashboard'),
        types.InlineKeyboardButton(f'👥 {sc("Users")}',        callback_data='adm_users'),
        types.InlineKeyboardButton(f'📦 {sc("Orders")}',       callback_data='adm_orders'),
        types.InlineKeyboardButton(f'🌐 {sc("Services")}',     callback_data='adm_services'),
        types.InlineKeyboardButton(f'💰 {sc("Finance")}',      callback_data='adm_finance'),
        types.InlineKeyboardButton(f'📢 {sc("Broadcast")}',    callback_data='adm_broadcast'),
        types.InlineKeyboardButton(f'⚙️ {sc("Settings")}',    callback_data='adm_settings'),
        types.InlineKeyboardButton(f'🎨 {sc("UI Customizer")}',callback_data='adm_ui'),
        types.InlineKeyboardButton(f'🔑 {sc("API Manager")}',  callback_data='adm_api'),
        types.InlineKeyboardButton(f'📈 {sc("Analytics")}',    callback_data='adm_analytics'),
        types.InlineKeyboardButton(f'🛡️ {sc("Security")}',    callback_data='adm_security'),
    )
    return kb

def admin_users_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'🔍 {sc("Search")}',    callback_data='adm_user_search'),
        types.InlineKeyboardButton(f'📋 {sc("All")}',       callback_data='adm_userlist_all_1'),
        types.InlineKeyboardButton(f'🆕 {sc("Today")}',     callback_data='adm_userlist_today_1'),
        types.InlineKeyboardButton(f'🔥 {sc("Active")}',    callback_data='adm_userlist_active_1'),
        types.InlineKeyboardButton(f'🚫 {sc("Banned")}',    callback_data='adm_userlist_banned_1'),
        types.InlineKeyboardButton(f'👑 {sc("VIP")}',       callback_data='adm_userlist_vip_1'),
        types.InlineKeyboardButton(f'🔙 {sc("Back")}',      callback_data='adm_back'),
    )
    return kb

def admin_user_actions_kb(user_id: int) -> types.InlineKeyboardMarkup:
    user = db.get_user(user_id)
    kb = types.InlineKeyboardMarkup(row_width=2)
    ban_label = f'✅ {sc("Unban")}' if user and user['is_banned'] else f'🚫 {sc("Ban")}'
    vip_label = f'{sc("Remove VIP")}' if user and user['is_vip'] else f'👑 {sc("Make VIP")}'
    kb.add(
        types.InlineKeyboardButton(f'➕ {sc("Add Zap")}',    callback_data=f'adm_user_addzap_{user_id}'),
        types.InlineKeyboardButton(f'➖ {sc("Remove Zap")}', callback_data=f'adm_user_rmzap_{user_id}'),
        types.InlineKeyboardButton(f'📨 {sc("Send Msg")}',   callback_data=f'adm_user_msg_{user_id}'),
        types.InlineKeyboardButton(ban_label,                 callback_data=f'adm_user_ban_{user_id}'),
        types.InlineKeyboardButton(vip_label,                 callback_data=f'adm_user_vip_{user_id}'),
        types.InlineKeyboardButton(f'📦 {sc("Orders")}',     callback_data=f'adm_user_orders_{user_id}_1'),
        types.InlineKeyboardButton(f'💰 {sc("Transactions")}',callback_data=f'adm_user_txs_{user_id}_1'),
        types.InlineKeyboardButton(f'🗑️ {sc("Delete")}',    callback_data=f'adm_user_delete_{user_id}'),
        types.InlineKeyboardButton(f'🔙 {sc("Back")}',       callback_data='adm_users'),
    )
    return kb

def admin_orders_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'📋 {sc("All")}',        callback_data='adm_orderlist_all_1'),
        types.InlineKeyboardButton(f'⏳ {sc("Pending")}',    callback_data='adm_orderlist_Pending_1'),
        types.InlineKeyboardButton(f'✅ {sc("Completed")}',  callback_data='adm_orderlist_Completed_1'),
        types.InlineKeyboardButton(f'❌ {sc("Failed")}',     callback_data='adm_orderlist_Cancelled_1'),
        types.InlineKeyboardButton(f'🔍 {sc("Search")}',     callback_data='adm_order_search'),
        types.InlineKeyboardButton(f'🔄 {sc("Sync All")}',   callback_data='adm_order_sync'),
        types.InlineKeyboardButton(f'🔙 {sc("Back")}',       callback_data='adm_back'),
    )
    return kb

def admin_order_actions_kb(order_id: int) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'✅ {sc("Mark Complete")}', callback_data=f'adm_order_complete_{order_id}'),
        types.InlineKeyboardButton(f'❌ {sc("Cancel+Refund")}', callback_data=f'adm_order_cancel_{order_id}'),
        types.InlineKeyboardButton(f'🔄 {sc("Check API")}',     callback_data=f'adm_order_check_{order_id}'),
        types.InlineKeyboardButton(f'📨 {sc("Notify User")}',   callback_data=f'adm_order_notify_{order_id}'),
        types.InlineKeyboardButton(f'🔙 {sc("Back")}',          callback_data='adm_orders'),
    )
    return kb

def admin_services_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'📋 {sc("All Services")}',  callback_data='adm_svc_list_1'),
        types.InlineKeyboardButton(f'➕ {sc("Add Service")}',   callback_data='adm_svc_add'),
        types.InlineKeyboardButton(f'🌐 {sc("Platforms")}',     callback_data='adm_platforms'),
        types.InlineKeyboardButton(f'💰 {sc("Bulk Price")}',    callback_data='adm_svc_bulk'),
        types.InlineKeyboardButton(f'🔄 {sc("Sync API")}',      callback_data='adm_svc_sync'),
        types.InlineKeyboardButton(f'🔙 {sc("Back")}',          callback_data='adm_back'),
    )
    return kb

def admin_service_actions_kb(svc_id: int) -> types.InlineKeyboardMarkup:
    svc = db.get_service(svc_id)
    kb = types.InlineKeyboardMarkup(row_width=2)
    toggle_label = f'🟢 {sc("Enable")}' if svc and not svc['is_enabled'] else f'🔴 {sc("Disable")}'
    kb.add(
        types.InlineKeyboardButton(f'✏️ {sc("Name")}',    callback_data=f'adm_svc_edit_name_{svc_id}'),
        types.InlineKeyboardButton(f'✏️ {sc("Price")}',   callback_data=f'adm_svc_edit_price_{svc_id}'),
        types.InlineKeyboardButton(f'✏️ {sc("Min/Max")}', callback_data=f'adm_svc_edit_minmax_{svc_id}'),
        types.InlineKeyboardButton(toggle_label,            callback_data=f'adm_svc_toggle_{svc_id}'),
        types.InlineKeyboardButton(f'🗑️ {sc("Delete")}', callback_data=f'adm_svc_delete_{svc_id}'),
        types.InlineKeyboardButton(f'🔙 {sc("Back")}',    callback_data='adm_svc_list_1'),
    )
    return kb

def admin_finance_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'📥 {sc("Balance Requests")}', callback_data='adm_fin_requests_1'),
        types.InlineKeyboardButton(f'🎁 {sc("Gift Codes")}',       callback_data='adm_fin_gifts_1'),
        types.InlineKeyboardButton(f'📊 {sc("Finance Stats")}',    callback_data='adm_fin_stats'),
        types.InlineKeyboardButton(f'🔙 {sc("Back")}',             callback_data='adm_back'),
    )
    return kb

def admin_settings_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'🤖 {sc("Bot Info")}',       callback_data='adm_set_botinfo'),
        types.InlineKeyboardButton(f'📢 {sc("Channels")}',       callback_data='adm_set_channels'),
        types.InlineKeyboardButton(f'💰 {sc("Balance")}',        callback_data='adm_set_balance'),
        types.InlineKeyboardButton(f'🎰 {sc("Spin")}',           callback_data='adm_set_spin'),
        types.InlineKeyboardButton(f'🔐 {sc("Security")}',       callback_data='adm_set_security'),
        types.InlineKeyboardButton(f'🛠️ {sc("Maintenance")}',   callback_data='adm_set_maintenance'),
        types.InlineKeyboardButton(f'💸 {sc("Transfer")}',       callback_data='adm_set_transfer'),
        types.InlineKeyboardButton(f'🏆 {sc("Leaderboard")}',    callback_data='adm_set_leaderboard'),
        types.InlineKeyboardButton(f'🔙 {sc("Back")}',           callback_data='adm_back'),
    )
    return kb

def admin_broadcast_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'📢 {sc("Send Broadcast")}', callback_data='adm_bc_send'),
        types.InlineKeyboardButton(f'📋 {sc("History")}',        callback_data='adm_bc_history_1'),
        types.InlineKeyboardButton(f'🔙 {sc("Back")}',           callback_data='adm_back'),
    )
    return kb

def broadcast_target_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'👥 {sc("All Users")}',  callback_data='bc_target_all'),
        types.InlineKeyboardButton(f'🔥 {sc("Active")}',     callback_data='bc_target_active'),
        types.InlineKeyboardButton(f'👑 {sc("VIP")}',        callback_data='bc_target_vip'),
        types.InlineKeyboardButton(f'🥇 {sc("Gold+")}',      callback_data='bc_target_gold'),
        types.InlineKeyboardButton(f'❌ {sc("Cancel")}',     callback_data='adm_broadcast'),
    )
    return kb

def admin_analytics_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'👥 {sc("User Growth")}',  callback_data='adm_ana_users'),
        types.InlineKeyboardButton(f'📦 {sc("Order Stats")}',  callback_data='adm_ana_orders'),
        types.InlineKeyboardButton(f'💰 {sc("Revenue")}',      callback_data='adm_ana_revenue'),
        types.InlineKeyboardButton(f'🌐 {sc("Top Services")}', callback_data='adm_ana_services'),
        types.InlineKeyboardButton(f'🏆 {sc("Top Users")}',    callback_data='adm_ana_topusers'),
        types.InlineKeyboardButton(f'📊 {sc("Daily Report")}', callback_data='adm_ana_daily'),
        types.InlineKeyboardButton(f'🔙 {sc("Back")}',         callback_data='adm_back'),
    )
    return kb

def admin_security_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'📋 {sc("Admin Logs")}',    callback_data='adm_sec_logs_1'),
        types.InlineKeyboardButton(f'🚫 {sc("Blocked")}',       callback_data='adm_sec_blocked_1'),
        types.InlineKeyboardButton(f'➕ {sc("Add Admin")}',     callback_data='adm_sec_addadmin'),
        types.InlineKeyboardButton(f'➖ {sc("Remove Admin")}',  callback_data='adm_sec_rmadmin'),
        types.InlineKeyboardButton(f'🔙 {sc("Back")}',          callback_data='adm_back'),
    )
    return kb

def admin_api_kb(is_configured: bool = False) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'✏️ {sc("Change API URL")}', callback_data='adm_api_url'),
        types.InlineKeyboardButton(f'🔑 {sc("Change API Key")}', callback_data='adm_api_key'),
        types.InlineKeyboardButton(f'🧪 {sc("Test Connection")}',callback_data='adm_api_test'),
        types.InlineKeyboardButton(f'📊 {sc("Usage Stats")}',    callback_data='adm_api_stats'),
        types.InlineKeyboardButton(f'🔙 {sc("Back")}',           callback_data='adm_back'),
    )
    return kb

def admin_ui_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    templates = [
        (f'📝 {sc("Welcome")}',       'welcome_msg'),
        (f'📝 {sc("Main Menu")}',     'main_menu_text'),
        (f'📝 {sc("Order Success")}', 'order_success_text'),
        (f'📝 {sc("Order Fail")}',    'order_fail_text'),
        (f'📝 {sc("Ban Message")}',   'ban_message'),
        (f'📝 {sc("Maintenance")}',   'maintenance_msg'),
        (f'📝 {sc("Referral Text")}', 'referral_text'),
        (f'📝 {sc("Help Text")}',     'help_text'),
    ]
    for label, key in templates:
        kb.add(types.InlineKeyboardButton(label, callback_data=f'adm_ui_edit_{key}'))
    kb.add(types.InlineKeyboardButton(f'🔙 {sc("Back")}', callback_data='adm_back'))
    return kb

def balance_request_kb(req_id: int) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'✅ {sc("Approve")}', callback_data=f'adm_req_approve_{req_id}'),
        types.InlineKeyboardButton(f'❌ {sc("Reject")}',  callback_data=f'adm_req_reject_{req_id}'),
    )
    return kb

def gift_code_kb(code_id: int) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f'🔴 {sc("Deactivate")}', callback_data=f'adm_gift_deactivate_{code_id}'),
        types.InlineKeyboardButton(f'🗑️ {sc("Delete")}',    callback_data=f'adm_gift_delete_{code_id}'),
        types.InlineKeyboardButton(f'🔙 {sc("Back")}',       callback_data='adm_fin_gifts_1'),
    )
    return kb

def back_kb(callback: str = 'adm_back') -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton(f'🔙 {sc("Back")}', callback_data=callback))
    return kb
