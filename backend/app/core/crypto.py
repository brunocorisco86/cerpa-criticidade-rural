"""Lightweight authenticated encryption envelope for sensitive system_settings.

Uses only Python stdlib (HMAC-SHA256 + SHA-256 CTR keystream) so the 128MB PoC
container requires zero extra native crypto libraries.
"""

import base64
import hashlib
import hmac
import secrets


def _derive_keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    output = bytearray()
    counter = 0
    while len(output) < length:
        block = hashlib.sha256(key + nonce + counter.to_bytes(4, "big")).digest()
        output.extend(block)
        counter += 1
    return bytes(output[:length])


def encrypt_secret(plaintext: str, master_key: str) -> str:
    key = hashlib.sha256(master_key.encode("utf-8")).digest()
    nonce = secrets.token_bytes(16)
    data = plaintext.encode("utf-8")
    stream = _derive_keystream(key, nonce, len(data))
    ciphertext = bytes(a ^ b for a, b in zip(data, stream, strict=True))
    tag = hmac.new(key, nonce + ciphertext, hashlib.sha256).digest()
    payload = nonce + tag + ciphertext
    return "enc:v1:" + base64.urlsafe_b64encode(payload).decode("ascii")


def decrypt_secret(token: str, master_key: str) -> str:
    if not token.startswith("enc:v1:"):
        return token
    raw = base64.urlsafe_b64decode(token[7:].encode("ascii"))
    if len(raw) < 48:
        raise ValueError("Invalid encrypted secret payload")
    nonce, tag, ciphertext = raw[:16], raw[16:48], raw[48:]
    key = hashlib.sha256(master_key.encode("utf-8")).digest()
    expected_tag = hmac.new(key, nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        raise ValueError("Secret integrity verification failed")
    stream = _derive_keystream(key, nonce, len(ciphertext))
    return bytes(a ^ b for a, b in zip(ciphertext, stream, strict=True)).decode("utf-8")
