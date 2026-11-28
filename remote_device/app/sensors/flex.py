"""Flex sensor activity sampler."""

from array import array
from machine import ADC, Pin
from utime import ticks_diff, ticks_ms

from app import config


class FlexSensor:
    def __init__(self):
        # Use the XIAO board alias; a raw Pin(1) is not necessarily D0/A0.
        self.adc = ADC(Pin.board.D0_A0)

    def read(self):
        return self.adc.read_u16()


class RollingActivityDetector:
    """Track ADC range using only readings from the rolling time window."""

    def __init__(
        self,
        window_seconds=config.ACTIVITY_WINDOW_SECONDS,
        sample_rate_hz=config.FLEX_SAMPLE_RATE_HZ,
        threshold=config.ACTIVITY_THRESHOLD_ADC,
        medium_threshold=config.ACTIVITY_MEDIUM_THRESHOLD_ADC,
        high_threshold=config.ACTIVITY_HIGH_THRESHOLD_ADC,
        max_sample_gap_ms=config.ACTIVITY_MAX_SAMPLE_GAP_MS,
    ):
        if (
            window_seconds <= 0
            or sample_rate_hz <= 0
            or max_sample_gap_ms <= 0
        ):
            raise ValueError("Window, rate, and maximum sample gap must be positive")
        if not (0 <= threshold < medium_threshold < high_threshold <= 65535):
            raise ValueError(
                "Activity thresholds must be ordered within the 16-bit ADC range"
            )

        self.window_ms = window_seconds * 1000
        self.threshold = threshold
        self.medium_threshold = medium_threshold
        self.high_threshold = high_threshold
        self.max_sample_gap_ms = max_sample_gap_ms
        self.capacity = window_seconds * sample_rate_hz + 1
        if self.capacity > 65536:
            raise ValueError("Configured activity window exceeds ring index size")
        # MicroPython arrays may not implement array * count; build at startup.
        self._values = array("H", [0] * self.capacity)
        self._timestamps = array("I", [0] * self.capacity)
        # Monotonic index queues keep the live minimum and maximum in O(1).
        self._minimum_indices = array("H", [0] * self.capacity)
        self._maximum_indices = array("H", [0] * self.capacity)
        self._head = 0
        self._count = 0
        self._minimum_head = 0
        self._minimum_count = 0
        self._maximum_head = 0
        self._maximum_count = 0
        self._started_at = None
        self._window_ready = False
        self.delta_adc = 0
        self.activity_level = None

    def clear(self):
        self._head = 0
        self._count = 0
        self._minimum_head = 0
        self._minimum_count = 0
        self._maximum_head = 0
        self._maximum_count = 0
        self._started_at = None
        self._window_ready = False
        self.delta_adc = 0
        self.activity_level = None

    @property
    def is_ready(self):
        return self._window_ready

    @property
    def is_quiet(self):
        if not self.is_ready:
            return None
        return self.activity_level == 0

    @property
    def status(self):
        return self.activity_level

    @property
    def status_label(self):
        if not self.is_ready:
            return "WAIT"
        return ("QUIET", "LOW", "MEDIUM", "HIGH")[self.activity_level]

    @property
    def sample_count(self):
        return self._count

    def add_sample(self, value, timestamp_ms=None):
        """Add one ADC reading; timestamps support exact expiry after stalls."""
        if timestamp_ms is None:
            timestamp_ms = ticks_ms()
        if self._count > 0 and ticks_diff(
            timestamp_ms,
            self._timestamps[(self._head + self._count - 1) % self.capacity],
        ) > self.max_sample_gap_ms:
            self.clear()
        if self._started_at is None:
            self._started_at = timestamp_ms

        # Expire old readings before adding the new sample.
        while self._count > 0 and ticks_diff(
            timestamp_ms,
            self._timestamps[self._head],
        ) > self.window_ms:
            expired_index = self._head
            if (
                self._minimum_count > 0
                and self._minimum_indices[self._minimum_head] == expired_index
            ):
                self._minimum_head += 1
                if self._minimum_head == self.capacity:
                    self._minimum_head = 0
                self._minimum_count -= 1
            if (
                self._maximum_count > 0
                and self._maximum_indices[self._maximum_head] == expired_index
            ):
                self._maximum_head += 1
                if self._maximum_head == self.capacity:
                    self._maximum_head = 0
                self._maximum_count -= 1

            self._head += 1
            if self._head == self.capacity:
                self._head = 0
            self._count -= 1

        if self._count == self.capacity:
            raise RuntimeError(
                "Activity sample rate exceeded the configured ring capacity"
            )

        index = self._head + self._count
        if index >= self.capacity:
            index -= self.capacity
        self._values[index] = value
        self._timestamps[index] = timestamp_ms

        while self._minimum_count > 0:
            tail = self._minimum_head + self._minimum_count - 1
            if tail >= self.capacity:
                tail -= self.capacity
            if self._values[self._minimum_indices[tail]] < value:
                break
            self._minimum_count -= 1
        tail = self._minimum_head + self._minimum_count
        if tail >= self.capacity:
            tail -= self.capacity
        self._minimum_indices[tail] = index
        self._minimum_count += 1

        while self._maximum_count > 0:
            tail = self._maximum_head + self._maximum_count - 1
            if tail >= self.capacity:
                tail -= self.capacity
            if self._values[self._maximum_indices[tail]] > value:
                break
            self._maximum_count -= 1
        tail = self._maximum_head + self._maximum_count
        if tail >= self.capacity:
            tail -= self.capacity
        self._maximum_indices[tail] = index
        self._maximum_count += 1

        self._count += 1

        # Readiness is based on elapsed time since startup, not the current
        # oldest sample, which naturally drifts inside the rolling window.
        if ticks_diff(timestamp_ms, self._started_at) >= self.window_ms:
            self._window_ready = True
            minimum_index = self._minimum_indices[self._minimum_head]
            maximum_index = self._maximum_indices[self._maximum_head]
            self.delta_adc = (
                self._values[maximum_index] - self._values[minimum_index]
            )
            if self.delta_adc <= self.threshold:
                self.activity_level = 0
            elif self.delta_adc < self.medium_threshold:
                self.activity_level = 1
            elif self.delta_adc < self.high_threshold:
                self.activity_level = 2
            else:
                self.activity_level = 3
        else:
            self.delta_adc = 0
            self.activity_level = None
