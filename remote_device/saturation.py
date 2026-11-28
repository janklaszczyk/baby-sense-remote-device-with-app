"""Compatibility import for the SpO2-only processor.

The device application uses ``app.sensors.saturation`` directly. This module
keeps the old filename importable without reintroducing heart-rate logic.
"""

from app.sensors.saturation import SaturationProcessor

__all__ = ("SaturationProcessor",)
