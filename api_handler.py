import requests
import logging
import threading
import database as db
import cache

logger = logging.getLogger(__name__)

_session_lock = threading.Lock()
_session: requests.Session = None

def get_session() -> requests.Session:
    global _session
    with _session_lock:
        if _session is None:
            _session = requests.Session()
            adapter = requests.adapters.HTTPAdapter(pool_connections=10, pool_maxsize=20, max_retries=2)
            _session.mount('http://', adapter)
            _session.mount('https://', adapter)
        return _session

def _get_api_config() -> tuple:
    url = db.get_setting('smm_api_url') or ''
    key = db.get_setting('smm_api_key') or ''
    return url.rstrip('/'), key

def _call(action: str, extra: dict = None) -> dict:
    url, key = _get_api_config()
    if not url or not key:
        return {'error': 'API not configured'}
    payload = {'key': key, 'action': action}
    if extra:
        payload.update(extra)
    try:
        resp = get_session().post(url, data=payload, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        return data
    except requests.exceptions.ConnectionError:
        return {'error': 'Cannot connect to API'}
    except requests.exceptions.Timeout:
        return {'error': 'API timeout'}
    except Exception as e:
        logger.error(f'API call error ({action}): {e}')
        return {'error': str(e)}

def get_services_from_api() -> list:
    cached = cache.get('api_services')
    if cached:
        return cached
    data = _call('services')
    if isinstance(data, list):
        cache.set('api_services', data, ttl=300)
        return data
    return []

def place_order(service_id: str, link: str, quantity: int) -> dict:
    return _call('add', {'service': service_id, 'link': link, 'quantity': quantity})

def get_order_status(api_order_id: str) -> dict:
    return _call('status', {'order': api_order_id})

def get_multiple_order_status(api_order_ids: list) -> dict:
    return _call('status', {'orders': ','.join(str(i) for i in api_order_ids)})

def get_api_balance() -> dict:
    return _call('balance')

def test_connection() -> tuple:
    result = get_api_balance()
    if 'error' in result:
        return False, result['error']
    return True, result.get('balance', 'N/A')

def sync_orders():
    conn = db.get_conn()
    pending = conn.execute(
        "SELECT order_id, api_order_id FROM orders WHERE status IN ('Pending','In progress') AND api_order_id IS NOT NULL"
    ).fetchall()
    if not pending:
        return
    ids = [row['api_order_id'] for row in pending]
    if len(ids) == 1:
        result = get_order_status(ids[0])
        results = {ids[0]: result}
    else:
        result = get_multiple_order_status(ids)
        results = result if isinstance(result, dict) else {}
    status_map = {
        'Completed': 'Completed', 'completed': 'Completed',
        'In progress': 'In progress', 'Pending': 'Pending',
        'Canceled': 'Cancelled', 'Cancelled': 'Cancelled',
        'Partial': 'Partial',
    }
    for row in pending:
        api_id = row['api_order_id']
        if api_id not in results:
            continue
        info = results[api_id]
        if not isinstance(info, dict):
            continue
        new_status = status_map.get(info.get('status', ''), None)
        if new_status:
            kwargs = {'status': new_status}
            if 'start_count' in info:
                kwargs['start_count'] = info['start_count']
            if 'remains' in info:
                kwargs['remains'] = info['remains']
            db.update_order(row['order_id'], **kwargs)
            if new_status == 'Completed':
                order = db.get_order(row['order_id'])
                if order:
                    conn2 = db.get_conn()
                    conn2.execute("UPDATE users SET completed_orders=completed_orders+1 WHERE user_id=?",
                                  (order['user_id'],))
                    conn2.commit()
            elif new_status == 'Cancelled':
                order = db.get_order(row['order_id'])
                if order:
                    db.add_balance(order['user_id'], order['cost'], 'Order refund', 'refund')
                    conn2 = db.get_conn()
                    conn2.execute("UPDATE users SET cancelled_orders=cancelled_orders+1 WHERE user_id=?",
                                  (order['user_id'],))
                    conn2.commit()
