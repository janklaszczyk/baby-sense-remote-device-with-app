"""Baby Sense device entry point."""

try:
    import gc
    import time

    from max30102 import MAX30102, MAX30105_PULSE_AMP_MEDIUM

    from app import config
    from app.alarm import Alarm
    from app.diagnostics import (
        exception,
        log,
        measurement,
        start as start_diagnostics,
    )
    from app.display import Display
    from app.hardware import create_display, create_i2c
    from app.sensors.battery import Battery
    from app.sensors.flex import FlexSensor, RollingActivityDetector
    from app.sensors.heart_rate import HeartRateMonitor
    from app.sensors.saturation import SaturationProcessor
    from app.telemetry import BLETelemetryTransport, build_payload
except Exception as error:
    print("FATAL: firmware module import failed:", repr(error))
    try:
        import sys
        print_exception = getattr(sys, "print_exception", None)
        if print_exception is not None:
            print_exception(error)
    except ImportError:
        pass
    raise


def _run_application():
    log("INFO", "BOOT", "Baby Sense firmware starting")
    log(
        "INFO",
        "CONFIG",
        "I2C={}Hz SpO2_limit={}% activity_window={}s thresholds={}/{}/{} "
        "ADC/s={}".format(
            config.I2C_FREQUENCY,
            config.LOW_SPO2_LIMIT,
            config.ACTIVITY_WINDOW_SECONDS,
            config.ACTIVITY_THRESHOLD_ADC,
            config.ACTIVITY_MEDIUM_THRESHOLD_ADC,
            config.ACTIVITY_HIGH_THRESHOLD_ADC,
            config.FLEX_SAMPLE_RATE_HZ,
        ),
    )
    log("INFO", "INIT", "initializing I2C and OLED")
    i2c = create_i2c()
    addresses = i2c.scan()
    log("INFO", "I2C scan", "addresses={}".format(addresses))
    display = Display(create_display(i2c))
    log("INFO", "INIT", "OLED ready at 0x{:02X}".format(config.OLED_ADDRESS))
    alarm = Alarm()
    log("INFO", "INIT", "active-low buzzer ready on D1/A1")
    battery = Battery()
    log("INFO", "INIT", "battery ADC initialized")
    flex = FlexSensor()
    activity = RollingActivityDetector()
    log("INFO", "INIT", "flex ADC initialized on D0/A0")
    heart_rate = HeartRateMonitor(
        sample_rate=config.MAX30102_EFFECTIVE_SAMPLE_RATE,
        window_size=config.MAX30102_EFFECTIVE_SAMPLE_RATE * 3,
    )
    saturation = SaturationProcessor()

    log("INFO", "INIT", "initializing MAX30102")
    sensor = MAX30102(i2c=i2c)
    if sensor.i2c_address not in addresses:
        display.message("MAX30102", "not found")
        raise RuntimeError("MAX30102 was not found")
    if not sensor.check_part_id():
        display.message("MAX30102", "wrong device")
        raise RuntimeError("Unsupported MAX30102-compatible device")
    log("INFO", "MAX30102 detected", "address=0x{:02X}".format(sensor.i2c_address))

    # setup_sensor() calls the driver's unbounded soft_reset() polling loop.
    # Configure the required registers directly so a stuck reset bit cannot
    # silently hang startup.
    log("INFO", "MAX30102 setup", "waking sensor")
    sensor.wakeup()
    log("INFO", "MAX30102 setup", "setting FIFO average")
    sensor.set_fifo_average(config.MAX30102_FIFO_AVERAGE)
    log("INFO", "MAX30102 setup", "enabling FIFO rollover")
    sensor.enable_fifo_rollover()
    log("INFO", "MAX30102 setup", "configuring red + IR mode")
    sensor.disable_slots()
    sensor.set_led_mode(2)
    log("INFO", "MAX30102 setup", "setting ADC range")
    sensor.set_adc_range(16384)
    log("INFO", "MAX30102 setup", "setting sample rate")
    sensor.set_sample_rate(config.MAX30102_SAMPLE_RATE)
    log("INFO", "MAX30102 setup", "setting pulse width")
    sensor.set_pulse_width(411)
    log("INFO", "MAX30102 setup", "setting LED amplitude")
    sensor.set_active_leds_amplitude(MAX30105_PULSE_AMP_MEDIUM)
    log("INFO", "MAX30102 setup", "clearing sensor FIFO")
    sensor.clear_fifo()
    log(
        "INFO",
        "MAX30102 configured",
        "rate={}Hz average={} effective={}Hz".format(
            config.MAX30102_SAMPLE_RATE,
            config.MAX30102_FIFO_AVERAGE,
            config.MAX30102_EFFECTIVE_SAMPLE_RATE,
        ),
    )
    display.message("Baby Sense", "starting...")
    try:
        telemetry = BLETelemetryTransport()
    except ImportError as error:
        telemetry = None
        if config.PLOTTER_MODE:
            print("BLE unavailable; local sensing continues: {}".format(error))
        else:
            exception("ERROR", "BLE telemetry unavailable; local sensing continues", error)
    if telemetry is not None:
        log(
            "INFO",
            "BLE",
            "advertising telemetry as {}".format(config.BLE_DEVICE_NAME),
        )
    log("INFO", "READY", "entering measurement loop")
    start_diagnostics()

    current_hr = None
    current_spo2 = None
    now = time.ticks_ms()
    last_hr_update = now
    last_battery_update = now
    last_display_update = now
    last_diagnostic = now
    last_poll_notice = now
    battery_voltage = None
    battery_percent = None
    next_activity_sample = now
    last_ppg_sample_time = now
    last_spo2_result_time = None
    ppg_timed_out = False
    last_flex_adc = None
    last_red = None
    last_ir = None
    last_spo2_result = None
    last_spo2_valid = None
    mem_free = getattr(gc, "mem_free", None)
    finger_detected = None
    loop_count = 0
    log("INFO", "POLL", "starting initial MAX30102 poll")
    poll_notice_active = True

    while True:
        poll_start = time.ticks_ms()
        if time.ticks_diff(poll_start, last_poll_notice) >= (
            config.POLL_DIAGNOSTIC_INTERVAL_MS
        ):
            log("INFO", "POLL", "starting MAX30102 poll")
            last_poll_notice = poll_start
            poll_notice_active = True
        try:
            sensor.check()
            loop_count += 1
            if poll_notice_active:
                log(
                    "INFO",
                    "POLL",
                    "MAX30102 poll returned in {} ms".format(
                        time.ticks_diff(time.ticks_ms(), poll_start)
                    ),
                )
                poll_notice_active = False
            while sensor.available():
                red_reading = sensor.pop_red_from_storage()
                ir_reading = sensor.pop_ir_from_storage()
                last_ppg_sample_time = time.ticks_ms()
                ppg_timed_out = False
                last_red = red_reading
                last_ir = ir_reading

                if ir_reading < config.MAX30102_NO_FINGER_THRESHOLD:
                    if finger_detected is not False:
                        log("WARN", "MAX30102", "no finger / low IR signal")
                    finger_detected = False
                    heart_rate.samples.clear()
                    heart_rate.timestamps.clear()
                    heart_rate.filtered_samples.clear()
                    saturation.clear()
                    current_hr = None
                    current_spo2 = None
                    last_spo2_result_time = None
                    last_spo2_result = None
                    last_spo2_valid = None
                    continue

                if finger_detected is not True:
                    log("INFO", "MAX30102", "finger signal detected")
                finger_detected = True
                heart_rate.add_sample(ir_reading)
                spo2 = saturation.add_sample(red_reading, ir_reading)
                if saturation.result_updated:
                    current_spo2 = spo2
                    last_spo2_result_time = time.ticks_ms()
                    last_spo2_result = saturation.last_result
                    last_spo2_valid = saturation.result_valid
                    spo2_log_details = ""
                    if not config.PLOTTER_MODE:
                        spo2_log_details = "value={} raw_red={} raw_ir={}".format(
                            (
                                "{}%".format(spo2)
                                if saturation.result_valid
                                else "INVALID({})".format(saturation.last_result)
                            ),
                            red_reading,
                            ir_reading,
                        )
                    log(
                        "INFO" if saturation.result_valid else "WARN",
                        "SPO2_RESULT",
                        spo2_log_details,
                    )
                    measurement(
                        1,
                        loop_count,
                        current_hr,
                        current_spo2,
                        last_spo2_result,
                        last_spo2_valid,
                        activity.status,
                        activity.delta_adc,
                        last_flex_adc,
                        red_reading,
                        ir_reading,
                        alarm.active,
                        "YES",
                        time.ticks_diff(time.ticks_ms(), last_ppg_sample_time),
                        0,
                        time.ticks_diff(time.ticks_ms(), last_hr_update),
                        battery_voltage,
                        battery_percent,
                        mem_free() if mem_free is not None else -1,
                    )
        except OSError as error:
            exception("ERROR", "MAX30102 I2C error; resetting signal buffers", error)
            heart_rate.samples.clear()
            heart_rate.timestamps.clear()
            heart_rate.filtered_samples.clear()
            saturation.clear()
            current_hr = None
            current_spo2 = None
            last_spo2_result_time = None
            last_spo2_result = None
            last_spo2_valid = None
            try:
                display.message("Sensor error", "retrying...")
            except OSError as display_error:
                exception("ERROR", "OLED unavailable during sensor error", display_error)
            time.sleep_ms(config.SENSOR_RETRY_DELAY_MS)
            continue

        now = time.ticks_ms()
        poll_duration = time.ticks_diff(now, poll_start)
        if poll_duration > 100:
            log("WARN", "SLOW MAX30102 poll", "{} ms".format(poll_duration))

        ppg_age = time.ticks_diff(now, last_ppg_sample_time)
        if (
            ppg_age >= config.PPG_STALE_TIMEOUT_MS
            and not ppg_timed_out
        ):
            log(
                "ERROR",
                "STALE MAX30102 data",
                "no samples for {} ms; clearing displayed vitals".format(ppg_age),
            )
            heart_rate.samples.clear()
            heart_rate.timestamps.clear()
            heart_rate.filtered_samples.clear()
            saturation.clear()
            current_hr = None
            current_spo2 = None
            last_spo2_result_time = None
            last_spo2_result = None
            last_spo2_valid = None
            ppg_timed_out = True

        if time.ticks_diff(now, last_hr_update) >= 2000:
            current_hr = heart_rate.calculate_heart_rate()
            last_hr_update = now

        now = time.ticks_ms()
        if time.ticks_diff(now, next_activity_sample) >= 0:
            try:
                last_flex_adc = flex.read()
                activity.add_sample(last_flex_adc)
            except OSError as error:
                exception("ERROR", "flex ADC read failed", error)
            finally:
                sample_time = time.ticks_ms()
                next_activity_sample = time.ticks_add(
                    sample_time,
                    config.ACTIVITY_SAMPLE_INTERVAL_MS,
                )

        if time.ticks_diff(now, last_battery_update) >= 60000:
            try:
                battery_voltage = battery.read_voltage()
                battery_percent = battery.percentage(battery_voltage)
                log(
                    "INFO",
                    "BATTERY",
                    "{:.2f}V {}%".format(battery_voltage, battery_percent),
                )
                last_battery_update = now
            except OSError as error:
                exception("ERROR", "battery ADC read failed", error)

        alarm.update(current_spo2, activity.is_quiet)
        if time.ticks_diff(now, last_display_update) >= (
            config.DISPLAY_UPDATE_INTERVAL_MS
        ):
            try:
                display.vitals(
                    current_hr,
                    current_spo2,
                    activity.status,
                    battery_percent,
                )
            except OSError as error:
                exception("ERROR", "OLED I2C update failed", error)
            last_display_update = now

        if time.ticks_diff(now, last_diagnostic) >= (
            config.DIAGNOSTIC_INTERVAL_MS
        ):
            spo2_age = (
                "--"
                if last_spo2_result_time is None
                else time.ticks_diff(now, last_spo2_result_time)
            )
            heap_free = mem_free() if mem_free is not None else -1
            if ppg_timed_out:
                finger_state = "STALE"
            elif finger_detected is None:
                finger_state = "WAIT"
            elif finger_detected:
                finger_state = "YES"
            else:
                finger_state = "NO"
            if telemetry is not None:
                payload = build_payload(
                    current_hr,
                    current_spo2,
                    activity.status,
                    battery_voltage,
                    battery_percent,
                )
                try:
                    telemetry.publish(payload)
                except OSError as error:
                    exception("ERROR", "BLE telemetry update failed", error)
            measurement(
                0,
                loop_count,
                current_hr,
                current_spo2,
                last_spo2_result,
                last_spo2_valid,
                activity.status,
                activity.delta_adc,
                last_flex_adc,
                last_red,
                last_ir,
                alarm.active,
                finger_state,
                ppg_age,
                -1 if spo2_age == "--" else spo2_age,
                time.ticks_diff(now, last_hr_update),
                battery_voltage,
                battery_percent,
                heap_free,
            )
            last_diagnostic = now
            loop_count = 0

        time.sleep_ms(5)


def main():
    try:
        _run_application()
    except Exception as error:
        exception("FATAL", "application stopped", error)
        if not config.PLOTTER_MODE:
            raise


if __name__ == "__main__":
    main()
