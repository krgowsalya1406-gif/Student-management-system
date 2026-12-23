import os
from datetime import timedelta
from urllib.parse import urlparse, unquote


def _bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes")


class Config:
    def __init__(self):
        self.PRODUCTION = os.getenv("APP_ENV", "development") == "production"
        self.SECRET_KEY = os.getenv("SECRET_KEY", "")
        if not self.SECRET_KEY:
            if self.PRODUCTION:
                raise RuntimeError("SECRET_KEY must be set in production")
            self.SECRET_KEY = "dev-only-secret"
        url = os.getenv("MYSQL_URL")
        if url:
            u = urlparse(url)
            self.DB = dict(host=u.hostname, port=u.port or 3306, user=unquote(u.username or ""),
                           password=unquote(u.password or ""), database=u.path.lstrip("/"))
        else:
            self.DB = dict(host=os.getenv("MYSQL_HOST", "127.0.0.1"), port=int(os.getenv("MYSQL_PORT", "3306")),
                           user=os.getenv("MYSQL_USER", "root"), password=os.getenv("MYSQL_PASSWORD", ""),
                           database=os.getenv("MYSQL_DATABASE", "sms"))
        self.MYSQL_SSL = _bool("MYSQL_SSL")
        self.MYSQL_SSL_CA = os.getenv("MYSQL_SSL_CA", "")
        self.GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
        self.GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
        self.TIMEZONE = os.getenv("APP_TIMEZONE", "Asia/Kolkata")
        self.COLLEGE_NAME = os.getenv("COLLEGE_NAME", "CampusNexus College")
        self.LOW_ATTENDANCE = float(os.getenv("LOW_ATTENDANCE_PERCENT", "75"))
        self.MAX_CONTENT_LENGTH = 5 * 1024 * 1024
        self.SESSION_COOKIE_HTTPONLY = True
        self.SESSION_COOKIE_SAMESITE = "Lax"
        self.SESSION_COOKIE_SECURE = self.PRODUCTION
        self.PERMANENT_SESSION_LIFETIME = timedelta(hours=2)
