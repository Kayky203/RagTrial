"""daily rate-limiting for public mode: per-ip and global caps, hashed ips."""

import hashlib
import secrets
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import Depends, Request

from app.config import Settings, get_settings

_TZ = ZoneInfo("America/Sao_Paulo")


class DailyLimiter:
    """per-ip and global daily counters.

    ips hashed with sha256 + random per-day salt; previous-day state discarded on rollover.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._day: str = ""
        self._salt: str = ""
        self._ip_counts: dict[str, int] = {}
        self._global_count: int = 0

    def _get_today(self) -> str:
        return datetime.now(_TZ).strftime("%Y-%m-%d")

    def _roll(self, today: str) -> None:
        """reset counters if day changed; must hold lock."""
        if self._day != today:
            self._day = today
            self._salt = secrets.token_hex(16)
            self._ip_counts = {}
            self._global_count = 0

    def _hash(self, ip: str) -> str:
        return hashlib.sha256(f"{self._salt}:{ip}".encode()).hexdigest()

    def check(self, ip: str, per_ip: int, global_cap: int) -> str | None:
        """returns None if allowed; 'ip_limit' or 'global_limit' if over limit."""
        today = self._get_today()
        with self._lock:
            self._roll(today)
            if global_cap > 0 and self._global_count >= global_cap:
                return "global_limit"
            if per_ip > 0:
                h = self._hash(ip)
                if self._ip_counts.get(h, 0) >= per_ip:
                    return "ip_limit"
            return None

    def record(self, ip: str) -> None:
        """record a successful answer; call only after a successful llm answer."""
        today = self._get_today()
        with self._lock:
            self._roll(today)
            h = self._hash(ip)
            self._ip_counts[h] = self._ip_counts.get(h, 0) + 1
            self._global_count += 1

    def remaining(self, ip: str, per_ip: int, global_cap: int) -> int | None:
        """returns questions remaining for ip; None if both limits are 0 (unlimited)."""
        if per_ip == 0 and global_cap == 0:
            return None
        today = self._get_today()
        with self._lock:
            self._roll(today)
            h = self._hash(ip)
            ip_used = self._ip_counts.get(h, 0)
            if per_ip > 0 and global_cap > 0:
                return max(0, min(per_ip - ip_used, global_cap - self._global_count))
            if per_ip > 0:
                return max(0, per_ip - ip_used)
            return max(0, global_cap - self._global_count)

    def reset(self) -> None:
        with self._lock:
            self._day = ""
            self._salt = ""
            self._ip_counts = {}
            self._global_count = 0


_limiter = DailyLimiter()


class LimitExceeded(Exception):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def client_ip(request: Request, public_mode: bool) -> str:
    if public_mode:
        cf = request.headers.get("cf-connecting-ip", "").strip()
        if cf:
            return cf
    return request.client.host if request.client else "unknown"


def public_rate_check(
    request: Request,
    s: Settings = Depends(get_settings),  # noqa: B008
) -> str:
    """fastapi dependency. returns client ip. raises LimitExceeded if over limit."""
    if not s.public_mode:
        return ""
    ip = client_ip(request, public_mode=True)
    code = _limiter.check(ip, s.rate_limit_per_ip, s.rate_limit_global)
    if code:
        raise LimitExceeded(code)
    return ip
