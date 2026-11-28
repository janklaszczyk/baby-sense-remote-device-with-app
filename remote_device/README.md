# Baby Sense firmware

This project targets a Seeed XIAO nRF52840 running MicroPython.

## Firmware layout

- `main.py` is the single device entry point.
- `app/` contains application code split by responsibility:
  - `hardware.py` creates shared I2C and OLED devices.
  - `display.py` renders heart rate, SpO2, activity, and battery status.
  - `alarm.py` drives the buzzer for configured vital-sign limits.
  - `sensors/heart_rate.py` contains the working peak-based heart-rate monitor.
  - `sensors/saturation.py` contains only the SpO2 window processing.
  - `sensors/flex.py` and `sensors/battery.py` expose reusable sensor APIs.
  - `telemetry.py` builds the vital-sign payload and exposes it over BLE GATT.
- `lib/` contains third-party/device drivers and is intentionally unchanged.
- `algorithm.py` contains the protected Maxim SpO2 algorithm and is intentionally unchanged.

The XIAO nRF52840 has BLE but no Wi-Fi. Firmware exposes the latest vital-sign
payload through a readable BLE GATT characteristic. A Raspberry Pi BLE client
polls it once per second and stores the readings in PostgreSQL.

The flex ADC is sampled at the configured rate into a fixed-size ring buffer.
Activity is classified from the most recent 30 seconds only using its ADC
range (`maximum - minimum`). State `0` is at or below 500; state `1` is above
500 and below 1500; state `2` is 1500 to below 4000; state `3` is 4000 or
above. These configurable 500/1500/4000 ADC thresholds are initial engineering
estimates and should be calibrated on the installed sensor and bed. The OLED
shows `ACT: WAIT` until a full window is available, then shows the numeric
state and its label. The active-low buzzer on `Pin.board.D1_A1` asserts only
when SpO2 is below 95% and activity is state `0` (at or below the original
threshold). The MAX30102 is configured at 200 Hz with averaging by 8, giving
the 25 Hz effective rate expected by the protected Maxim SpO2 algorithm.

The OLED and diagnostic status log refresh once per second from the same
vital-sign state. Sensor and display I2C errors are reported and retried.

Serial output defaults to a clean MicroPico Plotter stream with three named
series: heart rate, SpO2, and activity state (`-1=WAIT`, `0=QUIET`, `1=LOW`,
`2=MEDIUM`, `3=HIGH`).
The header is printed as the first line each time `main()` starts. Rows use
`print("%.1f, %.1f, %.1f" % (...))` with comma-space separators. Missing
heart-rate or SpO2 values are shown as `-1`. Text logs are suppressed in
Plotter mode; set `PLOTTER_MODE = False` to use human-readable diagnostics and
exception tracebacks instead.

Connect to the board's USB serial console before resetting it. MAX30102 startup
configures the sensor registers directly instead of calling the bundled
driver's reset helper, which polls the reset bit without a timeout.

## BLE and PostgreSQL telemetry

The XIAO advertises as `BabySense` using the firmware's `ubluepy` BLE API. Its
read-only characteristic contains a 20-byte little-endian record of five
IEEE-754 float32 values, in this order: `heart_rate`, `spo2`, `activity`,
`battery_voltage`, `battery_percent`. A NaN value represents `null`; the Pi
bridge decodes the record into this payload shape. Activity is numeric (`0` to
`3`), or `null` while its initial rolling window is being collected:

```json
{
  "heart_rate": 72.0,
  "spo2": 98,
  "activity": 1,
  "battery_voltage": 3.71,
  "battery_percent": 85
}
```

Unavailable readings become JSON `null` in the decoded payload. Activity
values are `0=QUIET`, `1=LOW`, `2=MEDIUM`, and `3=HIGH`. The Raspberry Pi runs
`server/ble_postgres_bridge.py` as the BLE central and polls the characteristic
once per second. It creates or migrates `baby_sense_readings` if needed and
records the fields with a server-side `received_at` timestamp. Previous text
activity values are migrated as `WAIT -> null`, `NEG -> 0`, and `POS -> 1`.
Set a PostgreSQL connection URL in the environment; do not place database
credentials in firmware or source files.

On the XIAO, deploy the firmware and restart it:

```powershell
python deploy.py main.py app/config.py app/telemetry.py
```

The installed XIAO MicroPython firmware must include the `ubluepy` module. If
it is missing, sensor/display operation continues locally and the serial
console reports that BLE telemetry is unavailable; use firmware that provides
`ubluepy` to connect to the Pi.

Copy the `server/` folder to the Raspberry Pi. Install BlueZ and Python
dependencies, configure PostgreSQL and the connection URL, then run the bridge:

```sh
sudo apt install bluez
python3 -m venv .venv
. .venv/bin/activate
pip install -r server/requirements.txt
export BABY_SENSE_DATABASE_URL='postgresql://USER:PASSWORD@localhost:5432/DATABASE'
python server/ble_postgres_bridge.py
```

The bridge logs connection, validation, and database errors and retries BLE
connection/read failures. BLE telemetry is currently readable by nearby BLE
clients without pairing; use pairing/encryption before handling sensitive
deployment data.

## Deployment

Copy `main.py`, `config.py`, `app/`, `algorithm.py`, and `lib/` to the board.
The existing root-level scripts are retained as standalone hardware test
programs during the migration.

For iterative development, deploy only the changed file(s), for example:

```powershell
python deploy.py main.py app/sensors/flex.py
```

With no file arguments, `deploy.py` deploys the complete firmware and drivers.
After a partial deploy, reset the board (or issue a MicroPython soft reset) to
reload imported modules. Keep the VS Code serial monitor open and reconnect if
USB serial disconnects during reset.
