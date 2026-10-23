"""Computation cost of every controller in firmware/App/controllers.c.

1. Host timing: builds tests/bench_ctrl.c with gcc -O2 (same flags as the
   C-vs-Python test) and times ctrl_update and ctrl_configure per kind, with the
   tuned parameters of the sim/results runs. Relative only.
2. Cortex-M7 code size of each inference routine, from the firmware build
   (arm-none-eabi-nm on firmware/build/controllers.o, through WSL).

    python tests/bench_ctrl_cost.py       -> sim/results/ctrl_cost.md
"""
import csv
import io
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "bench"))
from protocol import CTRL_IDS  # noqa: E402

BUILD = os.path.join(ROOT, "tests", "build")
RES = os.path.join(ROOT, "sim", "results")
SOURCES = {   # config -> tuned file it comes from
    "PI+FF": "wide_os_deadband", "Fuzzy+FF": "wide_os_deadband", "HAC+FF": "wide_os_deadband",
    "Fuzzypure+FF": "pure", "HACpure+FF": "pure",
    "FuzzypurePI+FF": "pure_pi", "HACpurePI+FF": "pure_pi",
    "FuzzypurePI15+FF": "pure_pi15", "HACpurePI15+FF": "pure_pi15",
    "HACpurePI4H+FF": "pure_pi4h", "FuzzypurePI4H+FF": "pure_pi4h_fc",
}


def cases():
    out = [("Vendor", 0, [])]
    for key, d in SOURCES.items():
        with open(os.path.join(RES, d, "tuned_params.json"), encoding="utf-8") as f:
            p = json.load(f)["controllers"][key]["params"]
        out.append((key, CTRL_IDS[key.replace("+FF", "")], p))
    return out


def host_timing(cs):
    os.makedirs(BUILD, exist_ok=True)
    with open(os.path.join(BUILD, "bench_params.h"), "w", encoding="utf-8") as f:
        f.write(f"#define N_CASES {len(cs)}\n")
        f.write("static const char *NAMES[] = {" + ", ".join(f'"{n}"' for n, _, _ in cs) + "};\n")
        f.write("static const int KINDS[] = {" + ", ".join(str(k) for _, k, _ in cs) + "};\n")
        f.write("static const int NPAR[] = {" + ", ".join(str(len(p)) for _, _, p in cs) + "};\n")
        rows = ["{" + ", ".join(f"{float(v):.9e}f" for v in (p or [0.0])) + "}" for _, _, p in cs]
        f.write("static const float PARAMS[][CTRL_MAX_PARAMS] = {" + ", ".join(rows) + "};\n")
    exe = os.path.join(BUILD, "bench_ctrl.exe")
    subprocess.run(["gcc", "-O2", "-ffp-contract=off", "-I", os.path.join(ROOT, "firmware", "App"), "-I", BUILD,
                    os.path.join(ROOT, "tests", "bench_ctrl.c"), os.path.join(ROOT, "firmware", "App", "controllers.c"),
                    "-o", exe, "-lm"], check=True)
    out = subprocess.run([exe], check=False, capture_output=True, text=True).stdout
    return {r["name"]: r for r in csv.DictReader(io.StringIO(out))}


def m7_sizes():
    """Byte size of each static routine in the Cortex-M7 object (empty if WSL is missing)."""
    obj = "/mnt/" + ROOT[0].lower() + ROOT[2:].replace("\\", "/") + "/firmware/build/controllers.o"
    try:
        out = subprocess.run(["wsl", "-e", "arm-none-eabi-nm", "--size-sort", "-S", obj],
                             capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return {}
    sizes = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 4:
            sizes[parts[3]] = int(parts[1], 16)
    return sizes


def main():
    cs = cases()
    t = host_timing(cs)
    ref = float(t["PI+FF"]["ns_per_update"])
    lines = ["# Chi phí tính của các bộ điều khiển", "",
             "Đo trên máy chủ (gcc -O2, bản C của firmware), thời gian tốt nhất trong 5 lượt × 400 000 lần "
             "cập nhật, tham số đã tune. Chỉ so tương đối; số trên STM32 lấy từ trường `cycles` (DWT) khi chạy E3.", "",
             "| Bộ | CTRL | ns mỗi lần cập nhật | so với PI | ns cấu hình (một lần) |",
             "|---|---|---|---|---|"]
    for name, kind, _ in cs:
        r = t[name]
        ns = float(r["ns_per_update"])
        lines.append(f"| {name} | {kind} | {ns:.1f} | {ns / ref:.1f}× | {float(r['ns_configure']):.0f} |")
    sizes = m7_sizes()
    if sizes:
        lines += ["", "Kích thước mã Cortex-M7 (firmware/build/controllers.o, byte):", "",
                  "| Hàm | Byte |", "|---|---|"]
        for fn in ("mamdani", "bilinear", "hac_infer", "fuzzy_infer", "tri_memberships", "segment",
                   "hedge_node", "hedge4_node", "output_mfs", "ctrl_update", "ctrl_configure"):
            if fn in sizes:
                lines.append(f"| `{fn}` | {sizes[fn]} |")
    lines += ["", "Bộ nhớ: mọi loại dùng chung một `ctrl_t` "
              "(mảng NL_MAX = 15 nhãn; bảng hàm liên thuộc ra của FC 15 × 201 float = 12 KB)."]
    path = os.path.join(RES, "ctrl_cost.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
