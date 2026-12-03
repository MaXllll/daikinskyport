"""Telemetry read from DENEB heads: per-head sensors, the shared outdoor unit
read across every head's adapter, and the binary sensors (2026-12-03)."""
import json
from pathlib import Path

import pytest

from tests.conftest import make_fake_coordinator


@pytest.fixture
def payload():
    return json.loads(
        (Path(__file__).parent / "fixtures" / "deneb_device_data.json").read_text()
    )


def _head(payload, name, ident, **fields):
    head = dict(payload)
    head.update({"id": ident, "adptDeviceName": name, "oduHeatExchangerIntPipeTemp": 11.0})
    head.update(fields)
    return head


@pytest.fixture
def client(payload):
    from custom_components.daikinskyport.daikinskyport import DaikinSkyport

    c = DaikinSkyport.__new__(DaikinSkyport)
    c.thermostats = [
        _head(payload, "Heatpump_Master", "a", oduCompOnOff=False, oduCompCurrentFrequency=23,
              oduIntPowerConsumption=1987, iduThermoState=False),
        _head(payload, "HeatPump_LivingRoom", "b", oduCompOnOff=True, oduCompCurrentFrequency=41,
              oduIntPowerConsumption=1998.6, iduThermoState=True,
              iduFanMotorCurrentRotationSpeed=760, iduHeatExchangerIntermediateTemp=34),
    ]
    return c


def _by_key(sensors):
    return {(s["name"], s["type"]): s["value"] for s in sensors}


def test_outdoor_unit_is_any_head_running(client):
    odu = client.deneb_outdoor_unit_state()
    assert odu == {"compressor_on": True, "compressor_frequency": 41,
                   "defrost": False, "energy": 1998.6}


def test_outdoor_unit_stopped_reports_zero_frequency(client):
    client.thermostats[1]["oduCompOnOff"] = False
    odu = client.deneb_outdoor_unit_state()
    assert odu["compressor_on"] is False
    assert odu["compressor_frequency"] == 0


def test_defrost_seen_on_any_head(client):
    client.thermostats[1]["oduDefrost"] = True
    assert client.deneb_outdoor_unit_state()["defrost"] is True


def test_energy_missing_everywhere(client):
    for t in client.thermostats:
        t.pop("oduIntPowerConsumption")
    assert client.deneb_outdoor_unit_state()["energy"] is None
    names = [s["type"] for s in client.get_sensors(0)]
    assert "energy" not in names


def test_outdoor_sensors_only_on_first_head(client):
    first = _by_key(client.get_sensors(0))
    second = _by_key(client.get_sensors(1))
    assert first[("Heatpump_Master Outdoor compressor", "frequency")] == 41
    assert first[("Heatpump_Master Outdoor", "energy")] == 1998.6
    assert first[("Heatpump_Master Outdoor", "current")] == 0.7
    assert first[("Heatpump_Master Outdoor discharge", "temperature")] == 43
    assert first[("Heatpump_Master Outdoor coil", "temperature")] == 11.0
    assert first[("Heatpump_Master Outdoor fan", "rpm")] == 0
    assert not any(name.endswith(("compressor", "discharge", "coil")) and "Outdoor" in name
                   for name, _ in second)


def test_head_sensors(client):
    second = _by_key(client.get_sensors(1))
    assert second[("HeatPump_LivingRoom Indoor fan", "rpm")] == 760
    assert second[("HeatPump_LivingRoom Indoor coil", "temperature")] == 34
    assert second[("HeatPump_LivingRoom Indoor", "error_code")] == "00-00"


def test_non_numeric_values_are_not_emitted(client):
    client.thermostats[0]["oduHeatExchangerIntPipeTemp"] = "<redacted>"
    client.thermostats[0]["iduFanMotorCurrentRotationSpeed"] = None
    keys = _by_key(client.get_sensors(0))
    assert ("Heatpump_Master Outdoor coil", "temperature") not in keys
    assert ("Heatpump_Master Indoor fan", "rpm") not in keys


def test_binary_sensors(client):
    first = _by_key(client.get_binary_sensors(0))
    second = _by_key(client.get_binary_sensors(1))
    assert first == {
        ("Heatpump_Master Conditioning", "running"): False,
        ("Heatpump_Master Outdoor compressor", "running"): True,
        ("Heatpump_Master Outdoor defrost", "defrost"): False,
    }
    assert second == {("HeatPump_LivingRoom Conditioning", "running"): True}


def test_binary_sensors_empty_for_other_devices(client):
    client.thermostats.append({"id": "c", "name": "Main Floor", "model": "ONEPLUS"})
    assert client.get_binary_sensors(2) == []


async def test_binary_sensor_entity_updates(client):
    from custom_components.daikinskyport.binary_sensor import DaikinDenebBinarySensor

    async def _noop():
        return None

    coordinator = make_fake_coordinator(client)
    coordinator._async_update_data = _noop
    entity = DaikinDenebBinarySensor(coordinator, "Heatpump_Master Outdoor compressor", "running", 0)
    await entity.async_update()
    assert entity.is_on is True
    assert entity.unique_id == "a-Heatpump_Master Outdoor compressor-binary"
    assert entity.device_info["name"] == "Heatpump Master"


async def test_new_sensor_types_have_units(client):
    from custom_components.daikinskyport.sensor import SENSOR_TYPES, DaikinSkyportSensor

    for kind in ("rpm", "frequency", "energy", "current", "error_code"):
        assert kind in SENSOR_TYPES
    coordinator = make_fake_coordinator(client)
    entity = DaikinSkyportSensor(coordinator, "Heatpump_Master Outdoor", "energy", 0)
    assert entity.native_unit_of_measurement == "kWh"
    assert entity.state_class == "total_increasing"
