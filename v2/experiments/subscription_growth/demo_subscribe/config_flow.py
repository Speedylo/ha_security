"""Nothing to configure."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult


class DemoSubscribeConfigFlow(ConfigFlow, domain="demo_subscribe"):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id("demo_subscribe")
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title="Demo Subscribe", data={})
