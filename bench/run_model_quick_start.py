"""Small-duty model check without the long passive-rest gate, by operator request."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import sys

import run_plan
import stlink_transport

ROOT = Path(__file__).resolve().parents[1]


def main():
    out = Path(sys.argv[1]).resolve()
    elf = ROOT / 'firmware/build_20261104/imu_heater_rig.elf'
    plan = out / 'plan.json'
    state = dict(pid=__import__('os').getpid(), status='starting',
                 firmware_sha256=hashlib.sha256(elf.read_bytes()).hexdigest(),
                 long_rest_waived_by_user=True, formal_stable_baseline=False)

    def save(**values):
        state.update(values)
        state['updated_at'] = dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).isoformat()
        tmp = out / 'state.tmp'
        tmp.write_text(json.dumps(state, indent=2))
        tmp.replace(out / 'state.json')

    original = stlink_transport.StlinkTransport

    class ExplicitElfTransport(original):
        def __init__(self, log_path):
            super().__init__(log_path, elf_path=elf)

    stlink_transport.StlinkTransport = ExplicitElfTransport
    run_plan.ELF = str(elf)
    deadline = dt.datetime.now(dt.timezone(dt.timedelta(hours=7))) + dt.timedelta(minutes=50)
    sys.argv = ['run_plan', str(plan), '--stlink', '--yes', '--out', str(out),
                '--stop-at', deadline.isoformat()]
    save(status='running', stop_at=deadline.isoformat())
    try:
        run_plan.main()
        sessions = list(out.glob('*_E1_quick_start_model_check'))
        if len(sessions) != 1:
            raise RuntimeError('expected one measurement session')
        session = sessions[0]
        metas = list(session.glob('*/meta.json'))
        shutdowns = sorted(session.glob('shutdown_*.json'))
        if len(metas) != 1 or json.loads(metas[0].read_text())['status'] != 'ok':
            raise RuntimeError('measurement did not complete normally')
        if not shutdowns or not json.loads(shutdowns[-1].read_text()).get('verified_off'):
            raise RuntimeError('final off not verified')
        # Model diagnostics only: bypassed equilibrium gate remains recorded.
        from validate_hac_model import score
        result = score(out / 'frozen_model.json', metas[0].parent)
        result['formal_validation'] = False
        result['reason'] = 'Long passive equilibrium gate waived by user; initial board equilibrium is unverified.'
        (out / 'model_diagnostics.json').write_text(json.dumps(result, indent=2))
        save(status='measurement_complete_pending_quality_review', verified_off=True,
             session=str(session), model_diagnostics=result)
    except BaseException as exc:
        save(status='failed', error=repr(exc))
        raise


if __name__ == '__main__':
    main()
