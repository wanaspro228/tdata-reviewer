import os, zipfile, shutil, asyncio
from opentele.td import TDesktop
from opentele.api import API, UseCurrentSession
from telethon.sessions import StringSession

class TDataParseError(Exception):
    def __init__(self, message: str, code: str = "UNKNOWN"):
        super().__init__(message)
        self.code = code

class TDataParser:
    def __init__(self, zip_path: str, extract_dir: str):
        self.zip_path = zip_path
        self.extract_dir = extract_dir

    async def parse(self) -> list:
        await asyncio.to_thread(self._extract)
        tdata_path = self._find_tdata_dir()
        if not tdata_path:
            raise TDataParseError("Папка tdata не найдена", "TDATA_NOT_FOUND")
        try:
            accounts = await asyncio.to_thread(self._load_accounts, tdata_path)
        except Exception as e:
            err = str(e).lower()
            if "password" in err or "decrypt" in err:
                raise TDataParseError("TData защищён паролем", "TDATA_PASSWORD_PROTECTED")
            raise TDataParseError(f"Ошибка: {e}", "TDATA_PARSE_ERROR")
        if not accounts:
            raise TDataParseError("Аккаунты не найдены", "NO_ACCOUNTS")
        return accounts

    def _extract(self):
        os.makedirs(self.extract_dir, exist_ok=True)
        with zipfile.ZipFile(self.zip_path, 'r') as z:
            z.extractall(self.extract_dir)

    def _find_tdata_dir(self):
        for root, dirs, _ in os.walk(self.extract_dir):
            if os.path.basename(root).lower() == "tdata": return root
            for d in dirs:
                if d.lower() == "tdata": return os.path.join(root, d)
        return None

    def _load_accounts(self, tdata_path: str) -> list:
        tdesk = TDesktop(basePath=tdata_path)
        if not tdesk.accounts: return []
        accounts = []
        api = API.TelegramDesktop(api_id=2040, api_hash="b18441a1ff607e10a989891a54620ff1")
        for i, acc in enumerate(tdesk.accounts):
            if not acc.MTP: continue
            try:
                client = acc.ToTelethon(api=api, session=StringSession(), flag=UseCurrentSession)
                accounts.append({
                    "index": i, "user_id": acc.UserId, "dc_id": acc.MainDcId,
                    "session": client.session.save(), "phone": None
                })
            except Exception as e:
                print(f"Skip {i}: {e}")
        return accounts

    def cleanup(self):
        try:
            if os.path.exists(self.extract_dir): shutil.rmtree(self.extract_dir, ignore_errors=True)
            if os.path.exists(self.zip_path): os.remove(self.zip_path)
        except Exception: pass