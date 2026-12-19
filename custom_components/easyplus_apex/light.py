"""Platform for Easyplus Apex light integration (Smart XML Support).""" 
import logging
from typing import Any

from homeassistant.components.light import ATTR_BRIGHTNESS, ATTR_TRANSITION, ColorMode, LightEntity, LightEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DOMAIN, 
    CONF_NAMING_MAP,
    CONF_STRICT_MODE,
    CONF_XML_DIMMERS # Nieuw
)
from .coordinator import EasyplusCoordinator

_LOGGER = logging.getLogger(__name__)

# Constants
DEFAULT_SLOPE = 10
EPC_MIN = 60
EPC_MAX = 255
HA_MIN = 1
HA_MAX = 255

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up dimmers using the filtered XML list."""
    coordinator: EasyplusCoordinator = hass.data[DOMAIN][entry.entry_id]

    naming_map = entry.options.get(CONF_NAMING_MAP, {})
    strict_mode = entry.options.get(CONF_STRICT_MODE, False)
    xml_dimmers = entry.options.get(CONF_XML_DIMMERS, [])

    entities_to_add: list[EasyplusLight] = []
    
    @callback
    def async_add_dimmer(address: int, batch: bool = False):
        # STRICT MODE LOGICA
        if strict_mode:
            # Alleen aanmaken als het in de goedgekeurde dimmer-lijst staat
            if address not in xml_dimmers:
                return

        xml_name = naming_map.get(str(address))
        if xml_name:
            name = xml_name
        else:
            name = f"Apex Dimmer {address}"

        entity = EasyplusLight(coordinator, entry, address, name)
        if batch:
            entities_to_add.append(entity)
        else:
            async_add_entities([entity])

    # Als we XML gebruiken, itereren we over de dimmer lijst
    if strict_mode:
        for address in xml_dimmers:
            async_add_dimmer(address, batch=True)
        if entities_to_add:
            async_add_entities(entities_to_add)
    else:
        # Fallback Auto-Discovery
        coordinator.listen_for_new_dimmers(async_add_dimmer)
        for address in coordinator.known_dimmers:
            async_add_dimmer(address, batch=True)
        if entities_to_add:
            async_add_entities(entities_to_add)


class EasyplusLight(LightEntity):
    """Representation of an Easyplus Apex Dimmer."""
    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}
    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_features = LightEntityFeature.TRANSITION

    def __init__(self, coordinator, config_entry, address, name):
        self.coordinator = coordinator
        self._address = address
        self._attr_name = name
        self._attr_unique_id = f"{config_entry.entry_id}_dimmer_{address}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, config_entry.entry_id)},
            name=config_entry.title,
            manufacturer="Apex Systems International",
        )

    @property
    def available(self) -> bool:
        return self.coordinator.is_connected
    
    @property
    def brightness(self) -> int | None:
        val = self.coordinator.get_dimmer_state(self._address)
        if val is None or val < EPC_MIN:
            return None
        return int(HA_MIN + (val - EPC_MIN) * ((HA_MAX - HA_MIN) / (EPC_MAX - EPC_MIN)))

    @property
    def is_on(self) -> bool | None:
        val = self.coordinator.get_dimmer_state(self._address)
        return val is not None and val >= EPC_MIN

    @staticmethod
    def _transition_to_slope(kwargs: dict[str, Any]) -> int:
        if ATTR_TRANSITION not in kwargs:
            return DEFAULT_SLOPE
        transition = max(0.0, float(kwargs[ATTR_TRANSITION]))
        return max(0, min(255, int(round(transition * 10))))
    
    async def async_turn_on(self, **kwargs: Any) -> None:
        ha_bri = kwargs.get(ATTR_BRIGHTNESS, 255)
        epc_bri = int(EPC_MIN + (ha_bri - HA_MIN) * ((EPC_MAX - EPC_MIN) / (HA_MAX - HA_MIN)))
        slope = self._transition_to_slope(kwargs)
        await self.coordinator.async_send_command(f"SetDimmer {self._address},{epc_bri},{slope}")

    async def async_turn_off(self, **kwargs: Any) -> None:
        slope = self._transition_to_slope(kwargs)
        await self.coordinator.async_send_command(f"SetDimmer {self._address},0,{slope}")

    @callback
    def _handle_coordinator_update(self) -> None:
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self.coordinator.add_listener(f"dimmer_{self._address}", self._handle_coordinator_update)
        )
        self.async_on_remove(
            self.coordinator.add_listener("availability", self._handle_coordinator_update)
        )
