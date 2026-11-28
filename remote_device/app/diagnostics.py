"""Small serial logger for on-device troubleshooting."""

import sys

from utime import ticks_ms

from app import config


def start():
    if config.PLOTTER_MODE:
        print("heart_rate_bpm, spo2_pct, activity_state_code")


def log(level, event, details=""):
    if config.PLOTTER_MODE:
        return
    timestamp = ticks_ms()
    if details:
        print("[{:>10} ms] {} {}: {}".format(timestamp, level, event, details))
    else:
        print("[{:>10} ms] {} {}".format(timestamp, level, event))


def exception(level, event, error):
    log(level, event, repr(error))
    if config.PLOTTER_MODE and level != "FATAL":
        return
    print_exception = getattr(sys, "print_exception", None)
    if print_exception is not None:
        print_exception(error)


def measurement(
    record_type,
    loop_count,
    heart_rate,
    display_spo2,
    algorithm_spo2,
    spo2_valid,
    activity_level,
    activity_delta,
    flex_adc,
    red,
    ir,
    alarm_active,
    finger_state,
    ppg_age,
    spo2_age,
    hr_calc_age,
    battery_voltage,
    battery_percent,
    heap_free,
):
    if not config.PLOTTER_MODE:
        if record_type == 0:
            print(
                "[{:>10} ms] STATUS loops={} HR={} SpO2={} "
                "Activity={} delta={} flex={} red={} IR={} alarm={} "
                "finger={} PPG_age_ms={} SpO2_age_ms={} HR_age_ms={} "
                "battery={}V/{}% heap_free={}".format(
                    ticks_ms(),
                    loop_count,
                    "--" if heart_rate is None else heart_rate,
                    "--" if display_spo2 is None else display_spo2,
                    activity_level,
                    -1 if activity_delta is None else activity_delta,
                    -1 if flex_adc is None else flex_adc,
                    -1 if red is None else red,
                    -1 if ir is None else ir,
                    int(alarm_active),
                    finger_state,
                    -1 if ppg_age is None else ppg_age,
                    -1 if spo2_age is None else spo2_age,
                    -1 if hr_calc_age is None else hr_calc_age,
                    -1 if battery_voltage is None else battery_voltage,
                    -1 if battery_percent is None else battery_percent,
                    -1 if heap_free is None else heap_free,
                )
            )
        return
    heart_rate_bpm = -1.0 if heart_rate is None else heart_rate
    spo2_pct = -1.0 if display_spo2 is None else display_spo2
    activity_state_code = -1 if activity_level is None else activity_level
    print("%.1f, %.1f, %.1f" % (heart_rate_bpm, spo2_pct, activity_state_code))
