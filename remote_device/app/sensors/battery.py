"""Battery voltage and percentage measurement."""

from machine import ADC, Pin
import time

from app import config


class Battery:
    def __init__(self):
        self.enable = Pin(config.BATTERY_ENABLE_PIN, Pin.OUT)
        self.enable.value(0)
        self.adc = ADC(Pin(config.BATTERY_ADC_PIN))

    def read_voltage(self):
        total = 0
        for unused_index in range(10):
            total += self.adc.read_u16()
            time.sleep_ms(10)
        adc_voltage = (total / 10) * 3.6 / 65535
        return adc_voltage * 3.0

    @staticmethod
    def percentage(voltage):
        if voltage >= 4.20:
            return 100
        if voltage >= 4.00:
            return int(80 + (voltage - 4.00) * 100)
        if voltage >= 3.80:
            return int(50 + (voltage - 3.80) * 150)
        if voltage >= 3.60:
            return int(20 + (voltage - 3.60) * 150)
        if voltage >= 3.40:
            return int((voltage - 3.40) * 100)
        return 0
