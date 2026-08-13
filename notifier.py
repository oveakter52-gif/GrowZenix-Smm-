import logging
import threading
from fonts import sc, DIVIDER
import config

logger = logging.getLogger(__name__)

_bot = None

def set_bot(bot):
    global _bot
    _bot = bot

def _send(user_id: int, text: str, reply_markup=None):
    if _bot is None:
        return
    try:
        _bot.send_message(user_id, text, parse_mode='HTML', reply_markup=reply_markup)
    except Exception as e:
        logger.warning(f'Notify send failed to {user_id}: {e}')

def notify_order_placed(user_id: int, order_id: int, svc_name: str, cost: float):
    oid = f"#NX-{order_id:05d}"
    text = (f"{DIVIDER}\n✅ {sc('Order Placed')}\n{DIVIDER}\n"
            f"🆔 {sc('Order ID')} : {oid}\n"
            f"📌 {sc('Service')} : {svc_name}\n"
            f"💰 {sc('Cost')} : ⚡ {cost:.2f} Z\n"
            f"📊 {sc('Status')} : 🔵 Iɴ Pʀᴏɢʀᴇss\n{DIVIDER}")
    threading.Thread(target=_send, args=(user_id, text), daemon=True).start()

def notify_order_completed(user_id: int, order_id: int, svc_name: str):
    oid = f"#NX-{order_id:05d}"
    text = (f"{DIVIDER}\n🎉 {sc('Order Completed!')}\n{DIVIDER}\n"
            f"🆔 {sc('Order ID')} : {oid}\n"
            f"📌 {sc('Service')} : {svc_name}\n"
            f"✅ {sc('Status')} : Cᴏᴍᴘʟᴇᴛᴇᴅ\n{DIVIDER}")
    threading.Thread(target=_send, args=(user_id, text), daemon=True).start()

def notify_order_failed(user_id: int, order_id: int, svc_name: str, refund: float):
    oid = f"#NX-{order_id:05d}"
    text = (f"{DIVIDER}\n❌ {sc('Order Failed')}\n{DIVIDER}\n"
            f"🆔 {sc('Order ID')} : {oid}\n"
            f"📌 {sc('Service')} : {svc_name}\n"
            f"💰 {sc('Refunded')} : ⚡ {refund:.2f} Z\n{DIVIDER}")
    threading.Thread(target=_send, args=(user_id, text), daemon=True).start()

def notify_balance_added(user_id: int, amount: float):
    text = (f"{DIVIDER}\n💰 {sc('Balance Added')}\n{DIVIDER}\n"
            f"⚡ {sc('Amount')} : {amount:.2f} Z {sc('added to your wallet!')}\n{DIVIDER}")
    threading.Thread(target=_send, args=(user_id, text), daemon=True).start()

def notify_balance_rejected(user_id: int, amount: float):
    text = (f"{DIVIDER}\n❌ {sc('Balance Request Rejected')}\n{DIVIDER}\n"
            f"⚡ {sc('Your request for')} {amount:.2f} Z {sc('was rejected.')}\n"
            f"💬 {sc('Contact support for more info.')}\n{DIVIDER}")
    threading.Thread(target=_send, args=(user_id, text), daemon=True).start()

def notify_transfer_sent(sender_id: int, receiver_name: str, amount: float, fee: float):
    text = (f"{DIVIDER}\n💸 {sc('Transfer Sent')}\n{DIVIDER}\n"
            f"📤 {sc('To')} : {receiver_name}\n"
            f"⚡ {sc('Amount')} : {amount:.2f} Z\n"
            f"💳 {sc('Fee')} : {fee:.2f} Z\n{DIVIDER}")
    threading.Thread(target=_send, args=(sender_id, text), daemon=True).start()

def notify_transfer_received(receiver_id: int, sender_name: str, amount: float):
    text = (f"{DIVIDER}\n💰 {sc('ZAP Received!')}\n{DIVIDER}\n"
            f"📥 {sc('From')} : {sender_name}\n"
            f"⚡ {sc('Amount')} : {amount:.2f} Z\n{DIVIDER}")
    threading.Thread(target=_send, args=(receiver_id, text), daemon=True).start()

def notify_referral_bonus(referrer_id: int, new_user_name: str, bonus: float, level: int):
    text = (f"{DIVIDER}\n👫 {sc('Referral Bonus!')}\n{DIVIDER}\n"
            f"👤 {sc('New member')} : {new_user_name}\n"
            f"🔢 {sc('Level')} : {level}\n"
            f"⚡ {sc('Bonus')} : +{bonus} Z\n{DIVIDER}")
    threading.Thread(target=_send, args=(referrer_id, text), daemon=True).start()

def notify_level_up(user_id: int, new_level: str, discount: float):
    from database import get_level_emoji
    emoji = get_level_emoji(new_level)
    text = (f"{DIVIDER}\n🎉 {sc('Level Up!')}\n{DIVIDER}\n"
            f"🏅 {sc('New Level')} : {emoji} {sc(new_level)}\n"
            f"💎 {sc('Discount')} : {discount}%\n{DIVIDER}")
    threading.Thread(target=_send, args=(user_id, text), daemon=True).start()

def notify_admin_balance_request(admin_id: int, user_id: int, user_name: str,
                                  amount: float, req_id: int, screenshot_id: str = None):
    from keyboards import balance_request_kb
    text = (f"{DIVIDER}\n📥 {sc('New Balance Request')}\n{DIVIDER}\n"
            f"👤 {sc('User')} : {user_name} ({user_id})\n"
            f"⚡ {sc('Amount')} : {amount:.2f} Z\n"
            f"🆔 {sc('Request ID')} : #{req_id}\n{DIVIDER}")
    try:
        if screenshot_id and _bot:
            _bot.send_photo(admin_id, screenshot_id, caption=text,
                            reply_markup=balance_request_kb(req_id))
        else:
            _send(admin_id, text, balance_request_kb(req_id))
    except Exception as e:
        logger.warning(f'Admin notify error: {e}')

def notify_admins(text: str, reply_markup=None):
    for admin_id in config.ADMIN_IDS:
        try:
            if _bot:
                _bot.send_message(admin_id, text, parse_mode='HTML', reply_markup=reply_markup)
        except Exception as e:
            logger.warning(f'Admin notify {admin_id}: {e}')

def notify_gift_redeemed(user_id: int, amount: float, code: str):
    text = (f"{DIVIDER}\n🎁 {sc('Gift Code Redeemed!')}\n{DIVIDER}\n"
            f"🎟️ {sc('Code')} : {code}\n"
            f"⚡ {sc('Reward')} : +{amount:.2f} Z\n{DIVIDER}")
    threading.Thread(target=_send, args=(user_id, text), daemon=True).start()

def notify_leaderboard_prize(user_id: int, rank: int, prize: float):
    medals = {1: '🥇', 2: '🥈', 3: '🥉'}
    text = (f"{DIVIDER}\n🏆 {sc('Leaderboard Prize!')}\n{DIVIDER}\n"
            f"{medals.get(rank, '🏅')} {sc('Rank')} #{rank}\n"
            f"⚡ {sc('Prize')} : +{prize:.2f} Z\n{DIVIDER}")
    threading.Thread(target=_send, args=(user_id, text), daemon=True).start()
