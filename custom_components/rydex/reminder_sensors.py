"""Sensors for reminders and the due list."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import MAX_LENGTH_STATE_STATE
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import RydexReminder
from .const import DOMAIN
from .coordinator import RydexConfigEntry, RydexCoordinator
from .entity import RydexVehicleEntity


class RydexDueListSensor(CoordinatorEntity[RydexCoordinator], SensorEntity):
    """Number of items on the user's due list."""

    _attr_has_entity_name = True
    _attr_translation_key = "due_list"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: RydexCoordinator, entry: RydexConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_due_list"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Rydex",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.due_list_count


class RydexReminderCountSensor(RydexVehicleEntity, SensorEntity):
    """Number of a vehicle's reminders with one status."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        coordinator: RydexCoordinator,
        entry: RydexConfigEntry,
        vehicle_id: str,
        status: str,
    ) -> None:
        key = f"{status}_reminders"
        super().__init__(coordinator, entry, vehicle_id, key)
        self._attr_translation_key = key
        self._status = status

    @property
    def native_value(self) -> int | None:
        if self.vehicle is None:
            return None
        return sum(r.status == self._status for r in self.vehicle.reminders)


class RydexNextReminderSensor(RydexVehicleEntity, SensorEntity):
    """A vehicle's most urgent reminder."""

    _attr_translation_key = "next_reminder"

    def __init__(
        self, coordinator: RydexCoordinator, entry: RydexConfigEntry, vehicle_id: str
    ) -> None:
        super().__init__(coordinator, entry, vehicle_id, "next_reminder")

    @property
    def _reminder(self) -> RydexReminder | None:
        if self.vehicle is None or not self.vehicle.reminders:
            return None
        return self.vehicle.reminders[0]

    @property
    def native_value(self) -> str | None:
        reminder = self._reminder
        if reminder is None:
            return None
        return _reminder_state(reminder)[:MAX_LENGTH_STATE_STATE]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        reminder = self._reminder
        if reminder is None:
            return {}
        return {
            "key": reminder.key,
            "kind": reminder.kind.lower(),
            "status": reminder.status,
            "due_date": reminder.due_date and reminder.due_date.isoformat(),
            "due_odometer": reminder.due_odometer,
            "days_left": reminder.days_left,
            "km_left": reminder.km_left,
            "grace_until": reminder.grace_until and reminder.grace_until.isoformat(),
        }


def _reminder_state(reminder: RydexReminder) -> str:
    """A slug Home Assistant translates, or the user's own name."""
    name = None
    if reminder.kind == "SERVICE":
        if reminder.service_type:
            name = reminder.service_type.lower()
        else:
            name = reminder.custom_service_type
    elif reminder.kind == "CUSTOM_FIELD":
        name = reminder.custom_field_name
    return name or reminder.kind.lower()


def reminder_sensors(
    coordinator: RydexCoordinator, entry: RydexConfigEntry, vehicle_id: str
) -> list[SensorEntity]:
    """The reminder sensors of one vehicle."""
    return [
        RydexReminderCountSensor(coordinator, entry, vehicle_id, "overdue"),
        RydexReminderCountSensor(coordinator, entry, vehicle_id, "due_soon"),
        RydexNextReminderSensor(coordinator, entry, vehicle_id),
    ]
