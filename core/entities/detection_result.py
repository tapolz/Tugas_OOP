from dataclasses import dataclass, field
from datetime import datetime

@dataclass
class DetectionResult:
    camera_id: str
    is_violence: bool
    confidence: float
    status: str
    timestamp: datetime = field(default_factory=datetime.now)

    def format_label(self) -> str:
        state = "VIOLENCE" if self.is_violence else "SAFE"
        time_str = self.timestamp.strftime("%H:%M:%S")
        return f"[{time_str}] {state} ({self.confidence * 100:.1f}%) - {self.status}"