"""
Configuration for NASA Mission Control integration.

:copyright: (c) 2025 by Meir Miyara.
:license: MPL-2.0, see LICENSE for more details.
"""

import json
import logging
import os
import tempfile
from dataclasses import dataclass
from typing import Any, Dict, Optional

from ucapi_framework import BaseConfigManager

_LOG = logging.getLogger(__name__)

DEFAULT_DEVICE_ID = "nasa_mission_control"
DEFAULT_DEVICE_NAME = "NASA Mission Control"

NASA_SOURCES = {
    "apod": {
        "name": "Daily Universe",
        "description": "Astronomy Picture of the Day"
    },
    "epic": {
        "name": "Earth Live",
        "description": "Earth from Deep Space"
    },
    "iss": {
        "name": "ISS Tracker",
        "description": "International Space Station Location"
    },
    "neo": {
        "name": "NEO Watch",
        "description": "Near Earth Objects"
    },
    "insight": {
        "name": "Mars Archive",
        "description": "Mars Mission Data"
    },
    "donki": {
        "name": "Space Weather",
        "description": "Solar Events & Space Weather"
    }
}


@dataclass
class NasaConfig:
    """NASA Mission Control device configuration."""

    identifier: str = DEFAULT_DEVICE_ID
    name: str = DEFAULT_DEVICE_NAME
    api_key: str = ""
    refresh_interval: int = 10

    @property
    def sources(self) -> Dict[str, Dict[str, Any]]:
        return NASA_SOURCES

    def get_source_list(self) -> list[str]:
        return [source_data["name"] for source_data in NASA_SOURCES.values()]

    def get_source_by_name(self, name: str) -> Optional[str]:
        for source_id, source_data in NASA_SOURCES.items():
            if source_data["name"] == name:
                return source_id
        return None

    def get_source_data(self, source_id: str) -> Optional[Dict[str, Any]]:
        return NASA_SOURCES.get(source_id)


class NasaConfigManager(BaseConfigManager[NasaConfig]):
    """Configuration manager for the NASA device."""


def migrate_legacy_config(config_dir: str) -> bool:
    """Convert the pre-framework flat config.json into the framework device list."""
    config_file = os.path.join(config_dir, "config.json")
    if not os.path.exists(config_file):
        return False
    try:
        with open(config_file, "r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, ValueError) as err:
        _LOG.error("Cannot read %s for migration: %s", config_file, err)
        return False
    if not isinstance(data, dict):
        return False

    devices = []
    if data.get("api_key"):
        try:
            refresh_interval = int(data.get("refresh_interval", 10))
        except (TypeError, ValueError):
            refresh_interval = 10
        devices.append({
            "identifier": str(data.get("device_id") or DEFAULT_DEVICE_ID),
            "name": str(data.get("device_name") or DEFAULT_DEVICE_NAME),
            "api_key": str(data["api_key"]),
            "refresh_interval": refresh_interval,
        })

    backup_file = config_file + ".legacy"
    try:
        if not os.path.exists(backup_file):
            with open(backup_file, "w", encoding="utf-8") as file:
                json.dump(data, file, indent=2)
        fd, tmp_path = tempfile.mkstemp(dir=config_dir, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(devices, file, ensure_ascii=False)
            file.flush()
            os.fsync(file.fileno())
        os.replace(tmp_path, config_file)
    except OSError as err:
        _LOG.error("Cannot migrate %s: %s", config_file, err)
        return False
    _LOG.info("Migrated legacy configuration (%d device)", len(devices))
    return True
