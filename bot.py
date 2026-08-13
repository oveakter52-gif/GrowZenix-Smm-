import logging
import sys
import os
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[
        logging.FileHandler('errors.log'),
        logging.StreamHandler(sys.stdout),
    ]
)
logger = logging.getLogger(__name__)

import telebot
import config
import database as db
import notifier
import order_queue
import scheduler

def main():
    if not config.BOT_TOKEN:
        logger.error('BOT_TOKEN is not set in .env')
        sys.exit(1)

    logger.info(f'Starting {config.BOT_NAME}...')

    db.init_db()
    logger.info('Database initialized.')

    bot = telebot.TeleBot(config.BOT_TOKEN, threaded=True, num_threads=8)
    bot.skip_pending = True

    notifier.set_bot(bot)

    import user_panel
    import admin_panel
    import admin_user_manager
    import admin_order_manager
    import admin_service_manager
    import admin_settings
    import admin_finance
    import admin_broadcast
    import admin_analytics
    import admin_ui_customizer
    import admin_security_center

    user_panel.register_handlers(bot)
    admin_panel.register_handlers(bot)
    admin_user_manager.register_handlers(bot)
    admin_order_manager.register_handlers(bot)
    admin_service_manager.register_handlers(bot)
    admin_settings.register_handlers(bot)
    admin_finance.register_handlers(bot)
    admin_broadcast.register_handlers(bot)
    admin_analytics.register_handlers(bot)
    admin_ui_customizer.register_handlers(bot)
    admin_security_center.register_handlers(bot)

    order_queue.start_worker()
    logger.info('Order queue worker started.')

    scheduler.start(bot)
    logger.info('Scheduler started.')

    logger.info(f'{config.BOT_NAME} is running. Admin IDs: {config.ADMIN_IDS}')

    @bot.message_handler(func=lambda m: True)
    def catch_all(message):
        pass

    try:
        bot.infinity_polling(timeout=30, long_polling_timeout=30, restart_on_change=False)
    except Exception as e:
        logger.error(f'Polling error: {e}')
        scheduler.stop()
        order_queue.stop_worker()
        sys.exit(1)

if __name__ == '__main__':
    main()
