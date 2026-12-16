from datetime import datetime

from pydantic import BaseModel, Field as PydanticField, NaiveDatetime
from sqlmodel import Field, SQLModel

from app.auth.roles import Role


class User(SQLModel, table=True):
  id: int | None = Field(default=None, primary_key=True)
  name: str
  email: str = Field(unique=True, index=True)
  password_hash: str
  role: Role = Field(default=Role.USER)
  is_active: bool = Field(default=True)
  last_active: NaiveDatetime | None = None


class UserCamera(SQLModel, table=True):
  user_id: int = Field(foreign_key="user.id", primary_key=True)
  camera_id: str = Field(primary_key=True)


class AuthToken(SQLModel, table=True):
  token_hash: str = Field(primary_key=True)
  user_id: int = Field(foreign_key="user.id", index=True)
  created_at: NaiveDatetime
  expires_at: NaiveDatetime


class LoginRequest(BaseModel):
  email: str = PydanticField(min_length=1)
  password: str = PydanticField(min_length=1)


class UserPublic(BaseModel):
  id: int
  name: str
  email: str
  role: Role
  isActive: bool
  lastActive: datetime | None = None
  permissions: list[str]


class LoginResponse(BaseModel):
  token: str
  expiresAt: datetime
  user: UserPublic
