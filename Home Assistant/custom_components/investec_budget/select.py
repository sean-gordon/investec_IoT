"""Screen selector: which of your screens the display shows. The button can cycle it in cycle mode."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import InvestecBudgetCoordinator
from .entity import device_info


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([ScreenSelect(entry.runtime_data, entry)])


def _labels(names: list[str]) -> list[str]:
    """Option labels must be unique, so number them: '1. Daily budget'."""
    return [f"{i}. {n}" for i, n in enumerate(names, start=1)]


class ScreenSelect(CoordinatorEntity[InvestecBudgetCoordinator], SelectEntity, RestoreEntity):
    _attr_has_entity_name = True
    _attr_name = "Screen"
    _attr_icon = "mdi:monitor-shimmer"

    def __init__(self, coordinator: InvestecBudgetCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_screen"
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.state in self.options:
            self.coordinator.set_screen(self.options.index(last.state))

    @property
    def options(self) -> list[str]:
        return _labels([s["name"] for s in self.coordinator.screens])

    @property
    def current_option(self) -> str | None:
        opts = self.options
        return opts[self.coordinator.active_index] if opts else None

    async def async_select_option(self, option: str) -> None:
        self.coordinator.set_screen(self.options.index(option))
