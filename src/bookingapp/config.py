"""Settings, read once at startup from the environment and the repo-root ``.env``.

Real environment variables take precedence over ``.env``. Every setting has a default, so
``.env`` is optional.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

#: backend/src/bookingapp/config.py -> repo root
REPO_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE = REPO_ROOT / ".env"

#: BCrypt hash of "admin", the documented default password.
DEFAULT_PASSWORD_HASH = "{bcrypt}$2a$10$lsaWdfIRh8z1fZHRy7vpD.dMoxz/iRHEw8NUknGUPHBUpwhnsXQzS"


class ConfigError(Exception):
    """A setting is missing or invalid; the backend must not start."""


def default_db_path() -> Path:
    """The same file whatever the working directory: ``~/.bookingapp/bookingapp.db``."""
    return Path.home() / ".bookingapp" / "bookingapp.db"


@dataclass(frozen=True)
class Settings:
    db_path: Path
    username: str
    #: Never shown in ``repr`` (logs, failure reports).
    password_hash: str = field(repr=False)
    profile: str = "dev"
    server_address: str = "127.0.0.1"
    server_port: int = 8080

    def __repr__(self) -> str:
        return (
            f"Settings(db_path={self.db_path!r}, username={self.username!r}, password_hash=****, "
            f"profile={self.profile!r}, server_address={self.server_address!r}, "
            f"server_port={self.server_port!r})"
        )

    @property
    def graphiql_enabled(self) -> bool:
        return self.profile == "dev"

    @classmethod
    def load(cls, environ: Mapping[str, str] | None = None, env_file: Path | None = ENV_FILE) -> Settings:
        """Reads the settings; ``environ`` wins over ``env_file``."""
        values: dict[str, str] = {}
        if env_file is not None and env_file.is_file():
            values.update({k: v for k, v in dotenv_values(env_file).items() if v is not None})
        values.update(os.environ if environ is None else environ)
        return cls.from_values(values)

    @classmethod
    def from_values(cls, values: Mapping[str, str]) -> Settings:
        raw_path = values.get("BOOKINGAPP_DB_PATH")
        # A relative path resolves against the working directory, as documented.
        db_path = Path(raw_path).absolute() if raw_path else default_db_path()

        username = values.get("BOOKINGAPP_AUTH_USERNAME", "eric.liu")
        password_hash = values.get("BOOKINGAPP_AUTH_PASSWORD_HASH", DEFAULT_PASSWORD_HASH)
        if not username.strip():
            raise ConfigError("BOOKINGAPP_AUTH_USERNAME must not be blank")
        if not password_hash.strip():
            raise ConfigError("BOOKINGAPP_AUTH_PASSWORD_HASH must not be blank")

        port_text = values.get("SERVER_PORT", "8080")
        try:
            port = int(port_text)
        except ValueError:
            raise ConfigError(f"SERVER_PORT must be a number, not {port_text!r}") from None

        return cls(
            db_path=db_path,
            username=username,
            password_hash=password_hash,
            profile=values.get("BOOKINGAPP_PROFILE", "dev"),
            server_address=values.get("SERVER_ADDRESS", "127.0.0.1"),
            server_port=port,
        )
