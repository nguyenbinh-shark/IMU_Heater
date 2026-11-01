"""Reject hardware work before reconnect time, after source drift or failed pilot."""
import datetime as dt
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bench'))
import hac_direct_parameter_pilot as pilot


class EntryGuards(unittest.TestCase):
    def exercise(self, not_before, manifest=None, stage='pilot', state=None):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            (out/'protocol.json').write_text(json.dumps({'not_before':not_before}))
            (out/'source_hashes.json').write_text(json.dumps(manifest or {}))
            (out/'state.json').write_text(json.dumps(state or {}))
            args=SimpleNamespace(out=out,stop_at='2099-01-01T00:00:00+07:00',stage=stage)
            with patch.object(pilot,'assert_port_available') as hardware:
                with self.assertRaises(RuntimeError) as error:
                    pilot.execute(args)
                hardware.assert_not_called()
            return str(error.exception)

    def test_no_hardware_before_user_reconnect_time(self):
        future=(dt.datetime.now().astimezone()+dt.timedelta(days=1)).isoformat()
        self.assertIn('deferred',self.exercise(future))

    def test_modified_frozen_input_refused_before_hardware(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'candidate.json'
            source.write_text('original')
            sha=pilot.digest(source)
            source.write_text('changed')
            self.assertIn('mismatch',self.exercise('2020-01-01T00:00:00+07:00',{str(source):sha}))

    def test_independent_validation_requires_successful_pilot(self):
        for state in [{'status':'ready_offline'}, {'status':'pilot_complete','pilot_gate_passed':False}]:
            self.assertIn('successful pilot',self.exercise('2020-01-01T00:00:00+07:00',stage='validation',state=state))


if __name__=='__main__':unittest.main()
