import base64
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.backends import default_backend

DEFAULT_KEY = "chain@2025aeskey"


def _pkcs7_pad(data: bytes) -> bytes:
    pad_len = 16 - (len(data) % 16)
    return data + bytes([pad_len] * pad_len)


def _pkcs7_unpad(data: bytes) -> bytes:
    pad_len = data[-1]
    if pad_len < 1 or pad_len > 16:
        raise ValueError("Invalid padding")
    return data[:-pad_len]


def encrypt(data, key: str = DEFAULT_KEY) -> str:
    if isinstance(data, bytes):
        data_bytes = data
    else:
        data_bytes = str(data).encode("utf-8")
    key_bytes = key.encode("utf-8") if isinstance(key, str) else key
    if len(key_bytes) != 16:
        raise ValueError("Key must be 16 bytes")
    cipher = Cipher(algorithms.AES(key_bytes), modes.ECB(), backend=default_backend())
    encryptor = cipher.encryptor()
    padded = _pkcs7_pad(data_bytes)
    ct = encryptor.update(padded) + encryptor.finalize()
    return base64.b64encode(ct).decode("utf-8")


def decrypt(encrypted_data, key: str = DEFAULT_KEY) -> str:
    key_bytes = key.encode("utf-8") if isinstance(key, str) else key
    if len(key_bytes) != 16:
        raise ValueError("Key must be 16 bytes")
    cipher = Cipher(algorithms.AES(key_bytes), modes.ECB(), backend=default_backend())
    decryptor = cipher.decryptor()
    ct = base64.b64decode(encrypted_data if isinstance(encrypted_data, (str, bytes)) else str(encrypted_data))
    pt_padded = decryptor.update(ct) + decryptor.finalize()
    pt = _pkcs7_unpad(pt_padded)
    return pt.decode("utf-8")
