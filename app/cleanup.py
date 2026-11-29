import os, time, asyncio, shutil
from .config import UPLOAD_DIR, FILE_TTL_SECONDS
from .storage import SessionStore

async def cleanup_loop(store: SessionStore):
    await asyncio.sleep(30)
    while True:
        try:
            now = time.time()
            if os.path.exists(UPLOAD_DIR):
                for fname in os.listdir(UPLOAD_DIR):
                    path = os.path.join(UPLOAD_DIR, fname)
                    if os.path.isfile(path) and now - os.path.getmtime(path) > FILE_TTL_SECONDS:
                        try: os.remove(path)
                        except Exception: pass
                    elif os.path.isdir(path):
                        try: shutil.rmtree(path, ignore_errors=True)
                        except Exception: pass
            await store.cleanup_expired()
        except Exception as e:
            print(f"Cleanup error: {e}")
        await asyncio.sleep(60)