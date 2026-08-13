import re

PLATFORM_PATTERNS = {
    'Telegram': [r'(t\.me/|telegram\.me/)', ],
    'YouTube': [r'(youtube\.com/|youtu\.be/)'],
    'Instagram': [r'instagram\.com/'],
    'TikTok': [r'tiktok\.com/'],
    'Twitter': [r'(twitter\.com/|x\.com/)'],
    'Facebook': [r'facebook\.com/'],
    'Discord': [r'discord\.gg/'],
    'Spotify': [r'open\.spotify\.com/'],
}

def validate_url(url: str, platform: str = None) -> tuple:
    url = url.strip()
    if not url.startswith('http'):
        return False, 'URL must start with https://'
    if platform and platform in PLATFORM_PATTERNS:
        patterns = PLATFORM_PATTERNS[platform]
        matched = any(re.search(p, url) for p in patterns)
        if not matched:
            return False, f'Invalid {platform} URL. Example: {_example(platform)}'
    return True, None

def _example(platform: str) -> str:
    examples = {
        'Telegram': 'https://t.me/username',
        'YouTube': 'https://youtube.com/watch?v=...',
        'Instagram': 'https://instagram.com/username',
        'TikTok': 'https://tiktok.com/@username',
        'Twitter': 'https://x.com/username',
        'Facebook': 'https://facebook.com/page',
        'Discord': 'https://discord.gg/invite',
        'Spotify': 'https://open.spotify.com/track/...',
    }
    return examples.get(platform, 'https://...')

def validate_quantity(qty_str: str, min_qty: int, max_qty: int) -> tuple:
    try:
        qty = int(qty_str.strip())
    except (ValueError, AttributeError):
        return False, 'Please enter a valid number.'
    if qty < min_qty:
        return False, f'Minimum quantity is {min_qty:,}'
    if qty > max_qty:
        return False, f'Maximum quantity is {max_qty:,}'
    return True, qty

def validate_order_id(order_id: str) -> tuple:
    order_id = order_id.strip()
    if not re.match(r'^#NX-\d{5}$', order_id):
        return False, 'Invalid format. Use #NX-XXXXX (e.g. #NX-00001)'
    num = int(order_id[4:])
    return True, num

def validate_amount(amount_str: str, min_amount: float = 1) -> tuple:
    try:
        amount = float(amount_str.strip())
    except (ValueError, AttributeError):
        return False, 'Please enter a valid amount.'
    if amount < min_amount:
        return False, f'Minimum amount is {min_amount}'
    return True, amount

def sanitize(text: str) -> str:
    if not text:
        return ''
    return str(text).replace('\x00', '').strip()[:4096]
