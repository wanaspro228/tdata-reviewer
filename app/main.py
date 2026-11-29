import os, uuid, asyncio, threading
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from .config import BOT_TOKEN, MINI_APP_URL, UPLOAD_DIR, ALLOWED_ORIGINS
from .storage import SessionStore
from .parser import TDataParser, TDataParseError
from .cleanup import cleanup_loop

limiter = Limiter(key_func=get_remote_address)
store = SessionStore()

@asynccontextmanager
async def lifespan(app: FastAPI):
    await store.init()
    task = asyncio.create_task(cleanup_loop(store))
    yield
    task.cancel()

app = FastAPI(title="TData Viewer API", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, lambda r, e: JSONResponse(status_code=429, content={"error": "Too many requests"}))
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["*"])

STATIC_DIR = os.path.join(os.path.dirname(__file__), "..", "static")
os.makedirs(STATIC_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/")
async def serve_frontend():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

async def bot_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔐 TData Viewer\n\nОтправьте ZIP-архив с папкой tdata.\n⚠️ Используйте только со своими аккаунтами.")

async def bot_handle_doc(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    doc = update.message.document
    if not doc.file_name.lower().endswith('.zip'):
        await update.message.reply_text("❌ Нужен ZIP-архив")
        return
    msg = await update.message.reply_text("⏳ Обработка...")
    file = await ctx.bot.get_file(doc.file_id)
    token = uuid.uuid4().hex
    zip_path = os.path.join(UPLOAD_DIR, f"{token}.zip")
    extract_dir = os.path.join(UPLOAD_DIR, token)
    await file.download_to_drive(zip_path)
    parser = TDataParser(zip_path, extract_dir)
    try:
        accounts = await parser.parse()
        await store.save(token, accounts)
        keyboard = [[InlineKeyboardButton("🚀 Открыть Viewer", web_app=InlineKeyboardButton.WebAppInfo(url=f"{MINI_APP_URL}?token={token}") )]]
        await msg.edit_text(f"✅ Найдено аккаунтов: {len(accounts)}\n⏱ Сессия активна 1 час", reply_markup=InlineKeyboardMarkup(keyboard))
    except TDataParseError as e:
        msgs = {"TDATA_NOT_FOUND": "❌ Папка tdata не найдена", "TDATA_PASSWORD_PROTECTED": "❌ TData защищён паролем", "NO_ACCOUNTS": "❌ Аккаунты не найдены", "TDATA_PARSE_ERROR": f"❌ {e}"}
        await msg.edit_text(msgs.get(e.code, f"❌ {e}"))
    except Exception as e:
        await msg.edit_text(f"❌ Ошибка: {e}")
    finally:
        parser.cleanup()

def start_bot():
    if not BOT_TOKEN: return
    application = Application.builder().token(BOT_TOKEN).build()
    application.add_handler(CommandHandler("start", bot_start))
    application.add_handler(MessageHandler(filters.Document.ALL, bot_handle_doc))
    application.run_polling(allowed_updates=Update.ALL_TYPES)

@app.get("/api/sessions/{token}")
@limiter.limit("20/minute")
async def get_session(request: Request, token: str):
    accounts = await store.load(token)
    if not accounts: raise HTTPException(404, "Сессия не найдена")
    return {"accounts": accounts}

@app.post("/api/sessions/{token}/delete")
@limiter.limit("10/minute")
async def delete_session(request: Request, token: str):
    await store.delete(token)
    return {"ok": True}

if __name__ == "__main__":
    if BOT_TOKEN: threading.Thread(target=start_bot, daemon=True).start()
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)