import time
import threading

_cache: dict = {}
_lock = threading.Lock()

def set(key: str, value, ttl: int = 300):
    with _lock:
        _cache[key] = (value, time.time() + ttl)

def get(key: str):
    with _lock:
        item = _cache.get(key)
        if item is None:
            return None
        value, expires_at = item
        if time.time() > expires_at:
            del _cache[key]
            return None
        return value

def delete(key: str):
    with _lock:
        _cache.pop(key, None)

def delete_prefix(prefix: str):
    with _lock:
        keys = [k for k in _cache if k.startswith(prefix)]
        for k in keys:
            del _cache[k]

def set_permanent(key: str, value):
    with _lock:
        _cache[key] = (value, float('inf'))

def get_permanent(key: str):
    with _lock:
        item = _cache.get(key)
        if item is None:
            return None
        return item[0]

_user_states: dict = {}
_state_lock = threading.Lock()

def set_state(user_id: int, state: dict):
    with _state_lock:
        _user_states[user_id] = state

def get_state(user_id: int) -> dict:
    with _state_lock:
        return _user_states.get(user_id, {})

def clear_state(user_id: int):
    with _state_lock:
        _user_states.pop(user_id, None)

def update_state(user_id: int, key: str, value):
    with _state_lock:
        if user_id not in _user_states:
            _user_states[user_id] = {}
        _user_states[user_id][key] = value
