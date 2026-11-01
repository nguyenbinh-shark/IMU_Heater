"""Wait for the existing E3a runner, then refresh, integrate and build the paper.

This process never connects to ST-Link, starts a hardware experiment, or evaluates
an incomplete E3a session. The existing overnight wrapper owns E3c and E1.

    python -X utf8 -u paper/generated/complete_e3a.py data/<E3a> --watch-pid <pid>

Without --watch-pid, process a session whose runner has already ended. Progress,
failures and the exact commands are retained under data/e3a_postprocess/.
"""
import argparse
import ctypes
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PAPER = HERE.parent
sys.path.insert(0, str(HERE))
from refresh_e3a import completed_blocks  # noqa: E402

RESULTS_BLOCK = r"""\subsection{E3a Hardware Comparison and Microcontroller Update Cost}
\label{sec:missingresults}
The completed E3a session contains \EthreeaValidRuns{} valid runs in \EthreeaPlannedBlocks{} randomized blocks at nominal \NumVnom~V, with four frozen non-FF configurations, fast startup disabled, and a set point of 40~$^\circ$C. The primary endpoints fixed before inspecting the comparison are RMS reading error and command activity over the final 300~s. Table~\ref{tab:e3a} reports the run-level mean and sample standard deviation; the telemetry rows are not experimental replicates. Figure~\ref{fig:e3a} shows every included run.

\input{generated/tab_e3a}
\input{generated/tab_e3a_paired}

Table~\ref{tab:e3apaired} reports configuration-minus-HAC-$\Delta u$ differences paired within blocks, with 95\,\% Student-$t$ intervals. The full run-level values, individual within-block differences, exclusion reasons, and sensitivity analysis omitting precondition failures are retained in \texttt{generated/e3a\_runs.csv} and \texttt{generated/e3a\_analysis.md}. Valid thermal outliers and precondition failures remain in the primary analysis. There are \EthreeaExcludedRuns{} excluded attempts; the original interrupted PI attempt is retained in the raw session and excluded for loss of SWD communication. The report lists any additional excluded attempts separately.

Energy uses the measured heater resistance \NumHeaterOhmMeasured~$\Omega$ and the board supply-voltage reading (session mean \EthreeaVbat~V). Independent voltage calibration remains outstanding. No fan was installed: disturbance rejection was not measured. Reduced-voltage FF/non-FF testing (E3b) also remains outstanding.

The DWT rows in Table~\ref{tab:e3a} pool all controller-update samples from the included runs of each family and give the median, maximum, and sample count. The measurement encloses \texttt{ctrl\_update()}, including its internal temperature-rate estimate and excluding \texttt{apply\_heater()}, at \NumCpuMHz~MHz. Interrupts remain enabled, so maxima may include interrupt service. Firmware is \EthreeaFirmware{}, compiled with \texttt{-O2 -mfpu=fpv5-d16 -mfloat-abi=hard}, with I-cache enabled and D-cache disabled. Membership and semantic tables are initialized once in \texttt{ctrl\_configure()} outside the measured update.

\begin{figure}[htbp]
 \centering
 \includegraphics[width=\linewidth,height=\dimexpr\textheight*3/5\relax,keepaspectratio]{fig_e3a.pdf}
 \caption{E3a board measurements for every included run, with one column per controller family: quantized temperature, a view around the set point, and normalized command $u$. The shaded band is the half-kelvin band around 40~$^\circ$C. All runs use nominal voltage, frozen non-FF settings, and disabled fast startup. No airflow disturbance was applied.}
 \label{fig:e3a}
\end{figure}

"""


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def integrate_text(source):
    """Replace only E3a/DWT placeholders; preserve E3b/E3c/E4 and other evidence."""
    if r"\input{generated/e3a_macros}" in source:
        raise ValueError("E3a already integrated; refusing to overwrite later manuscript edits")
    source = source.replace(r"\label{sec:results}",
                            "\\label{sec:results}\n\\input{generated/e3a_macros}", 1)
    old = ("Identification and startup records do not contain a randomized comparison of PI, "
           "HAC-$\\Delta u$, FC-$\\Delta u$, and basic HAC-$u$ on hardware.")
    if old not in source:
        raise ValueError("Evidence introduction changed; inspect before integration")
    source = source.replace(old, "The completed E3a session provides the randomized nominal-voltage "
                            "comparison of PI, HAC-$\\Delta u$, FC-$\\Delta u$, and basic HAC-$u$ on hardware.", 1)
    old_rows = {
        r"E3a/E3b controller comparison & \TBD{Unmeasured: repeated board temperature, energy, and command activity.}\\":
        r"E3a/E3b controller comparison & E3a: \EthreeaValidRuns{} valid runs in \EthreeaPlannedBlocks{} blocks, no fan; E3b remains \TBD{unmeasured}.\\",
        r"Microcontroller update cost & \TBD{Unmeasured: DWT cycle-count distributions.}\\":
        r"Microcontroller update cost & Pooled E3a DWT median, maximum, and sample count for each family (Table~\ref{tab:e3a}).\\",
    }
    for old_row, new_row in old_rows.items():
        if old_row not in source:
            raise ValueError("Evidence table changed; inspect before integration")
        source = source.replace(old_row, new_row, 1)
    start = source.index(r"\subsection{Outstanding Hardware and Computation Results}")
    end = source.rfind(r"\begin{figure}[htbp]")
    if end <= start or "E4 bias and heading-drift" not in source[end:]:
        raise ValueError("E3/E4 placeholder boundaries changed")
    return source[:start] + RESULTS_BLOCK + source[end:]


def update_todo(source):
    prefixes = (
        "- [ ] Run randomized repeated E3a at nominal voltage.",
        "- [ ] Measure actual C-controller updates with DWT on the stated microcontroller clock.",
    )
    lines = []
    for line in source.splitlines():
        if line.startswith(prefixes):
            line = line.replace("- [ ]", "- [x]", 1)
            if "Running since 23 October 2026:" in line:
                line = line.split("Running since 23 October 2026:")[0].rstrip()
            line += " Completed from the original E3a session; see generated/e3a_analysis.md and the E3a tables."
        elif line.startswith("- [ ] Replace E3 frames/table TBD entries"):
            line += " E3a nominal-voltage tables/figure are integrated; E3b remains outstanding."
        lines.append(line)
    return "\n".join(lines) + "\n"


def verify_provenance(session):
    saved = json.loads((session / "session.json").read_text(encoding="utf-8"))
    if saved.get("fake") or saved.get("transport") != "stlink":
        raise ValueError("Only a real ST-Link session can fill the hardware results")
    for key, path in (
        ("plan_sha256", ROOT / "bench/plans/E3a_4fam_noFF_24V.json"),
        ("tuned_sha256", ROOT / saved["plan"]["tuned_file"]),
        ("elf_sha256", ROOT / "firmware/build/imu_heater_rig.elf"),
    ):
        if digest(path) != saved["provenance"][key]:
            raise ValueError(f"Frozen input changed: {key}")


def journal(message):
    stamp = dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).strftime("%d/%m, %H:%M")
    with (ROOT / "docs/10_E3a_phan_tich_dinh_truoc.md").open("a", encoding="utf-8") as stream:
        stream.write(f"\n- {stamp}: hậu xử lý E3a: {message}\n")


def wait_for_runner(pid, session, state):
    """Wait on the original process handle, avoiding PID-reuse and SWD access."""
    if os.name != "nt":
        raise ValueError("--watch-pid is implemented for the Windows bench")
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE only
    if not handle:
        raise OSError(ctypes.get_last_error(), f"Cannot open runner PID {pid}")
    try:
        while True:
            result = kernel.WaitForSingleObject(handle, 30000)
            if result == 0:
                break
            if result != 258:  # WAIT_TIMEOUT
                raise OSError(ctypes.get_last_error(), "WaitForSingleObject failed")
            # Metadata only; temperature and control data remain unread.
            metas = []
            for path in session.glob("*/meta.json"):
                try:
                    metas.append(json.loads(path.read_text(encoding="utf-8")))
                except (json.JSONDecodeError, OSError):
                    pass  # A runner may currently be writing its metadata; retry next poll.
            state("waiting", ok_attempts=sum(m.get("status") == "ok" for m in metas), runner_pid=pid)
    finally:
        kernel.CloseHandle(handle)


def run(command, log):
    argv = [shutil.which("rtk") or "rtk", "proxy", *map(str, command)]
    print("COMMAND", subprocess.list2cmdline(argv), flush=True)
    with log.open("a", encoding="utf-8") as stream:
        stream.write("\nCOMMAND " + subprocess.list2cmdline(argv) + "\n")
        stream.flush()
        subprocess.run(argv, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, check=True)


def audit_pdf(out):
    import fitz
    with fitz.open(PAPER / "main.pdf") as document:
        matching = []
        for number, page in enumerate(document):
            text = page.get_text()
            if any(term in text for term in ("E3a board comparison", "Within-block differences", "E3a board measurements")):
                matching.append(number + 1)
                page.get_pixmap(matrix=fitz.Matrix(1.3, 1.3)).save(out / f"e3a_page_{number + 1:02d}.png")
        if len(matching) < 2:
            raise ValueError("Built PDF does not contain the E3a results tables and figure")
        (out / "pdf_audit.json").write_text(json.dumps({
            "pdf_sha256": digest(PAPER / "main.pdf"), "pages": len(document), "e3a_pages": matching,
            "rendered_pages": "e3a_page_*.png", "visual_inspection": "pending human/agent inspection",
        }, indent=2), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("session", type=Path)
    ap.add_argument("--watch-pid", type=int)
    args = ap.parse_args()
    session = args.session.resolve()
    out = ROOT / "data/e3a_postprocess"
    out.mkdir(parents=True, exist_ok=True)
    lock = out / "lock"
    # One observer can integrate the manuscript at a time.
    descriptor = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    os.write(descriptor, str(os.getpid()).encode("ascii"))
    os.close(descriptor)
    results = PAPER / "sections/06_results.tex"
    todo = PAPER / "TODO.md"
    starting_hashes = {path: digest(path) for path in (results, todo)}

    def state(status, **details):
        payload = {"status": status, "session": str(session), "pid": os.getpid(),
                   "time": dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).isoformat(), **details}
        temporary = out / "state.tmp"
        temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temporary.replace(out / "state.json")
        print(json.dumps(payload), flush=True)

    try:
        state("starting", runner_pid=args.watch_pid)
        if args.watch_pid:
            wait_for_runner(args.watch_pid, session, state)
        completed_blocks(session)  # metadata only; rejects missing/duplicate blocks before analysis
        verify_provenance(session)
        console = ROOT / "data/E3a_4fam_noFF_24V_console.log"
        tail = console.read_text(encoding="utf-8", errors="replace").rsplit("=== RESUME", 1)[-1]
        if not re.search(r"\[20/20\][\s\S]*?  -> ok", tail) or "Session:" not in tail:
            raise ValueError("Original E3a console has no clean final run/session marker")
        if any(marker in tail for marker in ("Stopping", "Traceback", "Interrupted")):
            raise ValueError("E3a console records an interrupted/stopped final segment")
        state("refreshing")
        run([sys.executable, "-X", "utf8", HERE / "refresh_e3a.py", session], out / "commands.log")
        # The refresh rejects C gaps, incomplete blocks and duplicate valid attempts.
        # Do not rewrite a manuscript that an author edited while the experiment ran.
        if any(digest(path) != expected for path, expected in starting_hashes.items()):
            raise ValueError("Manuscript changed while waiting; generated results retained for integration")
        revised = integrate_text(results.read_text(encoding="utf-8"))
        revised_todo = update_todo(todo.read_text(encoding="utf-8"))
        (out / "06_results_before.tex").write_bytes(results.read_bytes())
        (out / "TODO_before.md").write_bytes(todo.read_bytes())
        results.write_text(revised, encoding="utf-8")
        todo.write_text(revised_todo, encoding="utf-8")
        state("building")
        run([sys.executable, "-X", "utf8", PAPER / "build.py"], out / "commands.log")
        run(["git", "diff", "--check"], out / "commands.log")
        audit_pdf(out)
        journal("đủ 5 khối hợp lệ, đã refresh bảng/hình, tích hợp E3a và DWT vào "
                "paper/sections/06_results.tex và build PDF; trang kết quả đã render ở "
                "data/e3a_postprocess, chưa xác nhận kiểm tra bố cục bằng mắt. "
                "Không đổi chỉ tiêu hay cách so sánh.")
        state("built_pending_visual_review", pdf=str(PAPER / "main.pdf"))
    except Exception as exc:
        state("failed", error=repr(exc))
        journal(f"dừng tự động: {exc!r}. Giữ dữ liệu và log tại data/e3a_postprocess; "
                "không tự nối lại phần cứng và không đổi chỉ tiêu phân tích.")
        raise
    finally:
        lock.unlink()


if __name__ == "__main__":
    main()
