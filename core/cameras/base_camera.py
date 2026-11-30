from abc import ABC, abstractmethod
from typing import Optional
import cv2
import numpy as np

class BaseCamera(ABC):
    def __init__(self, camera_id: str, name: str) -> None:
        self._camera_id: str = camera_id
        self._name: str = name
        self._is_active: bool = False
        self._capture: Optional[cv2.VideoCapture] = None

    @property
    def camera_id(self) -> str:
        return self._camera_id

    @property
    def name(self) -> str:
        return self._name

    @property
    def is_active(self) -> bool:
        return self._is_active

    @abstractmethod
    def connect(self) -> bool:
        pass

    @abstractmethod
    def get_source_url(self) -> str:
        pass

    def read_frame(self) -> np.ndarray | None:
        if not self._is_active or self._capture is None:
            return None
        ret, frame = self._capture.read()
        if not ret:
            return None
        return frame

    def disconnect(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None
        self._is_active = False

    def get_status(self) -> str:
        return "Online" if self._is_active else "Offline"

    @abstractmethod
    def to_dict(self) -> dict:
        pass