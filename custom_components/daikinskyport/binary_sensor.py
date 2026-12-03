"""Daikin Skyport binary sensors: on/off states of DENEB (ductless) heads.

Per head: "Conditioning" (iduThermoState, the head is actively heating or
cooling, not just powered). Once, on the first head's device: the shared
outdoor unit's compressor and defrost. Read-only.
"""
from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DaikinSkyportData
from .const import COORDINATOR, DOMAIN, MANUFACTURER

DEVICE_CLASSES = {
    "running": BinarySensorDeviceClass.RUNNING,
    "defrost": None,
}
ICONS = {
    "running": "mdi:heat-pump",
    "defrost": "mdi:snowflake-melt",
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the DENEB binary sensors from a config entry."""
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator: DaikinSkyportData = data[COORDINATOR]
    for index in range(len(coordinator.daikinskyport.thermostats)):
        for sensor in coordinator.daikinskyport.get_binary_sensors(index):
            async_add_entities(
                [DaikinDenebBinarySensor(coordinator, sensor["name"], sensor["type"], index)],
                True,
            )


class DaikinDenebBinarySensor(BinarySensorEntity):
    """An on/off state read from a DENEB head's payload."""

    def __init__(self, data, sensor_name, sensor_type, index):
        self.data = data
        self._sensor_name = sensor_name
        self._type = sensor_type
        self._index = index
        thermostat = data.daikinskyport.thermostats[index]
        self._attr_name = sensor_name
        self._attr_unique_id = f"{thermostat['id']}-{sensor_name}-binary"
        self._attr_device_class = DEVICE_CLASSES[sensor_type]
        self._attr_icon = ICONS[sensor_type]
        self._attr_is_on = None
        device_name = thermostat.get("adptDeviceName") or thermostat.get("name") or ""
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, thermostat["id"])},
            manufacturer=MANUFACTURER,
            model="Aurora ductless (DENEB)",
            name=" ".join(str(device_name).replace("_", " ").split()) or None,
        )

    async def async_update(self):
        """Refresh from the shared coordinator data."""
        await self.data._async_update_data()
        for sensor in self.data.daikinskyport.get_binary_sensors(self._index):
            if sensor["name"] == self._sensor_name and sensor["type"] == self._type:
                self._attr_is_on = sensor["value"]
