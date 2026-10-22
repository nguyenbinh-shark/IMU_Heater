"""Bounded PC-controlled 40 C startup experiment; does not change firmware.

Uses a model fitted to the measured 1% step. Reports measured settling only
over the finite logged window, with a minimum 30-second in-band hold.
"""
import csv
import json
import math
import socket
import subprocess
import time
from pathlib import Path

from elftools.elf.elffile import ELFFile
from stlink_smoke import Link, ROOT, OCD, layout


def run():
    model=json.loads((ROOT/'data/stlink_20261022_115648/first_order_fit.json').read_text())
    gain=model['rise_at_one_percent_steady_c']/0.01
    tau=model['tau_s']
    sp=40.0
    boost=.05
    out=ROOT/'data'/time.strftime('fast_settle_%Y%m%d_%H%M%S')
    out.mkdir(parents=True,exist_ok=False)
    symbols,fields=layout(ROOT/'firmware/build/imu_heater_rig.elf')
    rows=[]
    events=[]
    sock=None
    link=None
    with open(out/'openocd.log','w') as logfile:
        proc=subprocess.Popen([str(OCD/'bin/openocd.exe'),'-s',str(OCD/'scripts'),
            '-f','interface/stlink.cfg','-f','target/stm32h7x.cfg',
            '-c','adapter speed 1000','-c','bindto 127.0.0.1',
            '-c','tcl_port 16666','-c','telnet_port disabled','-c','gdb_port disabled','-c','init'],
            stdout=logfile,stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            for _ in range(50):
                if proc.poll() is not None:
                    raise RuntimeError((out/'openocd.log').read_text())
                try:
                    sock=socket.create_connection(('127.0.0.1',16666),timeout=2)
                    break
                except OSError:
                    time.sleep(.1)
            if sock is None:
                raise RuntimeError('No OpenOCD connection')
            candidate=Link(sock,symbols,fields)
            with open(ROOT/'firmware/build/imu_heater_rig.elf','rb') as ef:
                elf=ELFFile(ef)
                for section in elf.iter_sections():
                    if not section['sh_flags'] & 2 or section['sh_type']=='SHT_NOBITS' or not section['sh_size']:
                        continue
                    seg=next(s for s in elf.iter_segments() if s['p_type']=='PT_LOAD' and s.section_in_segment(section))
                    addr=seg['p_paddr']+section['sh_offset']-seg['p_offset']
                    if not 0x08000000<=addr<0x08100000:
                        continue
                    expected=section.data()
                    for off in range(0,len(expected),1024):
                        chunk=expected[off:off+1024]
                        if bytes(candidate.read(addr+off,len(chunk)))!=chunk:
                            raise RuntimeError('Flash does not match ELF; no commands sent')
            link=candidate
            link.command('MODE IDLE'); time.sleep(.1)
            initial=link.sample()
            print('INITIAL',json.dumps(initial),flush=True)
            if initial['mode'] or initial['duty_count'] or initial['faults'] or initial['temp_fail'] or not initial['have_temp']:
                raise RuntimeError('Initial safety checks failed')
            if not 23<=initial['vbat_v']<=25 or not 29<=initial['temp_c']<=34:
                raise RuntimeError('Need 23-25 V and a cooled board at 29-34 C')
            last_tick=initial['tick_ms']
            with open(out/'samples.csv','w',newline='') as f:
                writer=None
                def record(phase,t0=None):
                    nonlocal writer,last_tick
                    row=link.sample()
                    if row['tick_ms']<=last_tick or row['faults'] or row['temp_fail'] or not row['have_temp']:
                        raise RuntimeError('Tick/sensor/fault check failed')
                    last_tick=row['tick_ms']
                    if not 23<=row['vbat_v']<=25 or row['temp_c']>=42:
                        raise RuntimeError('Temperature/supply abort limit')
                    row={'host_time':time.time(),'elapsed_s':(row['tick_ms']-t0)/1000 if t0 is not None else -1,'phase':phase,**row}
                    if writer is None:
                        writer=csv.DictWriter(f,fieldnames=list(row));writer.writeheader()
                    writer.writerow(row);f.flush();rows.append(row)
                    return row

                baseline=[]
                for _ in range(10):
                    link.command('HB');time.sleep(.5)
                    row=record('baseline');baseline.append(row['temp_c'])
                base=sum(baseline)/len(baseline)
                if max(baseline)-min(baseline)>.5:
                    raise RuntimeError('Baseline is still changing; allow board to cool')
                rise=sp-base
                duration=-tau*math.log(1-rise/(gain*boost))
                if not 1<=duration<=4:
                    raise RuntimeError('Predicted boost outside bounded 1-4 s window')
                hold=rise/gain
                config=dict(sp_c=sp,tolerance_c=.5,baseline_c=base,boost_duty=boost,
                            boost_duration_s=duration,hold_duty=hold,model=model,
                            stop_limit_c=42,controller='timed boost then model feedforward plus slow PI on PC')
                (out/'config.json').write_text(json.dumps(config,indent=2))
                print('CONFIG',json.dumps(config),flush=True)
                link.command('MODE OPEN');time.sleep(.05)
                t0=link.sample()['tick_ms']
                link.command(f'DUTY {boost:.6f}')
                begin=time.monotonic()
                events.append({'event':'boost_command','tick_ms_before_command':t0})
                switched=False
                integral=0.0
                previous_time=begin
                last_print=-5
                while time.monotonic()-begin<90:
                    now=time.monotonic()
                    if not switched and now-begin>=duration:
                        link.command(f'DUTY {hold:.6f}')
                        events.append({'event':'hold_command','elapsed_host_s':time.monotonic()-begin})
                        switched=True
                    link.command('HB')
                    time.sleep(.10)
                    row=record('hold' if switched else 'boost',t0)
                    if row['mode']!=1 or row['duty_count']>500:
                        raise RuntimeError('Unexpected mode or PWM')
                    dt=now-previous_time;previous_time=now
                    # Delay slow feedback until the sensor has reported the boost response.
                    if switched and row['elapsed_s']>7:
                        error=sp-row['temp_c']
                        integral=max(-.003,min(.003,integral+error*dt*.00005))
                        duty=max(0,min(.015,hold+.00035*error+integral))
                        link.command(f'DUTY {duty:.6f}')
                    if row['elapsed_s']-last_print>=1:
                        print(json.dumps(row),flush=True);last_print=row['elapsed_s']
                link.command('MODE IDLE')
                events.append({'event':'stop_command','elapsed_host_s':time.monotonic()-begin})
                for _ in range(10):
                    time.sleep(.5)
                    row=record('cooldown',t0)
                    if row['mode'] or row['duty_count']:
                        raise RuntimeError('Heater did not turn off')
                active=[r for r in rows if r['phase'] in ('boost','hold')]
                first=next((r['elapsed_s'] for r in active if abs(r['temp_c']-sp)<=.5),None)
                last_out=max((i for i,r in enumerate(active) if abs(r['temp_c']-sp)>.5),default=-1)
                settled=active[last_out+1]['elapsed_s'] if last_out+1<len(active) else None
                dwell=active[-1]['elapsed_s']-settled if settled is not None else 0
                summary=dict(first_entry_s=first,settling_time_observed_s=settled,
                             in_band_dwell_s=dwell,meets_5s_for_observed_window=settled is not None and settled<=5 and dwell>=30,
                             max_temp_c=max(r['temp_c'] for r in active),min_hold_last30_c=min(r['temp_c'] for r in active if r['elapsed_s']>=60),
                             max_hold_last30_c=max(r['temp_c'] for r in active if r['elapsed_s']>=60),
                             final=row,samples=len(rows),events=events)
                (out/'summary.json').write_text(json.dumps(summary,indent=2))
                print('SUMMARY',json.dumps(summary),flush=True)
                print('SAVED',out,flush=True)
        finally:
            if link:
                try:
                    link.command('MODE IDLE');time.sleep(.2)
                    final=link.sample()
                    (out/'final_off.json').write_text(json.dumps(final,indent=2))
                    print('FINAL_OFF',json.dumps(final),flush=True)
                except Exception as e:
                    print('Off verification failed; firmware timeout remains enabled:',e,flush=True)
            if sock:sock.close()
            proc.terminate()
            try:proc.wait(timeout=5)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()


if __name__=='__main__':
    run()
