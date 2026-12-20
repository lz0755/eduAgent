import os
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from sqlalchemy.engine import URL, make_url


@dataclass(frozen=True)
class Settings:
    database: URL
    demo: bool
    origin: str
    lifetime: int = 3600

    @classmethod
    def load(cls):
        if not os.getenv("DATABASE_URL"):
            raise RuntimeError("Set DATABASE_URL for the local demo before startup")
        url = make_url(os.environ["DATABASE_URL"])
        origin = os.getenv("DEMO_ORIGIN", "http://127.0.0.1:5173")
        site = urlsplit(origin)
        if (site.scheme not in {"http", "https"} or site.hostname not in {"localhost", "127.0.0.1"}
                or site.username is not None or site.password is not None
                or site.netloc.endswith(":") or site.port == 0
                or site.path or site.query or site.fragment
                or origin != f"{site.scheme}://{site.netloc}"):
            raise ValueError("Invalid local demo origin")
        return cls(url, os.getenv("APP_ENV") == "demo", origin)

    def require_sandbox(self):
        url = self.database
        if any(os.getenv(name) for name in ("PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS")):
            raise RuntimeError("Refusing libpq environment overrides for the demo database")
        if (not self.demo or url.drivername != "postgresql+psycopg"
                or url.host != "127.0.0.1" or url.port is None or url.username != "eduagent"
                or url.query or not re.fullmatch(r"eduagent_(demo|test_[0-9a-f]{16})", url.database or "")):
            raise RuntimeError("An explicit, local EduAgent demo/test database is required")
