from fonts import sc, box, field, DIVIDER
import database as db

def welcome(user_name: str) -> str:
    msg = db.get_setting('welcome_msg', 'Welcome to NEXUS SMM!')
    return (f"{DIVIDER}\n"
            f"   🔷 {sc('Welcome')} {sc(user_name)}!\n"
            f"{DIVIDER}\n"
            f"{sc(msg)}\n"
            f"{DIVIDER}")

def main_menu(user_name: str) -> str:
    return (f"{DIVIDER}\n"
            f"   ⚡ {sc('NEXUS SMM BOT')}\n"
            f"{DIVIDER}\n"
            f"👋 {sc('Hello')}, {sc(user_name)}!\n"
            f"📌 {sc('Select an option below:')}\n"
            f"{DIVIDER}")

def profile_card(user) -> str:
    level_emoji = db.get_level_emoji(user['level'])
    rank_refs = db.get_user_rank(user['user_id'], 'refs')
    lines = [
        field('Full Name', user['full_name'], '👤'),
        field('User ID', user['user_id'], '🆔'),
        field('Username', f"@{user['username']}" if user['username'] else 'N/A', '📛'),
        field('Join Date', str(user['join_date'])[:10], '📅'),
        field('Last Active', str(user['last_active'])[:16], '🕐'),
        DIVIDER,
        field('Balance', f"⚡ {user['balance']:.1f} Z", '💰'),
        field('Total Spent', f"⚡ {user['total_spent']:.1f} Z", '💸'),
        DIVIDER,
        field('Total Orders', user['total_orders'], '📦'),
        field('Completed', user['completed_orders'], '✅'),
        field('Cancelled', user['cancelled_orders'], '❌'),
        DIVIDER,
        field('Referrals', user['ref_count'], '👥'),
        field('Level', f"{level_emoji} {sc(user['level'])}", '🏅'),
        field('Global Rank', f"#{rank_refs}", '🏆'),
        field('VIP', sc('Yes') if user['is_vip'] else sc('No'), '👑'),
    ]
    return box('My Profile', lines, '👤')

def service_card(svc) -> str:
    lines = [
        field('Name', svc['name'], '📌'),
        field('Platform', svc['platform'], '🌐'),
        field('Price', f"⚡ {svc['price_per_unit']} Z / unit", '💰'),
        field('Min Qty', f"{svc['min_qty']:,}", '📉'),
        field('Max Qty', f"{svc['max_qty']:,}", '📈'),
        field('Speed', svc['speed'], '⚡'),
        field('Quality', svc['quality'], '⭐'),
    ]
    if svc['description']:
        lines.append(field('Info', svc['description'], 'ℹ️'))
    return box('Service Details', lines, '🌐')

def order_summary(svc, link: str, qty: int, cost: float, discount: float = 0) -> str:
    lines = [
        field('Service', svc['name'], '📌'),
        field('Platform', svc['platform'], '🌐'),
        field('Link', link[:38] + ('...' if len(link) > 38 else ''), '🔗'),
        field('Quantity', f"{qty:,}", '🔢'),
        field('Unit Price', f"⚡ {svc['price_per_unit']} Z", '💲'),
    ]
    if discount > 0:
        original = svc['price_per_unit'] * qty / 1000
        lines.append(field('Discount', f"{discount}% saved {original - cost:.2f} Z", '🎁'))
    lines.append(field('Total Cost', f"⚡ {cost:.2f} Z", '💰'))
    return box('Order Summary', lines, '🛒')

def order_placed(order_id: int, svc_name: str, cost: float) -> str:
    oid = f"#NX-{order_id:05d}"
    lines = [
        field('Order ID', oid, '🆔'),
        field('Service', svc_name, '📌'),
        field('Cost', f"⚡ {cost:.2f} Z", '💰'),
        field('Status', 'Pending', '📊'),
        '',
        f"ℹ️ {sc('Your order is being processed!')}",
        f"🎁 {sc('Track with:')} {oid}",
    ]
    return box('Order Placed!', lines, '✅')

def order_card(order) -> str:
    status_map = {
        'Pending': sc('Pending'),
        'In progress': sc('In Progress'),
        'Completed': sc('Completed'),
        'Cancelled': sc('Cancelled'),
        'Partial': sc('Partial'),
    }
    status_label = status_map.get(order['status'], sc(order['status']))
    oid = f"#NX-{order['order_id']:05d}"
    completion = 0
    if order['quantity'] > 0 and order['start_count'] is not None and order['remains'] is not None:
        done = order['quantity'] - order['remains']
        completion = max(0, min(100, int(done / order['quantity'] * 100)))
    lines = [
        field('Order ID', oid, '🆔'),
        field('Service', order['service_name'], '📌'),
        field('Platform', order['platform'], '🌐'),
        field('Link', str(order['link'])[:38], '🔗'),
        field('Quantity', f"{order['quantity']:,}", '🔢'),
        field('Cost', f"⚡ {order['cost']:.2f} Z", '💰'),
        field('Status', status_label, '📊'),
        field('Start Count', order['start_count'] or 0, '🚀'),
        field('Remains', order['remains'] or 0, '⏳'),
        field('Completion', f"{completion}%", '📈'),
        field('Date', str(order['created_at'])[:16], '📅'),
    ]
    return box('Order Details', lines, '📦')

def wallet_card(user) -> str:
    lines = [
        field('Available', f"⚡ {user['balance']:.2f} Z", '💰'),
        field('Total Spent', f"⚡ {user['total_spent']:.2f} Z", '💸'),
    ]
    return box('My Wallet', lines, '⚡')

def referral_card(user, bot_username: str) -> str:
    link = f"https://t.me/{bot_username}?start=ref_{user['user_id']}"
    l1 = db.get_setting('referral_l1', '100')
    l2 = db.get_setting('referral_l2', '25')
    l3 = db.get_setting('referral_l3', '10')
    lines = [
        field('Your Link', link, '🔗'),
        DIVIDER,
        field('Total Refs', user['ref_count'], '👥'),
        DIVIDER,
        field('L1 Bonus', f"⚡ {l1} Z", '1️⃣'),
        field('L2 Bonus', f"⚡ {l2} Z", '2️⃣'),
        field('L3 Bonus', f"⚡ {l3} Z", '3️⃣'),
    ]
    return box('Referral System', lines, '👫')

def spin_result(amount: float) -> str:
    if amount == 0:
        return (f"{DIVIDER}\n"
                f"🎰 {sc('NEXUS SPIN')}\n"
                f"{DIVIDER}\n"
                f"😔 {sc('Better luck next time! You won 0 Z')}\n"
                f"{DIVIDER}")
    return (f"{DIVIDER}\n"
            f"🎰 {sc('NEXUS SPIN')}\n"
            f"{DIVIDER}\n"
            f"🎉 {sc('You won')} ⚡ {amount} Z!\n"
            f"🔥 {sc('Added to your wallet!')}\n"
            f"{DIVIDER}")

def leaderboard_card(rows: list, by: str, page: int) -> str:
    medals = ['🥇', '🥈', '🥉']
    col = {'refs': 'ref_count', 'spend': 'total_spent', 'orders': 'total_orders'}.get(by, 'ref_count')
    title = {'refs': 'Top Refs', 'spend': 'Top Spenders', 'orders': 'Top Orders'}.get(by, 'Leaderboard')
    lines = []
    for i, row in enumerate(rows, start=1):
        medal = medals[i - 1] if i <= 3 else f'{i}.'
        name = sc(str(row['full_name'] or row['username'] or 'Anonymous')[:15])
        val = row[col]
        lines.append(f"{medal} {name} — {val}")
    return box(title, lines, '🏆')

def admin_dashboard(stats: dict, uptime: str) -> str:
    lines = [
        field('Total Users', stats['total_users'], '👥'),
        field('Today Joined', stats['today_users'], '🆕'),
        field('Active 24h', stats['active_24h'], '🔥'),
        DIVIDER,
        field('Total Orders', stats['total_orders'], '📦'),
        field('Pending', stats['pending_orders'], '⏳'),
        field('Completed', stats['completed_orders'], '✅'),
        field('Failed', stats['failed_orders'], '❌'),
        DIVIDER,
        field('ZAP Issued', f"{stats['total_zap_issued']:.1f} Z", '⚡'),
        field('ZAP Spent', f"{stats['total_zap_spent']:.1f} Z", '💸'),
        DIVIDER,
        field('Pending Reqs', stats['pending_requests'], '📥'),
        field('Uptime', uptime, '🕐'),
    ]
    return box('Admin Dashboard', lines, '📊')

def user_card_admin(user) -> str:
    level_emoji = db.get_level_emoji(user['level'])
    lines = [
        field('Full Name', user['full_name'], '👤'),
        field('User ID', user['user_id'], '🆔'),
        field('Username', f"@{user['username']}" if user['username'] else 'N/A', '📛'),
        field('Balance', f"⚡ {user['balance']:.2f} Z", '💰'),
        field('Total Spent', f"⚡ {user['total_spent']:.2f} Z", '💸'),
        field('Orders', user['total_orders'], '📦'),
        field('Level', f"{level_emoji} {sc(user['level'])}", '🏅'),
        field('VIP', sc('Yes') if user['is_vip'] else sc('No'), '👑'),
        field('Banned', sc('Yes') if user['is_banned'] else sc('No'), '🔐'),
        field('Join Date', str(user['join_date'])[:10], '📅'),
    ]
    return box('User Details', lines, '👤')

def error_msg(text: str) -> str:
    return f"{DIVIDER}\n❌ {sc('Error')}\n{DIVIDER}\n{sc(text)}\n{DIVIDER}"

def success_msg(text: str) -> str:
    return f"{DIVIDER}\n✅ {sc('Success')}\n{DIVIDER}\n{sc(text)}\n{DIVIDER}"

def info_msg(title: str, text: str) -> str:
    return f"{DIVIDER}\n🔷 {sc(title)}\n{DIVIDER}\n{sc(text)}\n{DIVIDER}"
