import time
from functools import wraps

import jwt
from flask import request, jsonify

JWT_SECRET = "THIS_IS_A_LONG_RANDOM_SECRET_AT_LEAST_32_BYTES_12345"
JWT_ALG = "HS256"
JWT_EXP_SECONDS = 60 * 60 * 8  # 8h

ROLE_ORDER = {"viewer": 1, "operator": 2, "admin": 3}

def create_token(user_id, username, role):
    now = int(time.time())
    payload = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "iat": now,
        "exp": now + JWT_EXP_SECONDS,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)

def _get_token_from_request():
    t = request.cookies.get("token")
    if t:
        return t

    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth.split(" ", 1)[1].strip() or None

    return None

def _decode_token_or_none():
    token = _get_token_from_request()
    if not token:
        return None
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
    except Exception:
        return None

def require_role(min_role):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            payload = _decode_token_or_none()
            if not payload:
                return jsonify({"error": "unauthorized"}), 401

            user_role = payload.get("role") or "viewer"
            if ROLE_ORDER.get(user_role, 0) < ROLE_ORDER.get(min_role, 0):
                return jsonify({"error": "forbidden"}), 403

            return fn(*args, **kwargs)

        return wrapper

    return decorator

def get_auth_payload():
    """Palauttaa JWT playloadin tai None"""
    return _decode_token_or_none()
