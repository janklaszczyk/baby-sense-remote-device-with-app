# BabySense

BabySense is a local prototype for measuring heart rate, SpO2 and activity,
displaying the readings on a device, transmitting them over Bluetooth Low
Energy, and storing and visualising them on a Raspberry Pi.

## System architecture

![BabySense system architecture](docs/images/Babysense_architecture.png)

The Seeed XIAO nRF52840 Plus runs MicroPython and reads the MAX30102,
SSD1306 OLED, pressure/flex sensor and battery. It advertises a BLE GATT
telemetry characteristic once per second. A Raspberry Pi BLE bridge receives
the readings, PostgreSQL stores them, and the FastAPI dashboard presents live
and historical data. A Tapo camera can be added through the MediaMTX proxy.

## Hardware overview

![BabySense circuit diagram](docs/images/baby-sense_circuit_image.png)

The implemented sensing and display hardware consists of:

- Seeed Studio XIAO nRF52840 Plus
- Pulsoximetr MAX30102
- 128x64 SSD1306 Blue OLED over I2C
- 20 g to 10 kg RP-L-110 pressure/flex sensor
- Active buzzer with SENV0005 active generator
- 3.7 V Li-Po battery

### Connection table

| XIAO nRF52840 Plus | Pulsoximetr MAX30102 | OLED Blue 0.96", 128x64 I2C | Buzzer with active generator SENV0005 | Pressure sensor Flex 20 g - 10 kg RP-L-110 |
| --- | --- | --- | --- | --- |
| 3V3 | VIN | VCC | + | + |
| GND | GND | GND | - | - |
| D0 | - | - | - | 10 kOhm |
| D1 | - | - | OUT | - |
| D4 / SDA | SDA | SDA | - | - |
| D5 / SCL | SCL | SCL | - | - |

Use regulated 3.3 V for the I2C devices. All grounds must be common. Check
the OLED's I2C address: the firmware uses `0x3C`; some modules use `0x3D`.
The MAX30102 address is `0x57`.

> **Safety:** BabySense is a research prototype and is **not a medical
> device**. Do not use it for diagnosis, treatment decisions or unattended
> infant monitoring.

## Main components

| Directory | Purpose |
| --- | --- |
| [`remote_device/`](remote_device/) | XIAO MicroPython firmware, sensors, OLED, alarm and BLE telemetry |
| [`raspberrypi/`](raspberrypi/) | BLE bridge, FastAPI dashboard, PostgreSQL setup and camera proxy |
| [`deploy.py`](deploy.py) | Upload selected firmware files or the complete firmware to the XIAO |
| [`docs/images/`](docs/images/) | Architecture and circuit graphics used in this README |

## Install and deploy

### 1. Deploy the XIAO firmware

Install MicroPython and the MicroPico/mpremote tooling on the development
computer. Configure the XIAO serial port in [`deploy.py`](deploy.py), then
upload the firmware:

```powershell
python deploy.py
```

The script deploys `main.py`, `app/`, `lib/`, `saturation.py` and
`algorithm.py`. Deploy only changed files for faster iteration:

```powershell
python deploy.py main.py app/display.py
```

The complete hardware and firmware instructions are in the
[remote-device README](remote_device/README.md).

### 2. Configure and start the Raspberry Pi services

Copy the Raspberry Pi project and create the environment file:

```bash
cd raspberrypi
cp .env.example .env
```

Set the PostgreSQL and optional Tapo camera credentials in `.env`, create the
Python environment, and start Docker Compose:

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[test]"
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
```

Install and enable the BLE bridge as a system service:

```bash
sudo cp deploy/babysense-ble.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now babysense-ble
```

Open `http://<raspberry-pi-ip>:8000`. Detailed PostgreSQL, BLE, Docker,
camera, backup and migration instructions are in the
[Raspberry Pi README](raspberrypi/README.md).

## Data flow

1. The XIAO reads the MAX30102, flex sensor and battery.
2. Heart rate, SpO2 and activity are evaluated locally.
3. An OLED and optional active buzzer provide local feedback.
4. The Pi polls the `BabySense` BLE characteristic once per second.
5. The bridge validates the 20-byte float payload and writes it to PostgreSQL.
6. FastAPI exposes live and historical readings, and optional camera video.

## Firmware behavior

- Missing or unstable measurements are reported as unavailable.
- Activity is based on the flex signal range over the configured rolling
  window.
- Activity states are `0=QUIET`, `1=LOW`, `2=MEDIUM`, and `3=HIGH`.
- The buzzer activates when SpO2 is below the configured limit and activity is
  quiet.
- BLE polling runs once per second when the device is available.
- The OLED, diagnostics and telemetry share the same current vital-sign state.

## Repository documentation

- [Remote-device firmware and hardware](remote_device/README.md)
- [Raspberry Pi, database and dashboard](raspberrypi/README.md)
