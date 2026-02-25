import json
import time
from pathlib import Path
from typing import Dict


class FileStateStore:
    def __init__(self, state_file: Path) -> None:
        self.state_file = state_file

    def load(self) -> Dict[str, float]:
        try:
            return json.loads(self.state_file.read_text())
        except Exception:
            return {}

    def save(self, state: Dict[str, float]) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(json.dumps(state, indent=2))

    def in_cooldown(self, state: Dict[str, float], key: str, cooldown: int) -> bool:
        return (time.time() - state.get(key, 0)) < cooldown

    def mark_updated(self, state: Dict[str, float], key: str) -> None:
        state[key] = time.time()
        self.save(state)


class SystemClock:
    def sleep(self, seconds: int) -> None:
        time.sleep(seconds)
