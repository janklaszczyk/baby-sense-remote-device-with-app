"""Local audible alarm handling."""

from machine import Pin

from app import config


class Alarm:
    def __init__(self):
        self.pin = Pin(Pin.board.D1_A1, Pin.OUT)
        self.pin.value(1)
        self.active = False

    def update(self, spo2, activity_is_quiet):
        active = (
            spo2 is not None
            and spo2 < config.LOW_SPO2_LIMIT
            and activity_is_quiet is True
        )
        if active != self.active:
            self.pin.value(0 if active else 1)
            self.active = active
        return self.active
