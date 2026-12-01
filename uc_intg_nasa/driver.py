"""
NASA Mission Control integration driver.

:copyright: (c) 2025 by Meir Miyara.
:license: MPL-2.0, see LICENSE for more details.
"""

from ucapi_framework import BaseIntegrationDriver

from uc_intg_nasa.config import NasaConfig
from uc_intg_nasa.device import NasaDevice
from uc_intg_nasa.media_player import NASAMediaPlayer


class NasaDriver(BaseIntegrationDriver[NasaDevice, NasaConfig]):
    """NASA Mission Control driver."""

    def __init__(self) -> None:
        super().__init__(
            device_class=NasaDevice,
            entity_classes=[NASAMediaPlayer],
            driver_id="uc_intg_nasa",
        )

    def device_from_entity_id(self, entity_id: str) -> str | None:
        return entity_id

    def entity_type_from_entity_id(self, entity_id: str) -> str | None:
        return "media_player"
