import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict

import yaml


@dataclass(frozen=True)
class Settings:
    token: str
    nodes: Dict[str, str]
    interval: int
    cooldown: int
    state_file: Path


def load_settings() -> Settings:
    token = os.environ["CF_TOKEN"]
    nodes = yaml.safe_load(os.environ["NODES"]) or {}
    interval = int(os.environ.get("INTERVAL", "30"))
    cooldown = int(os.environ.get("COOLDOWN", "60"))
    return Settings(
        token=token,
        nodes=nodes,
        interval=interval,
        cooldown=cooldown,
        state_file=Path("/state/cooldown.json"),
    )
