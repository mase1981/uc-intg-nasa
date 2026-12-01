"""
Setup flow for NASA Mission Control integration.

:copyright: (c) 2025 by Meir Miyara.
:license: MPL-2.0, see LICENSE for more details.
"""

import asyncio
import logging
from typing import Any, Dict

from ucapi import RequestUserInput
from ucapi_framework import BaseSetupFlow

from uc_intg_nasa.client import NASAClient
from uc_intg_nasa.config import DEFAULT_DEVICE_ID, DEFAULT_DEVICE_NAME, NasaConfig

_LOG = logging.getLogger(__name__)

MIN_REFRESH = 5
MAX_REFRESH = 60


class NasaSetupFlow(BaseSetupFlow[NasaConfig]):
    """NASA integration setup with API validation and a force option."""

    def get_manual_entry_form(self) -> RequestUserInput:
        existing = self.selected_config_entry
        api_key = existing.api_key if existing and existing.api_key != "DEMO_KEY" else ""
        interval = existing.refresh_interval if existing else 10
        return self._form(api_key, interval)

    def _form(self, api_key: str, interval: int, error: str = "", offer_force: bool = False) -> RequestUserInput:
        if error:
            key_label = f"⚠️ {error}\n\nTry different API key or force setup:"
            title = "NASA API Connection Issue"
        else:
            key_label = "NASA API Key (leave empty to use DEMO_KEY with 30 req/hour limit)"
            title = "NASA Mission Control Configuration"
        settings = [
            {
                "id": "api_key",
                "label": {"en": key_label},
                "field": {"text": {"value": api_key}},
            },
            {
                "id": "refresh_interval",
                "label": {"en": "Data refresh interval (minutes)"},
                "field": {"number": {"value": interval, "min": MIN_REFRESH, "max": MAX_REFRESH, "steps": 5}},
            },
        ]
        if offer_force:
            settings.append({
                "id": "force_setup",
                "label": {"en": "Force setup completion (integration will work with cached/fallback data)"},
                "field": {"checkbox": {"value": False}},
            })
        return RequestUserInput({"en": title}, settings)

    async def query_device(self, input_values: dict[str, Any]) -> NasaConfig | RequestUserInput:
        api_key = str(input_values.get("api_key", "") or "").strip()
        try:
            refresh_interval = int(float(input_values.get("refresh_interval", 10)))
        except (TypeError, ValueError):
            return self._form(api_key, 10, "Refresh interval must be a number.")
        if refresh_interval < MIN_REFRESH or refresh_interval > MAX_REFRESH:
            return self._form(api_key, 10, f"Refresh interval must be {MIN_REFRESH}-{MAX_REFRESH} minutes.")

        force_setup = str(input_values.get("force_setup", "false")).lower() == "true"
        existing = self.selected_config_entry
        config = NasaConfig(
            identifier=existing.identifier if existing else DEFAULT_DEVICE_ID,
            name=existing.name if existing else DEFAULT_DEVICE_NAME,
            api_key=api_key or "DEMO_KEY",
            refresh_interval=refresh_interval,
        )
        if force_setup:
            return config

        result = await self._test_nasa_api_connection(config)
        if result["success"]:
            return config
        return self._form(api_key, refresh_interval, result["error"], True)

    async def _test_nasa_api_connection(self, config: NasaConfig) -> Dict[str, Any]:
        """Succeed if at least one NASA API answers with valid data."""
        client = NASAClient(config)
        tested_apis = []
        errors = []
        apis_to_test = [
            ("APOD", client.fetch_apod_data, lambda r: r[1] and len(r[1]) > 5 and r[1] != "APOD service unavailable"),
            ("ISS", client.fetch_iss_data, lambda r: "ISS" in r[1] and ("°" in r[1] or "over" in r[1])),
            ("NEO", client.fetch_neo_data, lambda r: "asteroid" in r[1].lower() or "today" in r[1].lower()),
        ]
        try:
            for api_name, api_method, validation_func in apis_to_test:
                for attempt in range(2):
                    try:
                        result = await asyncio.wait_for(api_method(), timeout=3)
                        if validation_func(result):
                            tested_apis.append(api_name)
                            break
                        if attempt == 1:
                            errors.append(f"{api_name}: Invalid data format")
                    except asyncio.TimeoutError:
                        if attempt == 1:
                            errors.append(f"{api_name}: Timeout")
                    except Exception as ex:
                        if attempt == 1:
                            errors.append(f"{api_name}: {str(ex)[:50]}")
                    if attempt == 0:
                        await asyncio.sleep(0.5)
        finally:
            await client.close()

        if tested_apis:
            _LOG.info("API validation successful: %s", ", ".join(tested_apis))
            return {"success": True, "error": None}

        _LOG.warning("All APIs failed: %s", "; ".join(errors))
        if all("timeout" in error.lower() or "connection" in error.lower() for error in errors):
            error_msg = "Network connectivity issue - check internet connection"
        elif any("APOD" in error for error in errors):
            error_msg = "NASA API key may be invalid or rate limited"
        else:
            error_msg = "Multiple API failures detected"
        return {"success": False, "error": error_msg}
