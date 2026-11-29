import json
import time
import aiosqlite
from cryptography.fernet import Fernet
from .config import DATABASE_URL, ENCRYPTION_KEY, SESSION_TTL_SECONDS

class SessionStore:
    def __init__(self):
        if not ENCRYPTION_KEY:
            raise RuntimeError("ENCRYPTION_KEY не задан")
        self.cipher = Fernet(ENCRYPTION_KEY.encode())

    async def init(self):
        async with aiosqlite.connect(DATABASE_URL) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY, data BLOB NOT NULL,
                    created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL
                )
            """)
            await db.commit()

    async def save(self, token: str, accounts: list):
        payload = json.dumps(accounts).encode()
        encrypted = self.cipher.encrypt(payload)
        now = int(time.time())
        async with aiosqlite.connect(DATABASE_URL) as db:
            await db.execute(
                "INSERT OR REPLACE INTO sessions (token, data, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (token, encrypted, now, now + SESSION_TTL_SECONDS)
            )
            await db.commit()

    async def load(self, token: str):
        async with aiosqlite.connect(DATABASE_URL) as db:
            async with db.execute("SELECT data, expires_at FROM sessions WHERE token = ?", (token,)) as cursor:
                row = await cursor.fetchone()
                if not row: return None
                data, expires_at = row
                if time.time() > expires_at:
                    await self.delete(token)
                    return None
                return json.loads(self.cipher.decrypt(data).decode())

    async def delete(self, token: str):
        async with aiosqlite.connect(DATABASE_URL) as db:
            await db.execute("DELETE FROM sessions WHERE token = ?", (token,))
            await db.commit()

    async def cleanup_expired(self):
        async with aiosqlite.connect(DATABASE_URL) as db:
            await db.execute("DELETE FROM sessions WHERE expires_at < ?", (int(time.time()),))
            await db.commit()