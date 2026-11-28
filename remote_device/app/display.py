"""OLED presentation for the current vital-sign state."""


class Display:
    def __init__(self, oled):
        self.oled = oled

    def message(self, line1, line2=""):
        self.oled.fill(0)
        self.oled.text(line1, 0, 20)
        if line2:
            self.oled.text(line2, 0, 35)
        self.oled.show()

    def vitals(self, heart_rate, spo2, activity_level, battery_percent):
        self.oled.fill(0)
        self.oled.text("BABY SENSE", 0, 0)
        self.oled.text(
            "HR: {}".format(
                "--" if heart_rate is None else "{:.0f} bpm".format(heart_rate)
            ),
            0,
            14,
        )
        self.oled.text(
            "SpO2: {}".format(
                "--" if spo2 is None else "{:.0f}%".format(spo2)
            ),
            0,
            28,
        )
        if activity_level is None:
            activity_text = "ACT: WAIT"
        else:
            activity_names = ("QUIET", "LOW", "MED", "HIGH")
            activity_text = "ACT: {} {}".format(
                activity_level,
                activity_names[activity_level],
            )
        self.oled.text(activity_text, 0, 42)
        self.oled.text(
            "BAT: {}%".format(
                "--" if battery_percent is None else battery_percent
            ),
            0,
            56,
        )
        self.oled.show()
