"""
NASA Mission Control media player entity.

:copyright: (c) 2025 by Meir Miyara.
:license: MPL-2.0, see LICENSE for more details.
"""

import logging
from typing import Any

from ucapi import StatusCodes, media_player
from ucapi_framework import MediaPlayerEntity

from uc_intg_nasa.config import NasaConfig
from uc_intg_nasa.device import BUFFERING, OFF, PLAYING, NasaDevice

_LOG = logging.getLogger(__name__)

FEATURES = [
    media_player.Features.SELECT_SOURCE,
    media_player.Features.MEDIA_IMAGE_URL,
    media_player.Features.MEDIA_TITLE,
    media_player.Features.MEDIA_ARTIST,
    media_player.Features.ON_OFF,
    media_player.Features.NEXT,
    media_player.Features.PREVIOUS,
]

SUPPRESS_MEDIA_COMMANDS = [
    media_player.Commands.PLAY_PAUSE,
    media_player.Commands.SHUFFLE,
    media_player.Commands.REPEAT,
    media_player.Commands.STOP,
    media_player.Commands.FAST_FORWARD,
    media_player.Commands.REWIND,
    media_player.Commands.SEEK,
    media_player.Commands.RECORD,
    media_player.Commands.MY_RECORDINGS,
    media_player.Commands.MUTE_TOGGLE,
    media_player.Commands.MUTE,
    media_player.Commands.UNMUTE,
    media_player.Commands.VOLUME,
    media_player.Commands.VOLUME_UP,
    media_player.Commands.VOLUME_DOWN,
]

STATE_MAP = {
    BUFFERING: media_player.States.BUFFERING,
    PLAYING: media_player.States.PLAYING,
    OFF: media_player.States.OFF,
}


class NASAMediaPlayer(MediaPlayerEntity):
    """NASA Mission Control media player."""

    def __init__(self, device_config: NasaConfig, device: NasaDevice) -> None:
        self._device = device
        super().__init__(
            device_config.identifier,
            device_config.name,
            FEATURES,
            {
                media_player.Attributes.STATE: media_player.States.UNKNOWN,
                media_player.Attributes.SOURCE_LIST: [],
                media_player.Attributes.SOURCE: "",
                media_player.Attributes.MEDIA_IMAGE_URL: "",
                media_player.Attributes.MEDIA_TITLE: "",
                media_player.Attributes.MEDIA_ARTIST: "",
            },
            device_class=media_player.DeviceClasses.STREAMING_BOX,
            cmd_handler=self._handle_command,
        )
        self.subscribe_to_device(device)

    async def sync_state(self) -> None:
        if self._device.state == "UNAVAILABLE":
            self.update({media_player.Attributes.STATE: media_player.States.UNAVAILABLE})
            return
        self.update({
            media_player.Attributes.STATE: STATE_MAP.get(
                self._device.media_state, media_player.States.UNKNOWN
            ),
            media_player.Attributes.SOURCE_LIST: self._device.source_list,
            media_player.Attributes.SOURCE: self._device.current_source_name,
            media_player.Attributes.MEDIA_IMAGE_URL: self._device.image_url,
            media_player.Attributes.MEDIA_TITLE: self._device.title,
            media_player.Attributes.MEDIA_ARTIST: self._device.artist,
        })

    async def _handle_command(
        self, entity: Any, cmd_id: str, params: dict[str, Any] | None = None
    ) -> StatusCodes:
        try:
            if cmd_id == media_player.Commands.ON:
                await self._device.power_on()
            elif cmd_id == media_player.Commands.OFF:
                await self._device.power_off()
            elif cmd_id == media_player.Commands.SELECT_SOURCE:
                if not params or "source" not in params:
                    return StatusCodes.BAD_REQUEST
                source_id = self._device.device_config.get_source_by_name(params["source"])
                if not source_id:
                    return StatusCodes.NOT_FOUND
                await self._device.select_source(source_id)
            elif cmd_id == media_player.Commands.NEXT:
                await self._device.next_source()
            elif cmd_id == media_player.Commands.PREVIOUS:
                await self._device.previous_source()
            elif cmd_id in SUPPRESS_MEDIA_COMMANDS:
                return StatusCodes.OK
            else:
                _LOG.warning("Unexpected command: %s", cmd_id)
                return StatusCodes.NOT_IMPLEMENTED
            return StatusCodes.OK
        except Exception as ex:
            _LOG.error("Error handling command %s: %s", cmd_id, ex)
            return StatusCodes.SERVER_ERROR
