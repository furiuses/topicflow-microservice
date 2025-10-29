from functools import wraps
from flask import jsonify
from flask_jwt_extended import verify_jwt_in_request, get_jwt
from models import Role, User, db

def role_required(*roles):
    def wrapper(fn):
        @wraps(fn)
        def decorator(*args, **kwargs):
            verify_jwt_in_request()
            claims = get_jwt()
            user_role = claims.get('role')
            if user_role not in roles:
                return jsonify({'error': 'Недостаточно прав'}), 403
            return fn(*args, **kwargs)
        return decorator
    return wrapper

def get_current_user_id():
    claims = get_jwt()
    return claims.get('sub')