import cv2
from core.exceptions import CameraConnectionError
from .base_camera import BaseCamera

class IPCamera(BaseCamera):
    def __init__(
        self,
        camera_id: str,
        name: str,
        host: str,
        port: int = 554,
        path_name: str = "",
        stream: str = "",
        username: str = "",
        password: str = "",
        connect_mode: str = "Always",
    ) -> None:
        super().__init__(camera_id, name)
        self.__path_name: str = path_name.strip("/")
        self.__host: str = host
        self.__port: int = port
        self.__stream: str = stream.strip("/")
        self.__username: str = username
        self.__password: str = password
        self.connect_mode: str = connect_mode  # "Always" atau "While watched"

    def get_source_url(self) -> str:
        auth = ""
        if self.__username:
            auth = (
                f"{self.__username}:{self.__password}@"
                if self.__password
                else f"{self.__username}@"
            )
        segments = [seg for seg in (self.__path_name, self.__stream) if seg]
        route = "/" + "/".join(segments) if segments else ""
        return f"rtsp://{auth}{self.__host}:{self.__port}{route}"

    def connect(self) -> bool:
        self.disconnect()
        url = self.get_source_url()
        cap = cv2.VideoCapture(url)
        if not cap.isOpened():
            cap.release()
            self._is_active = False
            raise CameraConnectionError(
                self._camera_id,
                f"Gagal terhubung ke IP Camera '{self._name}' ({self.__host}:{self.__port}).",
            )
        self._capture = cap
        self._is_active = True
        return True

    def to_dict(self) -> dict:
        return {
            "type": "ip",
            "camera_id": self._camera_id,
            "name": self._name,
            "host": self.__host,
            "port": self.__port,
            "path_name": self.__path_name,
            "stream": self.__stream,
            "username": self.__username,
            "password": self.__password,
            "connect_mode": self.connect_mode,
        }