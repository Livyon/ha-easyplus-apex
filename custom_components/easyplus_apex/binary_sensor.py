"""Platform for Easyplus Apex diagnostic binary sensors.""" 
from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import EasyplusCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up diagnostic binary sensor for Easyplus controller connectivity."""
    coordinator: EasyplusCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([EasyplusConnectivitySensor(coordinator, entry)])


class EasyplusConnectivitySensor(BinarySensorEntity):
    """Representation of Easyplus Apex controller connection status."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "connection"

    def __init__(self, coordinator: EasyplusCoordinator, config_entry: ConfigEntry) -> None:
        self.coordinator = coordinator
        self._attr_unique_id = f"{config_entry.entry_id}_connection"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, config_entry.entry_id)},
            name=config_entry.title,
            manufacturer="Apex Systems International",
        )

    @property
    def is_on(self) -> bool:
        return self.coordinator.is_connected

    @callback
    def _handle_coordinator_update(self) -> None:
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self.coordinator.add_listener("availability", self._handle_coordinator_update)
        )
