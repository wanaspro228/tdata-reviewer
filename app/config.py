import os

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
API_ID = int(os.getenv("API_ID", "2040"))
API_HASH = os.getenv("API_HASH", "b18441a1ff607e10a989891a54620ff1")
MINI_APP_URL = os.getenv("MINI_APP_URL", "https://tdata-reviewer-wanaspro.msk1.amvera.tech")
ENCRYPTION_KEY = os.getenv("ENCRYPTION_KEY", "")
DATABASE_URL = os.getenv("DATABASE_URL", "/data/sessions.db")
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "/data/uploads")
FILE_TTL_SECONDS = int(os.getenv("FILE_TTL_SECONDS", "900"))
SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS", "3600"))
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "*").split(",")

os.makedirs(UPLOAD_DIR, exist_ok=True)
