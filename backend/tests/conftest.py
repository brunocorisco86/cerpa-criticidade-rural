import os

# Tests run in explicit non-production mode with isolated in-memory SQLite.
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-ephemeral-signing-key-at-least-32-chars")
