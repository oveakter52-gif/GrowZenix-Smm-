import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN: str = os.getenv('BOT_TOKEN', '')
ADMIN_IDS: list = [int(x.strip()) for x in os.getenv('ADMIN_IDS', '').split(',') if x.strip()]
SMM_API_URL: str = os.getenv('SMM_API_URL', '')
SMM_API_KEY: str = os.getenv('SMM_API_KEY', '')
DB_PATH: str = os.getenv('DB_PATH', 'nexus_smm.db')
LOG_FILE: str = os.getenv('LOG_FILE', 'errors.log')

BOT_NAME = '⚡ NEXUS SMM'
CURRENCY = 'Z'
CURRENCY_EMOJI = '⚡'
ORDER_PREFIX = '#NX-'
ITEMS_PER_PAGE = 10

LEVEL_THRESHOLDS = {
    '🥉 Bʀᴏɴᴢᴇ': (0, 10, 0),
    '🥈 Sɪʟᴠᴇʀ': (11, 50, 5),
    '🥇 Gᴏʟᴅ': (51, 100, 10),
    '💎 Dɪᴀᴍᴏɴᴅ': (101, 500, 15),
    '👑 Lᴇɢᴇɴᴅ': (501, 999999, 20),
}

SPIN_PRIZES = [
    (10, 40),
    (25, 30),
    (50, 15),
    (100, 10),
    (500, 4),
    (0, 1),
]

SPIN_COOLDOWN_HOURS = 24

REFERRAL_L1 = 100
REFERRAL_L2 = 25
REFERRAL_L3 = 10
WELCOME_BONUS = 50

TRANSFER_FEE_PCT = 2
MIN_TRANSFER = 100
