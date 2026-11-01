"""A campaign must reject truncated logs, wrong controller parameters and faults."""
import csv
import json
import socket
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'bench'))
from hac_parameter_campaign import assert_port_available,summarize
from protocol import C_FIELDS,G_FIELDS


class QualityTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.session=Path(self.temp.name)
        self.run=self.session/'00_HAC_candidate_r0';self.run.mkdir()
        self.vector=[.5]*9
        configured={'id':'HAC_candidate','mode':'CTRL','ctrl':'HACpurePI4H',
                    'params':self.vector,'duration_s':900,'sp':40}
        (self.session/'session.json').write_text(json.dumps({'plan':{'runs':[configured]}}))
        self.meta={'run':configured,'status':'ok','params':self.vector,'controller':'HACpurePI4H',
                   'precondition_met':True,'device_t0_s':0,'device_t1_s':901}
        (self.run/'meta.json').write_text(json.dumps(self.meta))
        self.crows=[];self.grows=[]
        for k in range(704):
            ms=k*1280
            self.crows.append([str(k),ms,k,136,0,3,10,0,40000,140000,70,24000,800])
            self.grows.append([str(k),ms,0,0,0,20,136,24000,33000,70,0,3,0])
        self.write('C.csv',['host_t']+C_FIELDS,self.crows)
        self.write('G.csv',['host_t']+G_FIELDS,self.grows)
        command='CTRL 10 '+' '.join(f'{p:.6f}' for p in self.vector)
        self.write('events.csv',['host_t','t_ms','dir','text'],[['0',0,'>',command],['0',0,'I','OK,CTRL,10']])

    def write(self,name,header,rows):
        with (self.run/name).open('w',newline='') as stream:
            writer=csv.writer(stream);writer.writerow(header);writer.writerows(rows)

    def test_complete_matching_run_is_accepted(self):
        metrics,excluded=summarize(self.session)
        self.assertEqual(len(metrics),1)
        self.assertEqual(excluded,[])
        self.assertEqual(metrics.iloc[0].ss_rms_K,0)

    def test_truncated_tail_rejected_even_with_ok_status_and_small_gaps(self):
        self.write('C.csv',['host_t']+C_FIELDS,self.crows[:500])
        with self.assertRaisesRegex(RuntimeError,'missing'):summarize(self.session)

    def test_missing_start_rejected(self):
        self.write('C.csv',['host_t']+C_FIELDS,self.crows[10:])
        with self.assertRaisesRegex(RuntimeError,'missing'):summarize(self.session)

    def test_reported_duration_too_short_rejected(self):
        self.meta['device_t1_s']=600
        (self.run/'meta.json').write_text(json.dumps(self.meta))
        with self.assertRaisesRegex(RuntimeError,'missing'):summarize(self.session)

    def test_changed_parameter_rejected(self):
        self.meta['params']=[.4]+[.5]*8
        (self.run/'meta.json').write_text(json.dumps(self.meta))
        with self.assertRaisesRegex(RuntimeError,'parameters differ'):summarize(self.session)

    def test_wrong_board_controller_rejected(self):
        self.crows[10][6]=11
        self.write('C.csv',['host_t']+C_FIELDS,self.crows)
        with self.assertRaisesRegex(RuntimeError,'controller ID'):summarize(self.session)

    def test_unexpected_fault_rejected(self):
        self.grows[10][-1]=2
        self.write('G.csv',['host_t']+G_FIELDS,self.grows)
        with self.assertRaisesRegex(RuntimeError,'fault observed'):summarize(self.session)


class PortOwnershipTests(unittest.TestCase):
    def test_unused_port_is_available(self):
        assert_port_available(0)

    def test_existing_listener_is_rejected(self):
        with socket.socket() as owner:
            owner.bind(('127.0.0.1',0))
            owner.listen()
            with self.assertRaisesRegex(RuntimeError,'unavailable'):
                assert_port_available(owner.getsockname()[1])

    def test_bound_port_is_rejected_and_released_port_is_available(self):
        with socket.socket() as owner:
            owner.bind(('127.0.0.1',0))
            port=owner.getsockname()[1]
            with self.assertRaisesRegex(RuntimeError,'unavailable'):
                assert_port_available(port)
        assert_port_available(port)


if __name__=='__main__':unittest.main()
