"""Shared hardware initialization."""

from machine import I2C, Pin

from app import config
import ssd1306


def create_i2c():
    return I2C(
        config.I2C_ID,
        sda=Pin(config.I2C_SDA_PIN),
        scl=Pin(config.I2C_SCL_PIN),
        freq=config.I2C_FREQUENCY,
    )


def create_display(i2c):
    return ssd1306.SSD1306_I2C(
        config.OLED_WIDTH,
        config.OLED_HEIGHT,
        i2c,
        addr=config.OLED_ADDRESS,
    )
