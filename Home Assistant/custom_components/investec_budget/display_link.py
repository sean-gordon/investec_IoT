"""Finds the ESPHome display's entities (button, Screen switch, Button controls screen switch) and
reacts to button presses. Entities are found by their ESPHome unique IDs, which stay the same when
the device or its entities are renamed in Home Assistant."""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event

from .const import (BUTTON_MODE_CYCLE, BUTTON_MODE_OFF, CONF_BUTTON_CONTROL_SWITCH, CONF_BUTTON_ENTITY,
                    CONF_BUTTON_MODE, CONF_SCREEN_SWITCH)

_LOGGER = logging.getLogger(__name__)

# ESPHome unique IDs end in "/<platform>/<entity name>" (e.g. "8C:94:DF:6D:77:EC/0/switch/Screen").
_SUFFIX = {
    "button": ("binary_sensor", "/binary_sensor/Button"),
    "screen": ("switch", "/switch/Screen"),
    "control": ("switch", "/switch/Button controls screen"),
    "display": ("text", "/text_info/Display"),
}
_OPTION = {"button": CONF_BUTTON_ENTITY, "screen": CONF_SCREEN_SWITCH, "control": CONF_BUTTON_CONTROL_SWITCH}


def find_display_entities(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, str | None]:
    """Entity IDs of the display's button, Screen switch and Button controls screen switch."""
    reg = er.async_get(hass)
    by_device: dict[str, dict[str, str]] = {}
    for ent in reg.entities.values():
        if ent.platform != "esphome" or not ent.device_id or not ent.unique_id:
            continue
        for key, (domain, suffix) in _SUFFIX.items():
            if ent.domain == domain and str(ent.unique_id).endswith(suffix):
                by_device.setdefault(ent.device_id, {})[key] = ent.entity_id
    # A display device has a Display text entity and a Button; prefer one that is online.
    candidates = [d for d in by_device.values() if "display" in d and "button" in d]

    def online(d: dict[str, str]) -> bool:
        state = hass.states.get(d["display"])
        return state is not None and state.state != "unavailable"

    candidates.sort(key=online, reverse=True)
    found = candidates[0] if candidates else {}
    result: dict[str, str | None] = {}
    for key in ("button", "screen", "control"):
        result[key] = entry.options.get(_OPTION[key]) or found.get(key)  # An option set by hand wins.
    return result


class DisplayLink:
    """Listens to the display's button and keeps its Button controls screen switch in step."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, on_cycle: Callable[[], None]) -> None:
        self.hass = hass
        self.entry = entry
        self._on_cycle = on_cycle
        self._unsubs: list[Callable[[], None]] = []
        self.entities: dict[str, str | None] = {}

    @property
    def cycle(self) -> bool:
        return self.entry.options.get(CONF_BUTTON_MODE, BUTTON_MODE_OFF) == BUTTON_MODE_CYCLE

    @callback
    def start(self) -> None:
        self.stop_listeners()
        self.entities = find_display_entities(self.hass, self.entry)
        watch = [e for e in (self.entities["button"], self.entities["control"]) if e]
        if watch:
            self._unsubs.append(async_track_state_change_event(self.hass, watch, self._state_changed))

    @callback
    def stop_listeners(self) -> None:
        while self._unsubs:
            self._unsubs.pop()()

    @callback
    def _state_changed(self, event: Event[EventStateChangedData]) -> None:
        entity_id = event.data["entity_id"]
        old, new = event.data["old_state"], event.data["new_state"]
        if entity_id == self.entities["button"]:
            if old and new and old.state == "off" and new.state == "on" and self.cycle:
                self._on_cycle()
                screen = self.entities["screen"]
                if screen and self.hass.states.is_state(screen, "off"):  # A press brings the screen back.
                    self.hass.async_create_task(
                        self.hass.services.async_call("switch", "turn_on", {"entity_id": screen}))
        elif entity_id == self.entities["control"] and new and new.state in ("on", "off"):
            if new.state != ("off" if self.cycle else "on"):  # Display reconnected with the wrong setting.
                self.hass.async_create_task(self.apply_mode())

    async def apply_mode(self) -> None:
        """Off mode: the display's own button turns the screen off. Cycle mode: it does not."""
        control = self.entities.get("control")
        if not control or self.hass.states.get(control) is None:
            return  # Firmware without the switch yet; the page says how to update it.
        await self.hass.services.async_call("switch", "turn_off" if self.cycle else "turn_on",
                                            {"entity_id": control})

    def status(self) -> dict[str, Any]:
        e = self.entities
        return {"entity": e.get("button"), "found": bool(e.get("button")) and self.hass.states.get(e["button"]) is not None,
                "control_entity": e.get("control"),
                "control_found": bool(e.get("control")) and self.hass.states.get(e["control"]) is not None}
