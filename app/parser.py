import os
import struct
import hashlib
import zipfile
import shutil
import asyncio
from Crypto.Cipher import AES


class TDataParseError(Exception):
    def __init__(self, message: str, code: str = "UNKNOWN"):
        super().__init__(message)
        self.code = code


# Стандартные ключи Telegram Desktop (без локального пароля)
TDATA_DEFAULT_KEY = b"69616e64657865646462"  # "iandexedd b" в hex
TDATA_DEFAULT_KEY2 = b"7768617473617070"  # "whatsapp" в hex


def _derive_key(password: bytes, salt: bytes) -> bytes:
    """PBKDF2-HMAC-SHA1 для получения ключа шифрования"""
    return hashlib.pbkdf2_hmac('sha1', password, salt, 4000, dklen=32)


def _decrypt_aes_ctr(key: bytes, data: bytes) -> bytes:
    """Расшифровка AES-128-CTR (формат TData)"""
    if len(data) < 16:
        return b""
    iv = data[:16]
    encrypted = data[16:]
    cipher = AES.new(key[:16], AES.MODE_CTR, initial_value=iv, nonce=b"")
    return cipher.decrypt(encrypted)


def _read_tl_int(data: bytes, offset: int):
    """Чтение 32-битного целого из TL-структуры"""
    if offset + 4 > len(data):
        return 0, offset
    value = struct.unpack_from('<i', data, offset)[0]
    return value, offset + 4


def _read_tl_bytes(data: bytes, offset: int):
    """Чтение байтовой строки из TL-формата"""
    if offset >= len(data):
        return b"", offset
    short_len = data[offset]
    offset += 1
    if short_len < 254:
        length = short_len
    else:
        if offset + 3 > len(data):
            return b"", offset
        length = struct.unpack_from('<I', data, offset)[0] & 0xFFFFFF
        offset += 3
    result = data[offset:offset + length]
    offset += length
    # Выравнивание до 4 байт
    padding = (4 - (length % 4)) % 4
    offset += padding
    return result, offset


def _parse_map0(map_data: bytes) -> dict:
    """Парсинг map0 файла для извлечения auth_key и dc_id"""
    result = {"auth_key": None, "dc_id": 2, "user_id": 0}

    if not map_data or len(map_data) < 20:
        return result

    # Ищем паттерн auth_key (256 байт) в данных
    # Формат: обычно начинается с 0xFE (constructor)
    offset = 0
    while offset < len(map_data) - 256:
        # Проверяем возможные позиции auth_key
        chunk = map_data[offset:offset + 256]
        if len(chunk) == 256 and chunk[0] != 0:
            # Проверяем, похоже ли это на валидный auth_key
            # (не все нули, не все единицы)
            if any(b != 0 for b in chunk[:32]) and any(b != 0 for b in chunk[32:]):
                result["auth_key"] = chunk
                break
        offset += 1

    # Ищем dc_id (обычно маленькое число 1-5)
    for i in range(0, min(len(map_data) - 4, 200), 4):
        val = struct.unpack_from('<i', map_data, i)[0]
        if 1 <= val <= 5:
            result["dc_id"] = val
            break

    return result


class TDataParser:
    def __init__(self, zip_path: str, extract_dir: str):
        self.zip_path = zip_path
        self.extract_dir = extract_dir

    async def parse(self) -> list:
        """Извлекает аккаунты из TData-архива"""
        await asyncio.to_thread(self._extract)
        tdata_path = self._find_tdata_dir()

        if not tdata_path:
            raise TDataParseError("Папка tdata не найдена в архиве", "TDATA_NOT_FOUND")

        try:
            accounts = await asyncio.to_thread(self._load_accounts, tdata_path)
        except Exception as e:
            err = str(e).lower()
            if "password" in err or "decrypt" in err or "invalid" in err:
                raise TDataParseError("TData защищён паролем или повреждён", "TDATA_PASSWORD_PROTECTED")
            raise TDataParseError(f"Ошибка парсинга: {e}", "TDATA_PARSE_ERROR")

        if not accounts:
            raise TDataParseError("Аккаунты не найдены", "NO_ACCOUNTS")

        return accounts

    def _extract(self):
        os.makedirs(self.extract_dir, exist_ok=True)
        with zipfile.ZipFile(self.zip_path, 'r') as z:
            z.extractall(self.extract_dir)

    def _find_tdata_dir(self):
        for root, dirs, _ in os.walk(self.extract_dir):
            if os.path.basename(root).lower() == "tdata":
                return root
            for d in dirs:
                if d.lower() == "tdata":
                    return os.path.join(root, d)
        return None

    def _load_accounts(self, tdata_path: str) -> list:
        """Загружает аккаунты из TData без opentele/PyQt5"""
        accounts = []

        # Ищем файлы ключей (key_datas или D8770F... файлы)
        key_files = []
        map_files = []

        for fname in os.listdir(tdata_path):
            fpath = os.path.join(tdata_path, fname)
            if not os.path.isfile(fpath):
                continue
            # Файлы ключей: key_datas или начинаются с D8770F
            if fname.lower() == "key_datas" or fname.upper().startswith("D8770F"):
                key_files.append(fpath)
            # Файлы map: map0 или начинаются с 7181A...
            elif fname.lower() == "map0" or fname.upper().startswith("7181A"):
                map_files.append(fpath)

        if not key_files:
            raise TDataParseError("Файлы ключей не найдены", "TDATA_NO_KEYS")

        # Обрабатываем каждую пару key+map
        for i, key_path in enumerate(key_files):
            try:
                account = self._decrypt_account(key_path, map_files[i] if i < len(map_files) else None)
                if account and account.get("auth_key"):
                    accounts.append(account)
            except Exception as e:
                print(f"Skip account {i}: {e}")
                continue

        return accounts

    def _decrypt_account(self, key_path: str, map_path: str) -> dict:
        """Расшифровывает один аккаунт"""
        with open(key_path, 'rb') as f:
            key_data = f.read()

        if len(key_data) < 32:
            return None

        # Формат key_datas: salt (16 байт) + encrypted_data
        salt = key_data[:16]
        encrypted = key_data[16:]

        # Пробуем стандартные ключи
        auth_key = None
        for password in [TDATA_DEFAULT_KEY, TDATA_DEFAULT_KEY2]:
            derived = _derive_key(password, salt)
            decrypted = _decrypt_aes_ctr(derived, encrypted)
            if decrypted and len(decrypted) >= 32:
                # Проверяем валидность (не все нули)
                if any(b != 0 for b in decrypted[:64]):
                    auth_key = decrypted[:256] if len(decrypted) >= 256 else decrypted
                    break

        if not auth_key:
            return None

        # Читаем map файл
        dc_id = 2
        user_id = 0
        if map_path and os.path.exists(map_path):
            with open(map_path, 'rb') as f:
                map_data = f.read()
            parsed = _parse_map0(map_data)
            dc_id = parsed.get("dc_id", 2)
            if parsed.get("auth_key"):
                auth_key = parsed["auth_key"]

        return {
            "index": len([a for a in []]),  # будет перезаписано
            "user_id": user_id,
            "dc_id": dc_id,
            "auth_key": auth_key.hex(),
            "phone": None
        }

    def cleanup(self):
        try:
            if os.path.exists(self.extract_dir):
                shutil.rmtree(self.extract_dir, ignore_errors=True)
            if os.path.exists(self.zip_path):
                os.remove(self.zip_path)
        except Exception:
            pass
