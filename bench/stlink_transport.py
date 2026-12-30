"""UART protocol over SWD, for a board without a USB-UART adapter.

Commands go into the firmware's RX line queue (stlink_smoke.Link.command). The
lines the firmware queues for USART1 are read back from its TX ring buffer
(firmware/App/link.c: tx_buf, tx_head), so rig.Rig sees the same G/C/I/E stream,
acks included, as on the serial port. Nothing halts the core.

The ring holds 4096 bytes, about 1 s of telemetry at 50 Hz; polling every
0.1 s keeps well ahead of it. A pause between polls longer than that loses
lines without trace in the ring itself, so the transport keeps the longest
pause in `max_poll_gap_s`; the G line timestamps show any gap as well.
"""
import queue
import socket
import subprocess
import threading
import time

from elftools.elf.elffile import ELFFile

from stlink_smoke import OCD, ROOT, Link, layout

ELF = ROOT / 'firmware/build/imu_heater_rig.elf'
TX_SIZE = 4096          # firmware/App/link.c
POLL_S = 0.1
RECOVER_AFTER = 3       # failed polls in a row before the transport restarts its debug link


def start_openocd(log_path, port=16666):
    """OpenOCD on the ST-Link with a TCL server on 127.0.0.1:port; returns (proc, socket)."""
    log = open(log_path, 'w')
    proc = subprocess.Popen([
        str(OCD / 'bin/openocd.exe'), '-s', str(OCD / 'scripts'),
        '-f', 'interface/stlink.cfg', '-f', 'target/stm32h7x.cfg',
        '-c', 'adapter speed 1000', '-c', 'bindto 127.0.0.1',
        '-c', 'debug_level 1',
        '-c', f'tcl_port {port}', '-c', 'telnet_port disabled',
        '-c', 'gdb_port disabled', '-c', 'init'],
        stdout=log, stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    for _ in range(50):
        if proc.poll() is not None:
            log.close()
            raise RuntimeError('OpenOCD exited: ' + open(log_path).read()[-400:])
        try:
            return proc, socket.create_connection(('127.0.0.1', port), timeout=5)
        except OSError:
            time.sleep(.1)
    proc.terminate()
    raise RuntimeError('OpenOCD did not start')


def verify_flash(link, elf_path=ELF):
    """Refuse to touch RAM unless the flash holds this ELF (same check as stlink_smoke)."""
    with open(elf_path, 'rb') as f:
        elf = ELFFile(f)
        for section in elf.iter_sections():
            if not section['sh_flags'] & 2 or section['sh_type'] == 'SHT_NOBITS' or not section['sh_size']:
                continue
            seg = next(s for s in elf.iter_segments()
                       if s['p_type'] == 'PT_LOAD' and s.section_in_segment(section))
            addr = seg['p_paddr'] + section['sh_offset'] - seg['p_offset']
            if not 0x08000000 <= addr < 0x08100000:
                continue
            expected = section.data()
            for offset in range(0, len(expected), 1024):
                chunk = expected[offset:offset + 1024]
                if bytes(link.read(addr + offset, len(chunk))) != chunk:
                    raise RuntimeError(f'Flash differs from {elf_path.name} at section {section.name}; '
                                       'flash the matching firmware first')


class RingReader:
    """Turns successive reads of the firmware TX ring into complete lines."""

    def __init__(self, read_head, read_bytes, size=TX_SIZE):
        self.read_head, self.read_bytes, self.size = read_head, read_bytes, size
        self.pos = read_head()      # start at the current end: older bytes may be half-overwritten
        self.partial = b''
        self.synced = False         # drop the first fragment, it may start mid-line

    def poll(self):
        head = self.read_head()
        n = (head - self.pos) % self.size
        if not n:
            return []
        if self.pos + n <= self.size:
            data = self.read_bytes(self.pos, n)
        else:
            first = self.size - self.pos
            data = self.read_bytes(self.pos, first) + self.read_bytes(0, n - first)
        self.pos = head
        lines = (self.partial + data).split(b'\n')
        self.partial = lines.pop()
        if not self.synced and lines:
            lines.pop(0)
            self.synced = True
        return [ln.decode('ascii', 'replace').rstrip('\r') + '\n' for ln in lines]


class SwdTransport:
    """rig.Rig transport (readline / write / close) from a RingReader and a
    function that queues one command line on the board. One lock serialises
    both, since they share the debug link."""

    def __init__(self, ring, send_line, poll_s=POLL_S):
        self.ring, self.send_line = ring, send_line
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._lines = queue.Queue()
        self._poll_s = poll_s
        self.max_poll_gap_s = 0.0
        self.recoveries = 0
        threading.Thread(target=self._poller, daemon=True).start()

    def recover(self):
        """Re-establish the debug link after repeated failed polls. Nothing to do here."""

    def _poller(self):
        last, fails = time.monotonic(), 0
        while not self._stop.is_set():
            try:
                with self._lock:
                    lines = self.ring.poll()
                fails = 0
            except Exception as exc:
                fails += 1
                self._lines.put(f'E,HOST_SWD,{exc!r}\n')
                if fails >= RECOVER_AFTER:
                    try:
                        with self._lock:
                            self.recover()
                        self.recoveries += 1
                        self._lines.put(f'E,HOST_SWD,link restarted ({self.recoveries})\n')
                        fails = 0
                    except Exception as rexc:
                        self._lines.put(f'E,HOST_SWD,restart failed {rexc!r}\n')
                time.sleep(1.0)
                continue
            now = time.monotonic()
            self.max_poll_gap_s = max(self.max_poll_gap_s, now - last)
            last = now
            for ln in lines:
                self._lines.put(ln)
            self._stop.wait(self._poll_s)

    def readline(self):
        try:
            return self._lines.get(timeout=0.2)
        except queue.Empty:
            return None

    def write(self, text):
        for line in text.splitlines():
            if not line.strip():
                continue
            for attempt in range(40):
                try:
                    with self._lock:
                        self.send_line(line.strip())
                    break
                except RuntimeError as exc:
                    if 'queue is full' not in str(exc) or attempt == 39:
                        raise
                    time.sleep(0.025)

    def close(self):
        self._stop.set()
        time.sleep(0.2)


class StlinkTransport(SwdTransport):
    """SwdTransport on the board through OpenOCD and the ST-Link."""

    def __init__(self, log_path, elf_path=ELF, poll_s=POLL_S):
        self.symbols, self.fields = layout(elf_path)
        self.log_path = log_path
        self.proc, self.sock = start_openocd(log_path)
        self.link = Link(self.sock, self.symbols, self.fields)
        try:
            verify_flash(self.link, elf_path)
        except Exception:
            self._shutdown()
            raise
        self._dropped0 = self.link.read(self.symbols['tx_dropped'], 1, 32)[0]
        super().__init__(self._ring(), lambda line: self.link.command(line), poll_s)

    def _ring(self):
        s = self.symbols
        return RingReader(
            lambda: self.link.read(s['tx_head'], 1, 32)[0],
            lambda pos, n: bytes(self.link.read(s['tx_buf'] + pos, n)))

    def recover(self):
        """New OpenOCD and ring reader. On 23/10 the adapter lost the target mid-run
        ("jtag status contains invalid mode value") and OpenOCD never reconnected
        by itself. The firmware keeps running, so the ring restarts at its current
        head; lines queued meanwhile are lost (the board will have dropped to IDLE
        on the link timeout if this took over 5 s)."""
        try:
            self._shutdown()
        except Exception:
            pass
        self.proc, self.sock = start_openocd(f'{self.log_path}.restart{self.recoveries + 1}')
        self.link = Link(self.sock, self.symbols, self.fields)
        self.ring = self._ring()

    def tx_dropped(self):
        """Bytes the firmware dropped because its TX ring was full (should stay 0)."""
        with self._lock:
            return self.link.read(self.link.symbols['tx_dropped'], 1, 32)[0] - self._dropped0

    def close(self):
        super().close()
        self._shutdown()

    def _shutdown(self):
        try:
            self.sock.close()
        finally:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()

