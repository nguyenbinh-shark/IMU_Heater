"""Live smoke test through SWD using the firmware's existing command queue.

No core halts or direct PWM writes: commands use the normal rig safety path.
Requires pyelftools and a Windows OpenOCD installation. Run without --heat first.
"""
import argparse
import csv
import json
import socket
import struct
import subprocess
import time
from pathlib import Path

from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[1]
OCD = Path.home() / '.platformio/packages/tool-openocd'


def members(typ, prefix='', base=0):
    """Offsets of struct members; nested structs as 'outer.inner' (e.g. 'boost.gain')."""
    while typ.tag in ('DW_TAG_typedef', 'DW_TAG_volatile_type', 'DW_TAG_const_type'):
        typ = typ.get_DIE_from_attribute('DW_AT_type')
    out = {}
    if typ.tag != 'DW_TAG_structure_type':
        return out
    for c in typ.iter_children():
        if c.tag == 'DW_TAG_member' and 'DW_AT_name' in c.attributes:
            name = prefix + c.attributes['DW_AT_name'].value.decode()
            offset = base + c.attributes['DW_AT_data_member_location'].value
            out[name] = offset
            out.update(members(c.get_DIE_from_attribute('DW_AT_type'), name + '.', offset))
    return out


def layout(elf_path):
    with open(elf_path, 'rb') as f:
        elf = ELFFile(f)
        symbols = {s.name: s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()}
        for cu in elf.get_dwarf_info().iter_CUs():
            for die in cu.iter_DIEs():
                if die.tag == 'DW_TAG_variable' and die.attributes.get('DW_AT_name') and die.attributes['DW_AT_name'].value == b'R':
                    return symbols, members(die.get_DIE_from_attribute('DW_AT_type'))
    raise RuntimeError('R debug layout not found')


class Link:
    def __init__(self, sock, symbols, fields):
        self.sock, self.symbols, self.fields = sock, symbols, fields

    def call(self, command):
        self.sock.sendall(command.encode() + b'\x1a')
        data = bytearray()
        while not data.endswith(b'\x1a'):
            part = self.sock.recv(65536)
            if not part:
                raise RuntimeError('OpenOCD connection closed')
            data.extend(part)
        return data[:-1].decode().strip()

    def read(self, addr, count, width=8):
        result = self.call(f'read_memory 0x{addr:x} {width} {count}')
        return [int(x, 0) for x in result.split()]

    def write(self, addr, values, width=8):
        result = self.call(f'write_memory 0x{addr:x} {width} {{{" ".join(str(v) for v in values)}}}')
        if result:
            raise RuntimeError(result)

    def command(self, line):
        w = self.read(self.symbols['rx_w'], 1, 32)[0]
        r = self.read(self.symbols['rx_r'], 1, 32)[0]
        if ((w-r) & 0xffffffff) >= 4:
            raise RuntimeError('Command queue is full')
        data = line.encode('ascii')
        if len(data) >= 128:
            raise ValueError('Command too long')
        self.write(self.symbols['rx_lines'] + (w % 4)*128, data)
        self.write(self.symbols['rx_len'] + w % 4, [len(data)])
        self.write(self.symbols['rx_w'], [(w+1) & 0xffffffff], 32)

    def sample(self):
        base = self.symbols['R']
        start = self.fields['last_cmd_ms']
        end = self.fields['next_sense'] + 4
        data = bytes(self.read(base + start, end-start))
        def value(name, fmt):
            return struct.unpack_from('<'+fmt, data, self.fields[name]-start)[0]
        mode, faults = self.read(base, 2, 32)
        return dict(tick_ms=self.read(self.symbols['uwTick'], 1, 32)[0],
                    temp_c=value('temp_raw','h')*.125+23,
                    have_temp=value('have_temp','B'), temp_fail=value('temp_fail','I'),
                    vbat_v=value('vbat','f'), mcu_c=value('mcu_temp','f'),
                    seq=value('seq','I'), mode=mode, faults=faults,
                    duty_count=self.read(0x40000440,1,32)[0])


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--heat', action='store_true')
    p.add_argument('--seconds', type=float, default=15)
    p.add_argument('--duty', type=float, default=.01)
    args = p.parse_args()
    if not 0 < args.seconds <= 180 or not 0 < args.duty <= .03:
        p.error('Require duration (0,180] seconds and duty (0,0.03]')
    symbols, fields = layout(ROOT/'firmware/build/imu_heater_rig.elf')
    out = ROOT/'data'/time.strftime('stlink_%Y%m%d_%H%M%S')
    out.mkdir(parents=True, exist_ok=False)
    (out/'layout.json').write_text(json.dumps({'symbols':{k:symbols[k] for k in ['R','rx_w','rx_r','rx_len','rx_lines','uwTick']},'fields':fields},indent=2))
    with open(out/'openocd.log','w') as logfile:
        proc = subprocess.Popen([str(OCD/'bin/openocd.exe'),'-s',str(OCD/'scripts'),
            '-f','interface/stlink.cfg','-f','target/stm32h7x.cfg',
            '-c','adapter speed 1000','-c','bindto 127.0.0.1',
            '-c','tcl_port 16666','-c','telnet_port disabled','-c','gdb_port disabled',
            '-c','init'], stdout=logfile, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        sock = None
        link = None
        try:
            for _ in range(50):
                if proc.poll() is not None:
                    raise RuntimeError((out/'openocd.log').read_text())
                try:
                    sock=socket.create_connection(('127.0.0.1',16666), timeout=2)
                    break
                except OSError:
                    time.sleep(.1)
            if sock is None:
                raise RuntimeError('OpenOCD server did not start')
            candidate = Link(sock,symbols,fields)
            # Refuse RAM writes unless the target matches the ELF used for layout.
            with open(ROOT/'firmware/build/imu_heater_rig.elf','rb') as ef:
                elf=ELFFile(ef)
                for section in elf.iter_sections():
                    if not (section['sh_flags'] & 2) or section['sh_type'] == 'SHT_NOBITS' or not section['sh_size']:
                        continue
                    segment=next(s for s in elf.iter_segments() if s['p_type']=='PT_LOAD' and s.section_in_segment(section))
                    addr=segment['p_paddr']+section['sh_offset']-segment['p_offset']
                    if not 0x08000000 <= addr < 0x08100000:
                        continue
                    # HEX leaves alignment gaps erased, so compare actual sections.
                    expected=section.data()
                    for offset in range(0,len(expected),1024):
                        chunk=expected[offset:offset+1024]
                        actual=bytes(candidate.read(addr+offset,len(chunk)))
                        if actual != chunk:
                            first=next(i for i,(a,b) in enumerate(zip(actual,chunk)) if a != b)
                            raise RuntimeError(f'Flash does not match ELF at 0x{addr+offset+first:x}: '
                                               f'target={actual[first]:02x} expected={chunk[first]:02x}; no RAM commands sent')
            link = candidate
            link.command('MODE IDLE')
            time.sleep(.2)
            initial = link.sample()
            print('INITIAL',json.dumps(initial),flush=True)
            if initial['faults'] or not initial['have_temp'] or initial['temp_fail'] or not 5 < initial['temp_c'] < 45:
                raise RuntimeError('Sensor checks failed; heater remains off')
            if initial['mode'] != 0 or initial['duty_count'] != 0:
                raise RuntimeError('IDLE/off verification failed')
            if args.heat and not 12 <= initial['vbat_v'] <= 26:
                raise RuntimeError('External VCC_IN must be between 12 and 26 V for this test')
            rows=[]
            last_tick=initial['tick_ms']
            with open(out/'samples.csv','w',newline='') as f:
                writer=None
                phases=[('baseline',10,0),('heat' if args.heat else 'idle',args.seconds,args.duty if args.heat else 0),('cooldown',20 if args.heat else 2,0)]
                for phase,duration,duty in phases:
                    link.command('MODE OPEN' if duty else 'MODE IDLE')
                    if duty:
                        link.command(f'DUTY {duty:.6f}')
                    start=time.monotonic()
                    while time.monotonic()-start < duration:
                        link.command('HB')
                        time.sleep(1)
                        row=link.sample()
                        row={'host_time':time.time(),'phase':phase,**row}
                        if writer is None:
                            writer=csv.DictWriter(f,fieldnames=list(row)); writer.writeheader()
                        writer.writerow(row); f.flush(); rows.append(row)
                        print(json.dumps(row),flush=True)
                        if row['tick_ms'] <= last_tick or row['faults'] or row['temp_fail'] or not row['have_temp']:
                            raise RuntimeError('Stopped: tick/sensor/fault check failed')
                        if row['mode'] != (1 if duty else 0) or row['duty_count'] != round(duty*10000):
                            raise RuntimeError('Stopped: commanded mode/PWM did not match')
                        last_tick=row['tick_ms']
                        if duty and (row['temp_c'] >= min(45,initial['temp_c']+8) or not 12 <= row['vbat_v'] <= 26):
                            print('Heat stopped at temperature/supply limit',flush=True)
                            break
            link.command('MODE IDLE')
            time.sleep(.2)
            final=link.sample()
            if final['mode'] or final['duty_count']:
                raise RuntimeError('Final heater-off check failed')
            (out/'summary.json').write_text(json.dumps({'initial':initial,'final':final,'heat_requested':args.heat,'duty':args.duty,'samples':len(rows),'min_temp_c':min(r['temp_c'] for r in rows),'max_temp_c':max(r['temp_c'] for r in rows)},indent=2))
            print('SAVED',out,flush=True)
        finally:
            if link:
                try:
                    link.command('MODE IDLE'); time.sleep(.2)
                    print('FINAL_OFF',json.dumps(link.sample()),flush=True)
                except Exception as e:
                    print('Off command failed; firmware link timeout is 5 seconds:',e,flush=True)
            if sock:
                sock.close()
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait()


if __name__ == '__main__':
    main()
