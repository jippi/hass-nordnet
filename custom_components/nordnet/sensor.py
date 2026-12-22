"""Portfolio sensors, one per currency; no account numbers in state."""
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.helpers.update_coordinator import CoordinatorEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    added = set()

    def discover():
        if not coordinator.data:
            return
        currencies = set(coordinator.data["currencies"]) - added
        added.update(currencies)
        async_add_entities([PortfolioSensor(coordinator, entry, code) for code in sorted(currencies)])

    discover()
    entry.async_on_unload(coordinator.async_add_listener(discover))


class PortfolioSensor(CoordinatorEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:chart-line"
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, currency):
        super().__init__(coordinator)
        self.currency = currency
        self._attr_unique_id = f"{entry.entry_id}_portfolio_{currency.lower()}"
        self._attr_name = f"Nordnet portfolio {currency}"
        self._attr_native_unit_of_measurement = currency

    @property
    def available(self):
        return super().available and self.currency in self.coordinator.data["currencies"]

    @property
    def native_value(self):
        return self.coordinator.data["currencies"].get(self.currency, {}).get("value")

    @property
    def extra_state_attributes(self):
        value = self.coordinator.data["currencies"].get(self.currency, {})
        return {"nordnet_portfolio": True, "daily_change": value.get("change"),
                "daily_change_percent": value.get("change_percent"),
                "account_count": value.get("account_count"),
                "updated_at": self.coordinator.data["updated_at"],
                "daily_change_method": "own_capital - own_capital_morning - net_deposits"}
