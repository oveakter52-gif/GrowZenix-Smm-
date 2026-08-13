import queue
import threading
import logging
import database as db
import api_handler
import cache

logger = logging.getLogger(__name__)

_order_queue: queue.Queue = queue.Queue()
_worker_thread: threading.Thread = None
_running = False

def start_worker():
    global _worker_thread, _running
    _running = True
    _worker_thread = threading.Thread(target=_process_loop, daemon=True)
    _worker_thread.start()

def stop_worker():
    global _running
    _running = False

def enqueue(order_id: int, user_id: int, api_service_id: str, link: str, quantity: int):
    _order_queue.put({
        'order_id': order_id,
        'user_id': user_id,
        'api_service_id': api_service_id,
        'link': link,
        'quantity': quantity,
    })

def _process_loop():
    while _running:
        try:
            item = _order_queue.get(timeout=5)
            _process_order(item)
            _order_queue.task_done()
        except queue.Empty:
            continue
        except Exception as e:
            logger.error(f'Queue worker error: {e}')

def _process_order(item: dict):
    order_id = item['order_id']
    try:
        result = api_handler.place_order(
            item['api_service_id'], item['link'], item['quantity']
        )
        if 'error' in result:
            db.update_order(order_id, status='Cancelled', api_order_id=None)
            order = db.get_order(order_id)
            if order:
                db.add_balance(order['user_id'], order['cost'], 'Order failed refund', 'refund')
                db.get_conn().execute(
                    'UPDATE users SET cancelled_orders=cancelled_orders+1 WHERE user_id=?',
                    (order['user_id'],))
                db.get_conn().commit()
            _notify_order_fail(item['user_id'], order_id, result.get('error', 'Unknown error'))
        else:
            api_order_id = str(result.get('order', ''))
            db.update_order(order_id, status='In progress', api_order_id=api_order_id)
            _notify_order_placed(item['user_id'], order_id, api_order_id)
    except Exception as e:
        logger.error(f'Process order {order_id} error: {e}')
        db.update_order(order_id, status='Cancelled')
        order = db.get_order(order_id)
        if order:
            db.add_balance(order['user_id'], order['cost'], 'Order failed refund', 'refund')

def _notify_order_placed(user_id: int, order_id: int, api_order_id: str):
    cache.set(f'notify_placed_{order_id}', {'user_id': user_id, 'api_order_id': api_order_id}, ttl=60)

def _notify_order_fail(user_id: int, order_id: int, error: str):
    cache.set(f'notify_failed_{order_id}', {'user_id': user_id, 'error': error}, ttl=60)

def get_queue_size() -> int:
    return _order_queue.qsize()
