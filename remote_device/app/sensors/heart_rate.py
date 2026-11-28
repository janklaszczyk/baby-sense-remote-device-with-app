"""Working peak-based heart-rate monitor extracted from heart_rate.py."""

from utime import ticks_diff, ticks_ms

from app import config


class HeartRateMonitor:
    """Peak-based monitor with configurable interval limits."""

    def __init__(self, sample_rate=100, window_size=10, smoothing_window=5):
        self.sample_rate = sample_rate
        self.window_size = window_size
        self.smoothing_window = smoothing_window
        self.samples = []
        self.timestamps = []
        self.filtered_samples = []

    def add_sample(self, sample):
        timestamp = ticks_ms()
        self.samples.append(sample)
        self.timestamps.append(timestamp)

        if len(self.samples) >= self.smoothing_window:
            smoothed_sample = (
                sum(self.samples[-self.smoothing_window:])
                / self.smoothing_window
            )
            self.filtered_samples.append(smoothed_sample)
        else:
            self.filtered_samples.append(sample)

        if len(self.samples) > self.window_size:
            self.samples.pop(0)
            self.timestamps.pop(0)
            self.filtered_samples.pop(0)

    def find_peaks(self):
        peaks = []
        if len(self.filtered_samples) < 3:
            return peaks

        recent_samples = self.filtered_samples[-self.window_size:]
        min_val = min(recent_samples)
        max_val = max(recent_samples)
        threshold = min_val + 0.50 * (max_val - min_val)

        for i in range(1, len(self.filtered_samples) - 1):
            current = self.filtered_samples[i]
            if current <= threshold:
                continue
            if not (
                current > self.filtered_samples[i - 1]
                and current > self.filtered_samples[i + 1]
            ):
                continue

            peak_time = self.timestamps[i]
            if peaks:
                interval = ticks_diff(peak_time, peaks[-1][0])
                if interval < config.HR_MIN_PEAK_DISTANCE_MS:
                    if current > peaks[-1][1]:
                        peaks[-1] = (peak_time, current)
                    continue
            peaks.append((peak_time, current))

        return peaks

    def calculate_heart_rate(self):
        peaks = self.find_peaks()
        if len(peaks) < 2:
            return None

        intervals = []
        for i in range(1, len(peaks)):
            interval = ticks_diff(peaks[i][0], peaks[i - 1][0])
            if config.HR_MIN_INTERVAL_MS <= interval <= config.HR_MAX_INTERVAL_MS:
                intervals.append(interval)

        if not intervals:
            return None

        intervals.sort()
        middle = len(intervals) // 2
        if len(intervals) % 2:
            median_interval = intervals[middle]
        else:
            median_interval = (intervals[middle - 1] + intervals[middle]) / 2
        return 60000 / median_interval
