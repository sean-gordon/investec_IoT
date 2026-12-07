"""Investec Display: Investec data in, your Jinja template decides what the 4-digit screen shows."""
from __future__ import annotations

import json
from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.typing import ConfigType

from . import websocket
from .api import InvestecClient
from .const import (BUTTON_MODE_CYCLE, BUTTON_MODE_OFF, CONF_API_KEY, CONF_BUTTON_CONTROL_SWITCH,
                    CONF_BUTTON_ENTITY, CONF_BUTTON_MODE, CONF_CLIENT_ID, CONF_CLIENT_SECRET,
                    CONF_CUSTOM_VARIABLES, CONF_SANDBOX, CONF_SCREEN_SWITCH, CONF_SCREENS, CONF_TEMPLATE,
                    DEFAULT_BUTTON_CONTROL_SWITCH, DEFAULT_BUTTON_ENTITY, DEFAULT_SCREEN_SWITCH, DOMAIN)
from .coordinator import InvestecBudgetCoordinator

PLATFORMS = [Platform.SENSOR, Platform.NUMBER, Platform.SWITCH, Platform.SELECT]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PANEL_URL = "investec-display"
STATIC_URL = "/investec_budget_static"
_VERSION = json.loads((Path(__file__).parent / "manifest.json").read_text())["version"]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the sidebar page's websocket commands and static files once."""
    websocket.async_register(hass)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "www"), False)])
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    client = InvestecClient(async_get_clientsession(hass), entry.data[CONF_CLIENT_ID],
                            entry.data[CONF_CLIENT_SECRET], entry.data[CONF_API_KEY],
                            entry.data.get(CONF_SANDBOX, False))
    coordinator = InvestecBudgetCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    coordinator.last_options = dict(entry.options)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_options_updated))
    _watch_button(hass, entry)
    await _apply_button_mode(hass, entry)

    if PANEL_URL not in hass.data.get("frontend_panels", {}):
        try:
            await panel_custom.async_register_panel(
                hass,
                frontend_url_path=PANEL_URL,
                webcomponent_name="investec-display-panel",
                module_url=f"{STATIC_URL}/panel.js?v={_VERSION}",
                sidebar_title="Investec Display",
                sidebar_icon="mdi:cash-multiple",
                require_admin=True,
                config={"entry_id": entry.entry_id},
            )
        except ValueError:
            pass  # Already registered (e.g. after a reload).
    return True


def _opt(entry: ConfigEntry, key: str, default: str) -> str:
    return entry.options.get(key) or default


def _watch_button(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """React to presses of the display's button. Turning the screen off is done by the display itself
    (see the Button controls screen switch); in cycle mode Home Assistant shows the next screen."""
    button = _opt(entry, CONF_BUTTON_ENTITY, DEFAULT_BUTTON_ENTITY)

    @callback
    def _pressed(event: Event[EventStateChangedData]) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        if not (old and new and old.state == "off" and new.state == "on"):
            return
        if entry.options.get(CONF_BUTTON_MODE, BUTTON_MODE_OFF) != BUTTON_MODE_CYCLE:
            return
        coordinator: InvestecBudgetCoordinator = entry.runtime_data
        coordinator.next_screen()
        screen = _opt(entry, CONF_SCREEN_SWITCH, DEFAULT_SCREEN_SWITCH)
        if hass.states.is_state(screen, "off"):  # A press always brings the screen back.
            hass.async_create_task(hass.services.async_call("switch", "turn_on", {"entity_id": screen}))

    entry.async_on_unload(async_track_state_change_event(hass, [button], _pressed))

    control = _opt(entry, CONF_BUTTON_CONTROL_SWITCH, DEFAULT_BUTTON_CONTROL_SWITCH)

    @callback
    def _control_changed(event: Event[EventStateChangedData]) -> None:
        new = event.data["new_state"]
        if new is None or new.state not in ("on", "off"):
            return
        want = "off" if entry.options.get(CONF_BUTTON_MODE, BUTTON_MODE_OFF) == BUTTON_MODE_CYCLE else "on"
        if new.state != want:
            hass.async_create_task(_apply_button_mode(hass, entry))

    entry.async_on_unload(async_track_state_change_event(hass, [control], _control_changed))


async def _apply_button_mode(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Tell the display firmware whether its button should turn the screen off (off mode) or not (cycle)."""
    control = _opt(entry, CONF_BUTTON_CONTROL_SWITCH, DEFAULT_BUTTON_CONTROL_SWITCH)
    if hass.states.get(control) is None:
        return  # Older firmware without the switch; the page explains how to update it.
    cycle = entry.options.get(CONF_BUTTON_MODE, BUTTON_MODE_OFF) == BUTTON_MODE_CYCLE
    await hass.services.async_call("switch", "turn_off" if cycle else "turn_on", {"entity_id": control})


async def _options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Screens, variables and the button mode only need a re-render; other settings need fresh data."""
    coordinator: InvestecBudgetCoordinator = entry.runtime_data
    if entry.options.get(CONF_BUTTON_MODE) != coordinator.last_options.get(CONF_BUTTON_MODE):
        await _apply_button_mode(hass, entry)
    render_only = (CONF_TEMPLATE, CONF_CUSTOM_VARIABLES, CONF_SCREENS, CONF_BUTTON_MODE)
    old = {k: v for k, v in coordinator.last_options.items() if k not in render_only}
    new = {k: v for k, v in entry.options.items() if k not in render_only}
    coordinator.last_options = dict(entry.options)
    if old == new:
        coordinator.recalculate()
    else:
        await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    others = [e for e in hass.config_entries.async_entries(DOMAIN)
              if e.entry_id != entry.entry_id and e.state is ConfigEntryState.LOADED]
    if unloaded and not others:
        frontend.async_remove_panel(hass, PANEL_URL)
    return unloaded
