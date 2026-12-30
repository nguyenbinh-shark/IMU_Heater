"""Record passive stabilization and a fresh reference with an explicit ELF.

Never enables heating. Reuses wait_rest's live guards and final-off check.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sys

import stlink_transport
import wait_rest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--elf', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    elf = args.elf.resolve(strict=True)
    args.out.mkdir(parents=True, exist_ok=False)
    state = dict(pid=os.getpid(), elf=str(elf),
                 elf_sha256=hashlib.sha256(elf.read_bytes()).hexdigest(),
                 started_at=dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).isoformat(),
                 hardware_started=False, status='starting', heating_requested=False,
                 slope_limit_K_min=0.01, flat_window_s=1200, reference_window_s=600)

    def save(**values):
        state.update(values)
        state['updated_at'] = dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).isoformat()
        temporary = args.out / 'state.tmp'
        temporary.write_text(json.dumps(state, indent=2), encoding='utf-8')
        temporary.replace(args.out / 'state.json')

    original_transport = stlink_transport.StlinkTransport

    class ExplicitElfTransport(original_transport):
        def __init__(self, log_path):
            super().__init__(log_path, elf_path=elf)
            save(hardware_started=True)

    stlink_transport.StlinkTransport = ExplicitElfTransport
    save()
    try:
        for name, window, max_wait in [('stabilization', 1200, 10800),
                                       ('reference', 600, 1800)]:
            save(status='running', phase=name)
            sys.argv = ['wait_rest', '--stlink', '--window', str(window),
                        '--slope', '0.01', '--max-wait', str(max_wait),
                        '--log', str(args.out / (name + '.csv'))]
            try:
                wait_rest.main()
            except SystemExit as exc:
                if exc.code != 0:
                    raise RuntimeError(f'{name} did not pass: exit {exc.code}') from exc
            save(**{name + '_passed': True})
        save(status='complete', phase='done')
    except BaseException as exc:
        save(status='failed', error=repr(exc))
        raise


if __name__ == '__main__':
    main()
