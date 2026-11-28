# Baby Sense Pulse Oximeter

MicroPython firmware for a Raspberry Pi Pico, MAX30102 pulse-oximeter and
128x64 SSD1306 OLED. The first milestone displays only heart rate and SpO2.
Temperature, humidity, breathing and alarm outputs are intentionally reserved
for the next hardware revision.

This is a prototype and is **not a medical device**. Do not use it for
diagnosis, treatment decisions or unattended infant monitoring.

## Circuit

Use a MAX30102 breakout with a regulated 3.3 V supply. Do not connect a
5 V-only I2C pull-up to the Pico.

| Pico pin | Signal | Device pin |
| --- | --- | --- |
| 3V3(OUT) | 3.3 V | MAX30102 VIN/VCC, OLED VCC |
| GND | Ground | MAX30102 GND, OLED GND |
| GP4 (pin 6) | I2C0 SDA | MAX30102 SDA, OLED SDA |
| GP5 (pin 7) | I2C0 SCL | MAX30102 SCL, OLED SCL |

The current firmware uses I2C address `0x57` for the MAX30102 and `0x3C` for
the OLED. Most breakout boards already include I2C pull-ups. If both boards
have pull-ups, do not add another strong pull-up network.

### Planned expansion

The existing bench test in `test.py` uses DHT11 data on GP3. Do not connect
that sensor yet unless the firmware is extended to schedule its slow readings.
The planned flex sensor needs a voltage divider into an ADC-capable GPIO, and
the planned buzzer needs a transistor driver and a flyback diode if an
inductive buzzer is used.

## Firmware

Copy these files to the Pico:

* `pulse_oximeter.py`
* `ssd1306.py`

Run `pulse_oximeter.py` from the MicroPython REPL or configure it as
`main.py` for automatic startup. At boot, the serial console prints the I2C
scan and sensor state.

The MAX30102 is configured for red+IR sampling at 100 Hz with a 3-second
rolling window, a 4096-count ADC range, and moderate LED current. The
measurement path uses DC removal, baseline detrending, RMS AC/DC ratios,
red/IR correlation and autocorrelation-based beat-period detection. These
quality gates deliberately show `--` rather than reporting unstable values
when the finger is moving or the optical signal is weak.

For best results, rest one finger lightly on the sensor, shield the sensor
from strong ambient light, and wait several seconds for the rolling window to
fill. A loose finger, motion, cold skin, or a saturated sensor will invalidate
the reading.

## Troubleshooting

* `MAX30102 NOT FOUND`: check 3.3 V, common ground, SDA/SCL, and address `0x57`.
* OLED blank: scan for its address; some modules use `0x3D` instead of `0x3C`.
* `NO FINGER`: check that IR DC is above the configured threshold, neither
  channel is saturated, and the sensor is not covered by opaque material.
  Saturation near 260000 means the LED current or optical path is too strong.
* Values remain `--`: keep still and inspect the serial `Quality` value. A
  quality below the gate indicates motion or poor red/IR correlation.
* `ENODEV` during a measurement usually means the MAX30102 temporarily lost
  power or I2C contact. Check the 3.3 V and GND wires, shorten SDA/SCL wires,
  and avoid pressing or flexing the breakout while testing.

The MAX30102 register setup and display structure are inspired by
[BloodOxygenHeartRateMeter](https://github.com/moononournation/BloodOxygenHeartRateMeter).
The signal-quality approach is an independent MicroPython adaptation of the
method described in
[MAX30102_by_RF](https://github.com/aromring/MAX30102_by_RF).
