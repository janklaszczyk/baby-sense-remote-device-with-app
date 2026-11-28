"""
MicroPython port of Maxim Integrated's MAXREFDES117 heart-rate / SpO2 algorithm.

Reference implementation:
    Maxim Integrated / MAXREFDES117 algorithm.cpp
    SparkFun MAX3010x Sensor Library: src/spo2_algorithm.cpp

This file intentionally keeps the reference algorithm's mathematics and
thresholds as close as possible to the C/C++ implementation. It does NOT add
extra filtering, smoothing, calibration, motion rejection, or quality scoring.
Those should be added separately after this reference port has been validated.

Expected input:
    - IR and RED samples from MAX30102
    - 25 samples/second (FreqS = 25)
    - 100 samples per calculation window (4 seconds)

Return order:
    spo2, spo2_valid, heart_rate, heart_rate_valid

License:
    The original Maxim source carries a permissive license requiring the
    original copyright/permission notice to be retained. This port keeps that
    attribution and notice in source form below.

Original notice (Maxim Integrated Products, Inc., 2016):
    Copyright (C) 2016 Maxim Integrated Products, Inc., All Rights Reserved.

    Permission is hereby granted, free of charge, to any person obtaining a
    copy of this software and associated documentation files (the "Software"),
    to deal in the Software without restriction, including without limitation
    the rights to use, copy, modify, merge, publish, distribute, sublicense,
    and/or sell copies of the Software, and to permit persons to whom the
    Software is furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included
    in all copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS
    OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL
    MAXIM INTEGRATED BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY,
    WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF
    OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.

    Except as contained in this notice, the name of Maxim Integrated Products,
    Inc. shall not be used except as stated in Maxim Integrated's Branding
    Policy.

    The mere transfer of this software does not imply any licenses of trade
    secrets, proprietary technology, copyrights, patents, maskwork rights, or
    other intellectual property. Maxim Integrated Products, Inc. retains all
    ownership rights.
"""

# ---------------------------------------------------------------------------
# Reference constants from spo2_algorithm.h
# ---------------------------------------------------------------------------

FREQ_S = 25                  # sampling frequency used by Maxim algorithm
BUFFER_SIZE = FREQ_S * 4     # 100 samples = 4 seconds
MA4_SIZE = 4                 # must remain 4 in reference algorithm

SPO2_INVALID = -999
HR_INVALID = -999

# Maxim lookup table: ratioAverage -> SpO2.
# The reference algorithm accepts ratioAverage values 3..183.
SPO2_TABLE = (
    95, 95, 95, 96, 96, 96, 97, 97, 97, 97, 97, 98, 98, 98, 98, 98, 99, 99, 99, 99,
    99, 99, 99, 99, 100, 100, 100, 100, 100, 100, 100, 100, 100, 100, 100, 100, 100, 100, 100, 100,
    100, 100, 100, 100, 99, 99, 99, 99, 99, 99, 99, 99, 98, 98, 98, 98, 98, 98, 97, 97,
    97, 97, 96, 96, 96, 96, 95, 95, 95, 94, 94, 94, 93, 93, 93, 92, 92, 92, 91, 91,
    90, 90, 89, 89, 89, 88, 88, 87, 87, 86, 86, 85, 85, 84, 84, 83, 82, 82, 81, 81,
    80, 80, 79, 78, 78, 77, 76, 76, 75, 74, 74, 73, 72, 72, 71, 70, 69, 69, 68, 67,
    66, 66, 65, 64, 63, 62, 62, 61, 60, 59, 58, 57, 56, 56, 55, 54, 53, 52, 51, 50,
    49, 48, 47, 46, 45, 44, 43, 42, 41, 40, 39, 38, 37, 36, 35, 34, 33, 31, 30, 29,
    28, 27, 26, 25, 23, 22, 21, 20, 19, 17, 16, 15, 14, 12, 11, 10, 9, 7, 6, 5,
    3, 2, 1, 0,
)


# ---------------------------------------------------------------------------
# Small helpers: direct translations of Maxim helper routines
# ---------------------------------------------------------------------------

def maxim_sort_ascend(values, n_size=None):
    """Insertion-sort values in ascending order, matching Maxim's code."""
    if n_size is None:
        n_size = len(values)

    for i in range(1, n_size):
        temp = values[i]
        j = i
        while j > 0 and temp < values[j - 1]:
            values[j] = values[j - 1]
            j -= 1
        values[j] = temp


def maxim_sort_indices_descend(values, indices, n_size):
    """Direct translation of maxim_sort_indices_descend()."""
    for i in range(1, n_size):
        temp = indices[i]
        j = i
        while j > 0 and values[temp] > values[indices[j - 1]]:
            indices[j] = indices[j - 1]
            j -= 1
        indices[j] = temp


def maxim_peaks_above_min_height(pn_locs, pn_x, n_min_height):
    """Direct Python translation of maxim_peaks_above_min_height()."""
    n_size = len(pn_x)
    n_npks = 0
    i = 1

    while i < n_size - 1:
        if pn_x[i] > n_min_height and pn_x[i] > pn_x[i - 1]:
            n_width = 1

            while i + n_width < n_size and pn_x[i] == pn_x[i + n_width]:
                n_width += 1

            if i + n_width < n_size and pn_x[i] > pn_x[i + n_width] and n_npks < 15:
                pn_locs[n_npks] = i
                n_npks += 1
                i += n_width + 1
            else:
                i += n_width
        else:
            i += 1

    return n_npks


def maxim_remove_close_peaks(pn_locs, n_npks, pn_x, n_min_distance):
    """Direct translation of maxim_remove_close_peaks()."""
    # Order peak locations by descending signal amplitude. The locations are
    # kept as indices into pn_x, exactly like the C implementation.
    maxim_sort_indices_descend(pn_x, pn_locs, n_npks)

    for i in range(-1, n_npks):
        n_old_npks = n_npks
        n_npks = i + 1

        for j in range(i + 1, n_old_npks):
            reference = -1 if i == -1 else pn_locs[i]
            n_dist = pn_locs[j] - reference

            # Keep peaks that are separated by more than n_min_distance.
            if n_dist > n_min_distance or n_dist < -n_min_distance:
                pn_locs[n_npks] = pn_locs[j]
                n_npks += 1

    maxim_sort_ascend(pn_locs, n_npks)
    return n_npks


def maxim_find_peaks(pn_locs, pn_x, n_min_height, n_min_distance, n_max_num):
    """Direct translation of maxim_find_peaks()."""
    n_npks = maxim_peaks_above_min_height(pn_locs, pn_x, n_min_height)
    n_npks = maxim_remove_close_peaks(pn_locs, n_npks, pn_x, n_min_distance)
    return min(n_npks, n_max_num)


# ---------------------------------------------------------------------------
# Main MAXREFDES117 algorithm
# ---------------------------------------------------------------------------

def maxim_heart_rate_and_oxygen_saturation(ir_buffer, red_buffer):
    """
    Calculate heart rate and SpO2 using Maxim's MAXREFDES117 algorithm.

    Parameters
    ----------
    ir_buffer : sequence of int
        IR samples from MAX30102.
    red_buffer : sequence of int
        RED samples from MAX30102.

    Returns
    -------
    tuple
        (spo2, spo2_valid, heart_rate, heart_rate_valid)

    Notes
    -----
    - The reference algorithm is designed around 25 samples/s and a
      100-sample (4-second) buffer.
    - Inputs are deliberately not filtered or normalized before processing.
    - Invalid results are returned as -999, just as in the reference code.
    """

    n_ir_buffer_length = len(ir_buffer)

    if n_ir_buffer_length != len(red_buffer):
        raise ValueError("IR and RED buffers must have the same length")

    if n_ir_buffer_length <= 0:
        raise ValueError("Buffers must not be empty")

    if n_ir_buffer_length != BUFFER_SIZE:
        raise ValueError(
            "MAXREFDES117 expects exactly {} samples (25 Hz x 4 s)".format(BUFFER_SIZE)
        )

    # Local equivalents of static an_x[] and an_y[] from the C header.
    an_x = [0] * BUFFER_SIZE  # IR / working buffer
    an_y = [0] * BUFFER_SIZE  # RED / working buffer

    # -----------------------------------------------------------------------
    # Variables matching the reference implementation
    # -----------------------------------------------------------------------
    un_ir_mean = 0
    n_i_ratio_count = 0
    n_exact_ir_valley_locs_count = 0
    n_middle_idx = 0
    n_th1 = 0
    n_npks = 0
    n_peak_interval_sum = 0
    n_y_ac = 0
    n_x_ac = 0
    n_spo2_calc = 0
    n_y_dc_max = 0
    n_x_dc_max = 0
    n_y_dc_max_idx = 0
    n_x_dc_max_idx = 0
    n_ratio_average = 0
    n_nume = 0
    n_denom = 0

    an_ir_valley_locs = [0] * 15
    an_ratio = [0] * 5

    # -----------------------------------------------------------------------
    # Calculate IR DC mean
    # -----------------------------------------------------------------------
    for k in range(n_ir_buffer_length):
        un_ir_mean += int(ir_buffer[k])

    un_ir_mean //= n_ir_buffer_length

    # -----------------------------------------------------------------------
    # Remove DC and invert signal
    # -----------------------------------------------------------------------
    for k in range(n_ir_buffer_length):
        an_x[k] = -1 * (int(ir_buffer[k]) - un_ir_mean)

    # -----------------------------------------------------------------------
    # 4-point moving average -- exactly as reference code
    # -----------------------------------------------------------------------
    for k in range(BUFFER_SIZE - MA4_SIZE):
        an_x[k] = (
            an_x[k]
            + an_x[k + 1]
            + an_x[k + 2]
            + an_x[k + 3]
        ) // 4

    # -----------------------------------------------------------------------
    # Calculate threshold
    # -----------------------------------------------------------------------
    # Reference code uses BUFFER_SIZE rather than n_ir_buffer_length here.
    # Its normal intended use is exactly BUFFER_SIZE == n_ir_buffer_length.
    for k in range(BUFFER_SIZE):
        n_th1 += an_x[k]

    n_th1 //= BUFFER_SIZE

    if n_th1 < 30:
        n_th1 = 30
    if n_th1 > 60:
        n_th1 = 60

    # -----------------------------------------------------------------------
    # Detect IR valleys
    # -----------------------------------------------------------------------
    n_npks = maxim_find_peaks(
        an_ir_valley_locs,
        an_x[:n_ir_buffer_length],
        n_th1,
        4,
        15,
    )

    # -----------------------------------------------------------------------
    # Calculate heart rate from peak intervals
    # -----------------------------------------------------------------------
    if n_npks >= 2:
        for k in range(1, n_npks):
            n_peak_interval_sum += (
                an_ir_valley_locs[k] - an_ir_valley_locs[k - 1]
            )

        n_peak_interval_sum //= (n_npks - 1)

        heart_rate = int((FREQ_S * 60) / n_peak_interval_sum)
        heart_rate_valid = 1
    else:
        heart_rate = HR_INVALID
        heart_rate_valid = 0

    # -----------------------------------------------------------------------
    # Reload raw RED and IR values for SpO2 calculation
    # -----------------------------------------------------------------------
    for k in range(n_ir_buffer_length):
        an_x[k] = int(ir_buffer[k])
        an_y[k] = int(red_buffer[k])

    # Exact valley locations found above
    n_exact_ir_valley_locs_count = n_npks

    n_ratio_average = 0
    n_i_ratio_count = 0

    for k in range(5):
        an_ratio[k] = 0

    # -----------------------------------------------------------------------
    # Validate valley locations
    # -----------------------------------------------------------------------
    for k in range(n_exact_ir_valley_locs_count):
        if an_ir_valley_locs[k] > BUFFER_SIZE:
            return SPO2_INVALID, 0, heart_rate, heart_rate_valid

    # -----------------------------------------------------------------------
    # Calculate AC/DC ratio for each heartbeat interval
    # -----------------------------------------------------------------------
    for k in range(n_exact_ir_valley_locs_count - 1):
        n_y_dc_max = -16777216
        n_x_dc_max = -16777216

        if (
            an_ir_valley_locs[k + 1] - an_ir_valley_locs[k]
        ) > 3:
            for i in range(
                an_ir_valley_locs[k],
                an_ir_valley_locs[k + 1],
            ):
                if an_x[i] > n_x_dc_max:
                    n_x_dc_max = an_x[i]
                    n_x_dc_max_idx = i

                if an_y[i] > n_y_dc_max:
                    n_y_dc_max = an_y[i]
                    n_y_dc_max_idx = i

            # RED AC component after removing linear DC baseline
            n_y_ac = (
                (an_y[an_ir_valley_locs[k + 1]] - an_y[an_ir_valley_locs[k]])
                * (n_y_dc_max_idx - an_ir_valley_locs[k])
            )
            n_y_ac = an_y[an_ir_valley_locs[k]] + (
                n_y_ac
                // (an_ir_valley_locs[k + 1] - an_ir_valley_locs[k])
            )
            n_y_ac = an_y[n_y_dc_max_idx] - n_y_ac

            # IR AC component after removing linear DC baseline
            n_x_ac = (
                (an_x[an_ir_valley_locs[k + 1]] - an_x[an_ir_valley_locs[k]])
                * (n_x_dc_max_idx - an_ir_valley_locs[k])
            )
            n_x_ac = an_x[an_ir_valley_locs[k]] + (
                n_x_ac
                // (an_ir_valley_locs[k + 1] - an_ir_valley_locs[k])
            )

            # IMPORTANT: this is kept exactly as the Maxim reference code,
            # including its use of n_y_dc_max_idx here.
            n_x_ac = an_x[n_y_dc_max_idx] - n_x_ac

            # Preserve fixed-point scaling exactly as reference implementation.
            n_nume = (n_y_ac * n_x_dc_max) >> 7
            n_denom = (n_x_ac * n_y_dc_max) >> 7

            if n_denom > 0 and n_i_ratio_count < 5 and n_nume != 0:
                an_ratio[n_i_ratio_count] = (
                    (n_nume * 100) // n_denom
                )
                n_i_ratio_count += 1

    # -----------------------------------------------------------------------
    # Median of beat-to-beat ratios
    # -----------------------------------------------------------------------
    maxim_sort_ascend(an_ratio, n_i_ratio_count)
    n_middle_idx = n_i_ratio_count // 2

    if n_middle_idx > 1:
        n_ratio_average = (
            an_ratio[n_middle_idx - 1] + an_ratio[n_middle_idx]
        ) // 2
    else:
        n_ratio_average = an_ratio[n_middle_idx]

    # -----------------------------------------------------------------------
    # Lookup-table SpO2 estimation
    # -----------------------------------------------------------------------
    if 2 < n_ratio_average < 184:
        # C uses uch_spo2_table[n_ratio_average]. Python tuple is zero-based
        # and represents the same 184-element C table, so index is unchanged.
        n_spo2_calc = SPO2_TABLE[n_ratio_average]
        spo2 = n_spo2_calc
        spo2_valid = 1
    else:
        spo2 = SPO2_INVALID
        spo2_valid = 0

    return spo2, spo2_valid, heart_rate, heart_rate_valid


# Friendly alias for project code.
def calculate(ir_buffer, red_buffer):
    """Short alias for maxim_heart_rate_and_oxygen_saturation()."""
    return maxim_heart_rate_and_oxygen_saturation(ir_buffer, red_buffer)


__all__ = [
    "FREQ_S",
    "BUFFER_SIZE",
    "SPO2_INVALID",
    "HR_INVALID",
    "maxim_heart_rate_and_oxygen_saturation",
    "calculate",
]
