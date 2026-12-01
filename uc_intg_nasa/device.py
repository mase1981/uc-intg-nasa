"""
NASA Mission Control device: data feeds shown through a single media player.

:copyright: (c) 2025 by Meir Miyara.
:license: MPL-2.0, see LICENSE for more details.
"""

import asyncio
import logging
import time
from typing import Any, Dict, Optional

from ucapi_framework import PollingDevice

from uc_intg_nasa.client import NASAClient
from uc_intg_nasa.config import NasaConfig
from uc_intg_nasa.icon_manager import StaticIconManager

_LOG = logging.getLogger(__name__)

BUFFERING = "BUFFERING"
PLAYING = "PLAYING"
OFF = "OFF"


class NasaDevice(PollingDevice):
    """Holds the displayed NASA source and refreshes it periodically."""

    def __init__(self, device_config: NasaConfig, **kwargs: Any) -> None:
        interval_minutes = min(max(int(device_config.refresh_interval or 10), 1), 1440)
        super().__init__(device_config, poll_interval=interval_minutes * 60, **kwargs)
        self._device_config = device_config
        self._client = NASAClient(device_config)
        self._icons = StaticIconManager("")
        self._connect_lock = asyncio.Lock()
        self._fetch_tasks: Dict[str, asyncio.Task] = {}
        self._last_fetch = 0.0
        self._state = "ON"
        self._media_state = BUFFERING
        self._current_source = "apod"
        self._image_url = self._icons.get_icon_for_source(self._current_source)
        self._title = "NASA Mission Control"
        self._artist = "Initializing space data feeds..."

    @property
    def identifier(self) -> str:
        return self._device_config.identifier

    @property
    def name(self) -> str:
        return self._device_config.name

    @property
    def address(self) -> str:
        return "api.nasa.gov"

    @property
    def log_id(self) -> str:
        return self.name

    @property
    def state(self) -> str:
        return self._state

    @property
    def media_state(self) -> str:
        return self._media_state

    @property
    def current_source(self) -> str:
        return self._current_source

    @property
    def current_source_name(self) -> str:
        return self._device_config.sources[self._current_source]["name"]

    @property
    def source_list(self) -> list[str]:
        return self._device_config.get_source_list()

    @property
    def image_url(self) -> str:
        return "" if self._media_state == OFF else self._image_url

    @property
    def title(self) -> str:
        return self._title

    @property
    def artist(self) -> str:
        return self._artist

    async def connect(self) -> bool:
        async with self._connect_lock:
            return await super().connect()

    async def establish_connection(self) -> None:
        if self._media_state != OFF:
            self._start_fetch(self._current_source)

    async def poll_device(self) -> None:
        if self._media_state != PLAYING:
            return
        if time.monotonic() - self._last_fetch >= self._poll_interval * 0.9:
            self._start_fetch(self._current_source)

    async def disconnect(self) -> None:
        async with self._connect_lock:
            self._cancel_fetches()
            await super().disconnect()
            await self._client.close()

    async def power_on(self) -> None:
        self._media_state = PLAYING
        self.push_update()
        self._start_fetch(self._current_source)

    async def power_off(self) -> None:
        self._cancel_fetches()
        self._media_state = OFF
        self.push_update()

    async def select_source(self, source_id: str) -> None:
        self._current_source = source_id
        self._image_url = await asyncio.to_thread(self._icons.get_icon_for_source, source_id, True)
        self._media_state = BUFFERING
        name = self._device_config.sources[source_id]["name"]
        self._title = f"Loading {name}..."
        self._artist = "Fetching live NASA data..."
        self.push_update()
        self._start_fetch(source_id)

    async def next_source(self) -> None:
        await self.select_source(self._neighbour_source(1))

    async def previous_source(self) -> None:
        await self.select_source(self._neighbour_source(-1))

    def _neighbour_source(self, step: int) -> str:
        source_ids = list(self._device_config.sources.keys())
        index = source_ids.index(self._current_source)
        return source_ids[(index + step) % len(source_ids)]

    def _start_fetch(self, source_id: str) -> None:
        previous = self._fetch_tasks.get(source_id)
        if previous and not previous.done():
            previous.cancel()
        self._last_fetch = time.monotonic()
        task = asyncio.create_task(self._fetch_and_update(source_id))
        self._fetch_tasks[source_id] = task
        task.add_done_callback(lambda done, sid=source_id: self._fetch_done(sid, done))

    def _fetch_done(self, source_id: str, task: asyncio.Task) -> None:
        if self._fetch_tasks.get(source_id) is task:
            del self._fetch_tasks[source_id]

    def _cancel_fetches(self) -> None:
        for task in list(self._fetch_tasks.values()):
            if not task.done():
                task.cancel()
        self._fetch_tasks.clear()

    async def _fetch_and_update(self, source_id: str) -> None:
        try:
            api_image_url, title, description = await self._client.fetch_source_data(source_id)
            if self._current_source != source_id:
                return
            image = await self._determine_final_image(api_image_url, source_id)
            self._image_url = image
            self._title = title or "Unknown"
            self._artist = description or "No description available"
        except asyncio.CancelledError:
            raise
        except Exception as ex:
            _LOG.error("Error fetching %s: %s", source_id, ex)
            if self._current_source != source_id:
                return
            self._image_url = await asyncio.to_thread(self._icons.get_icon_for_source, source_id)
            self._title = f"{source_id.upper()} Monitor"
            self._artist = "Data temporarily unavailable"
        self._media_state = PLAYING
        self.push_update()

    async def _determine_final_image(self, api_image_url: Optional[str], source_id: str) -> str:
        if source_id == "apod" and api_image_url and api_image_url.startswith("http"):
            if not (api_image_url.endswith(".png") and "epic.gsfc.nasa.gov" in api_image_url):
                return api_image_url
        return await asyncio.to_thread(self._icons.get_icon_for_source, source_id)
