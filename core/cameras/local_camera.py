import cv2
from core.exceptions import CameraConnectionError
from .base_camera import BaseCamera

class LocalCamera(BaseCamera):
    def __init__(self, camera_id: str, name: str, device_index: int = 0) -> None:
        super().__init__(camera_id, name)
        self.__device_index: int = device_index

    def get_source_url(self) -> str:
        return str(self.__device_index)

    def connect(self) -> bool:
        self.disconnect()
        cap = cv2.VideoCapture(self.__device_index)
        if not cap.isOpened():
            cap.release()
            self._is_active = False
            raise CameraConnectionError(
                self._camera_id,
                f"Gagal membuka kamera lokal pada device index {self.__device_index}.",
            )
        self._capture = cap
        self._is_active = True
        return True

    def to_dict(self) -> dict:
        return {
            "type": "local",
            "camera_id": self._camera_id,
            "name": self._name,
            "device_index": self.__device_index,
        }