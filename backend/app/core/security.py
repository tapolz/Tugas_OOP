import hashlib
import hmac
import secrets

_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
  salt = secrets.token_bytes(16)
  digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
  return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
  try:
    scheme, salt_hex, hash_hex = stored.split("$")
    if scheme != "scrypt":
      return False
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=_N, r=_R, p=_P)
    return hmac.compare_digest(digest, bytes.fromhex(hash_hex))
  except (ValueError, TypeError):
    return False
