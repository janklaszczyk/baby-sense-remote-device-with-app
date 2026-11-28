"""SpO2 window processor using the protected Maxim algorithm."""

from algorithm import maxim_heart_rate_and_oxygen_saturation

from app import config
from app.diagnostics import log


class SaturationProcessor:
    def __init__(
        self,
        window_size=config.SPO2_WINDOW_SIZE,
        update_step=config.SPO2_UPDATE_STEP,
    ):
        self.window_size = window_size
        self.update_step = update_step
        self.red_buffer = []
        self.ir_buffer = []
        self.result_updated = False
        self.result_valid = False
        self.last_result = None

    def clear(self):
        self.red_buffer.clear()
        self.ir_buffer.clear()
        self.result_updated = False
        self.result_valid = False
        self.last_result = None

    def add_sample(self, red_reading, ir_reading):
        self.result_updated = False
        self.result_valid = False
        self.last_result = None
        self.red_buffer.append(red_reading)
        self.ir_buffer.append(ir_reading)
        if len(self.ir_buffer) < self.window_size:
            return None

        self.result_updated = True
        try:
            spo2, spo2_valid, unused_heart_rate, unused_hr_valid = (
                maxim_heart_rate_and_oxygen_saturation(
                    self.ir_buffer,
                    self.red_buffer,
                )
            )
            self.last_result = spo2
            self.result_valid = bool(spo2_valid)
        except (ValueError, IndexError, TypeError, ZeroDivisionError) as error:
            log("ERROR", "SPO2 calculation failed", repr(error))
            keep_count = self.window_size - self.update_step
            self.red_buffer = self.red_buffer[-keep_count:]
            self.ir_buffer = self.ir_buffer[-keep_count:]
            return None

        self.red_buffer = self.red_buffer[self.update_step:]
        self.ir_buffer = self.ir_buffer[self.update_step:]

        if spo2_valid:
            return spo2
        log("WARN", "SPO2 invalid", "algorithm_result={}".format(spo2))
        return None
