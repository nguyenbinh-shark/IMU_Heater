"""Line protocol shared with firmware/App/rig.c (see docs/02_giao_thuc_uart.md)."""

G_FIELDS = ["t_ms", "gx", "gy", "gz", "n", "traw", "vbat_mV", "mcu_mC",
            "duty_cnt", "fan_pm", "mode", "faults"]
C_FIELDS = ["t_ms", "seq", "traw", "trig", "mode", "ctrl", "ff", "sp_mK",
            "u_ppm", "duty_cnt", "vbat_mV", "cycles"]

MODES = {"IDLE": 0, "OPEN": 1, "EXT": 2, "CTRL": 3}
CTRL_IDS = {"Vendor": 0, "PI": 1, "Fuzzy": 2, "HAC": 3, "Fuzzypure": 4, "HACpure": 5,
            "FuzzypurePI": 6, "HACpurePI": 7, "FuzzypurePI15": 8, "HACpurePI15": 9,
            "HACpurePI4H": 10, "FuzzypurePI4H": 11}
FAULTS = {1: "IMU", 2: "OVERTEMP", 4: "SPI", 8: "STALE_TEMP", 16: "MCU_OVERTEMP"}

HEATER_ARR = 10000
GYRO_SCALE = 1e-4      # G line gyro unit: 1e-4 deg/s
BAUD = 460800
CPU_HZ = 192e6         # SYSCLK, for converting DWT cycles


def temp_c(traw):
    """BMI088 temperature register (signed 11-bit) to degC."""
    return traw * 0.125 + 23.0


def parse(line):
    """Return (kind, payload). G/C payloads are int lists in *_FIELDS order;
    I/E/S payloads are the raw comma-separated fields after the kind."""
    line = line.strip()
    if not line or "," not in line:
        return None, None
    kind, rest = line.split(",", 1)
    fields = rest.split(",")
    if kind in ("G", "C"):
        want = len(G_FIELDS) if kind == "G" else len(C_FIELDS)
        if len(fields) != want:
            return None, None
        try:
            return kind, [int(x) for x in fields]
        except ValueError:
            return None, None
    return kind, fields
