from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field as PydanticField
from sqlmodel import Field, SQLModel


class Camera(SQLModel, table=True):
  id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
  name: str
  path_name: str = Field(unique=True, index=True)
  host: str
  port: int
  stream: str
  username: str | None = None
  password: str | None = None
  connect_mode: str = Field(default="while_watched")
  has_signal: bool = Field(default=False)
  thumbnail: str | None = None


class CameraCreate(BaseModel):
  name: str = PydanticField(min_length=1)
  pathName: str = PydanticField(min_length=1, pattern=r"^[a-zA-Z0-9_-]+$")
  host: str = PydanticField(min_length=1)
  port: int = PydanticField(ge=1, le=65535)
  stream: str = PydanticField(min_length=1)
  username: str | None = None
  password: str | None = None
  connectMode: Literal["while_watched", "always"] = "while_watched"


class CameraPublic(BaseModel):
  id: str
  name: str
  url: str
  isLocal: bool
  hasSignal: bool
  thumbnail: str | None = None
  statusText: str
  statusType: Literal["normal", "standby"]
  connectMode: str
