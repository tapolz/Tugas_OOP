from dataclasses import dataclass
import hashlib

@dataclass
class User:
    user_id: str
    username: str
    password_hash: str
    role: str = "operator"

    @staticmethod
    def hash_password(plain_pw: str) -> str:
        return hashlib.sha256(plain_pw.encode("utf-8")).hexdigest()

    def verify_password(self, plain_pw: str) -> bool:
        return self.password_hash == self.hash_password(plain_pw)

    def to_dict(self) -> dict:
        return {
            "user_id": self.user_id,
            "username": self.username,
            "password_hash": self.password_hash,
            "role": self.role,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "User":
        return cls(
            user_id=data["user_id"],
            username=data["username"],
            password_hash=data["password_hash"],
            role=data.get("role", "operator"),
        )