"""
In-memory stores for sessions and users.

The app keeps no database: a check lives in memory for 24 hours (enough for a
conversation and for opening its forms and report), and nothing personal is
written to disk. Restarting the server clears everything, which is the
intended privacy behaviour for a CSC / demo deployment.
"""
import copy
import hashlib
import logging
import secrets
import threading
import time
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

SESSION_TTL_SECONDS = 24 * 3600


class SessionStore:
    """Conversation state per session id (shared by the website and WhatsApp)."""

    _data: Dict[str, Dict[str, Any]] = {}
    _lock = threading.Lock()

    def _expired(self, item: Dict[str, Any]) -> bool:
        return item.get("_expires", 0) < time.time()

    def get_session(self, session_id: str) -> Optional[dict]:
        with self._lock:
            item = self._data.get(session_id)
            if not item:
                return None
            if self._expired(item):
                self._data.pop(session_id, None)
                return None
            return copy.deepcopy({k: v for k, v in item.items() if k != "_expires"})

    def update_session(self, session_id: str, session_data: dict) -> None:
        now = datetime.utcnow().isoformat()
        with self._lock:
            created = (self._data.get(session_id) or {}).get("created_at") or now
            item = copy.deepcopy(session_data)
            item.update({"session_id": session_id, "updated_at": now, "created_at": item.get("created_at") or created,
                         "_expires": time.time() + SESSION_TTL_SECONDS})
            self._data[session_id] = item

    def delete_session(self, session_id: str) -> bool:
        with self._lock:
            return self._data.pop(session_id, None) is not None

    def list_sessions(self, limit: int = 20) -> List[dict]:
        with self._lock:
            items = [v for v in self._data.values() if not self._expired(v)]
        items.sort(key=lambda s: s.get("updated_at") or "", reverse=True)
        return [copy.deepcopy({k: v for k, v in s.items() if k != "_expires"}) for s in items[:limit]]


class UserStore:
    """Demo accounts (email/password or mocked Aadhaar OTP), kept in memory only."""

    _users: Dict[str, Dict[str, Any]] = {}
    _lock = threading.Lock()

    @staticmethod
    def _hash_password(password: str, salt: Optional[str] = None) -> tuple:
        salt = salt or secrets.token_hex(16)
        return hashlib.sha256(f"{salt}{password}".encode()).hexdigest(), salt

    @staticmethod
    def _hash_aadhaar(aadhaar: str) -> str:
        return hashlib.sha256(f"aadhaar_salt_{aadhaar}".encode()).hexdigest()

    @staticmethod
    def _public(user: dict) -> dict:
        return {k: user.get(k) for k in ("user_id", "email", "name", "phone", "aadhaar_masked", "created_at")
                if user.get(k) is not None}

    def _find(self, **match) -> Optional[dict]:
        with self._lock:
            return next((u for u in self._users.values() if all(u.get(k) == v for k, v in match.items())), None)

    def _issue_token(self, user: dict) -> dict:
        token = secrets.token_urlsafe(32)
        expiry = (datetime.utcnow() + timedelta(days=7)).isoformat()
        with self._lock:
            user.update({"auth_token": token, "token_expiry": expiry, "last_login": datetime.utcnow().isoformat()})
        return {**self._public(user), "token": token, "token_expiry": expiry}

    def create_user(self, email: str, password: str, name: str, phone: str = None) -> Optional[dict]:
        email = email.lower().strip()
        if self._find(email=email):
            return None
        password_hash, salt = self._hash_password(password)
        now = datetime.utcnow().isoformat()
        user = {"user_id": str(uuid.uuid4()), "email": email, "name": name.strip(), "phone": phone,
                "password_hash": password_hash, "salt": salt, "created_at": now, "is_active": True}
        with self._lock:
            self._users[user["user_id"]] = user
        return self._public(user)

    def get_user_by_email(self, email: str) -> Optional[dict]:
        return self._find(email=email.lower().strip())

    def authenticate(self, email: str, password: str) -> Optional[dict]:
        user = self.get_user_by_email(email)
        if not user or not user.get("is_active", True):
            return None
        computed, _ = self._hash_password(password, user["salt"])
        if not secrets.compare_digest(computed, user["password_hash"]):
            return None
        return self._issue_token(user)

    def get_user_by_token(self, token: str) -> Optional[dict]:
        user = self._find(auth_token=token) if token else None
        if not user:
            return None
        if datetime.utcnow() > datetime.fromisoformat(user["token_expiry"]):
            return None
        return self._public(user)

    def logout(self, token: str) -> bool:
        user = self._find(auth_token=token) if token else None
        if not user:
            return False
        with self._lock:
            user.pop("auth_token", None)
            user.pop("token_expiry", None)
        return True

    def get_or_create_by_aadhaar(self, aadhaar: str) -> Optional[dict]:
        aadhaar_hash = self._hash_aadhaar(aadhaar)
        user = self._find(aadhaar_hash=aadhaar_hash)
        if not user:
            user = {"user_id": str(uuid.uuid4()), "aadhaar_hash": aadhaar_hash,
                    "aadhaar_masked": f"XXXX-XXXX-{aadhaar[-4:]}", "name": f"User {aadhaar[-4:]}",
                    "created_at": datetime.utcnow().isoformat(), "is_active": True, "auth_method": "aadhaar"}
            with self._lock:
                self._users[user["user_id"]] = user
        return self._issue_token(user)
