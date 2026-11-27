"""Kiem tra UART that sau khi nap firmware; --self-test doi chieu 25 vector NIST."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import sys
import time
import serial
from serial.tools import list_ports

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'apps/thai_bridge'))
from protocol import encode, expect, message, pack_bytes, parse, unpack_bytes


def exchange(port, request, timeout=15):
    raw = encode(request) + b'\n'
    if port.write(raw) != len(raw):
        raise RuntimeError('UART ghi chua du goi')
    deadline = time.monotonic() + timeout
    data = bytearray()
    while time.monotonic() < deadline:
        byte = port.read(1)
        if byte == b'\n':
            result = parse(bytes(data))
            if result.get('type') == 'error':
                raise RuntimeError('STM32 bao loi: ' + str(result.get('code', 'ERROR')))
            return result
        data.extend(byte)
        if len(data) >= 4096:
            raise RuntimeError('Phan hoi UART qua dai')
    raise TimeoutError('Khong nhan duoc phan hoi. Kiem tra COM, TX/RX, GND, nguon va reset board.')


def run(port_name, self_test, pipeline=False):
    # Tai DLL truoc khi mo UART de bao thieu dependency ngay.
    kem = None
    if pipeline:
        from backends import NativeKem
        kem = NativeKem()
    started = datetime.now(timezone.utc)
    port_info = next((p for p in list_ports.comports() if p.device == port_name), None)
    sid = secrets.token_hex(16)
    with serial.Serial(port_name, baudrate=115200, timeout=0.1, write_timeout=2) as port:
        port.reset_input_buffer()
        info = exchange(port, message('ping', sid))
        expect(info, 'pong', sid)
        print('UART PING PASS:', info['board'], '| clock_hz=', info['clock_hz'], '| entropy=', info['entropy'])
        counts = 0
        pipeline_counts = 0
        if self_test:
            # Seed NIST chi dung kiem thu, khong dung thiet lap khoa thuc te.
            folder = ROOT / 'tests/acvp/ML-KEM-encapDecap-FIPS203'
            prompt = json.loads((folder / 'prompt.json').read_text())
            expected = json.loads((folder / 'expectedResults.json').read_text())
            answers = {(g['tgId'], t['tcId']): t for g in expected['testGroups'] for t in g['tests']}
            for group in prompt['testGroups']:
                if group['parameterSet'] != 'ML-KEM-768' or group['function'] != 'encapsulation':
                    continue
                for case in group['tests']:
                    sid = secrets.token_hex(16)
                    request = message('encaps_request', sid, ek=pack_bytes(bytes.fromhex(case['ek'])),
                                      m=pack_bytes(bytes.fromhex(case['m'])))
                    result = exchange(port, request)
                    expect(result, 'encaps_result', sid)
                    answer = answers[group['tgId'], case['tcId']]
                    if (unpack_bytes(result, 'ct', 1088) != bytes.fromhex(answer['c']) or
                            unpack_bytes(result, 'ss', 32) != bytes.fromhex(answer['k'])):
                        raise RuntimeError(f'ACVP tcId={case["tcId"]} FAIL')
                    counts += 1
                    print(f'ACVP Encaps {counts}/25 PASS')
            if counts != 25:
                raise RuntimeError('Khong tim du 25 vector Encaps')
        if pipeline:
            for index in range(8):
                # PC KeyGen/Decaps; chi Encaps duoc gui xuong thiet bi qua UART.
                pk, sk = kem.keygen()
                sid = secrets.token_hex(16)
                request = message('encaps_request', sid, ek=pack_bytes(pk),
                                  m=pack_bytes(secrets.token_bytes(32)))
                result = exchange(port, request)
                expect(result, 'encaps_result', sid)
                ct, ss = unpack_bytes(result, 'ct', 1088), unpack_bytes(result, 'ss', 32)
                recovered = kem.decaps(ct, sk)
                if not secrets.compare_digest(ss, recovered):
                    raise RuntimeError(f'PIPELINE {index + 1}/8 FAIL: khoa chung khong khop')
                pipeline_counts += 1
                print(f'PIPELINE PC KeyGen -> UART Encaps -> PC Decaps {pipeline_counts}/8 PASS')
        sid = secrets.token_hex(16)
        info = exchange(port, message('ping', sid))
        expect(info, 'pong', sid)
        report = {'source': 'Serial responses verified by probe.py; hardware identity not independently verified',
                  'started_utc': started.isoformat(),
                  'finished_utc': datetime.now(timezone.utc).isoformat(), 'port': port_name,
                  'port_description': port_info.description if port_info else None,
                  'usb_vid': port_info.vid if port_info else None,
                  'usb_pid': port_info.pid if port_info else None,
                  'board_reported': info['board'], 'clock_hz': info['clock_hz'],
                  'entropy': info['entropy'], 'acvp_encaps_passed': counts,
                  'pipeline_passed': pipeline_counts,
                  'pipeline_roles': 'KeyGen/Decaps PC; Encaps UART device' if pipeline else None,
                  'arena_peak_bytes': info['arena_peak'], 'status': 'PASS'}
        # Moi lan chay co ten rieng; khong ghi de ket qua cu hoac log 25 vector bang ping.
        # COM ao cung co the tra loi: khong tu khang dinh cong nay la board vat ly.
        safe_port = ''.join(c if c.isalnum() else '_' for c in port_name)
        stamp = started.strftime('%Y%m%dT%H%M%S_%fZ')
        output = ROOT / 'build_artifacts/stm32_bridge' / f'uart_{safe_port}_{stamp}.json'
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print('Saved:', output)
        return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', help='Vi du COM17; khong tu chon cong UART cua EBAZ4205')
    parser.add_argument('--list', action='store_true', help='Liet ke cong COM, khong mo cong')
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--pipeline', action='store_true', help='8 luot KeyGen PC -> Encaps UART -> Decaps PC')
    args = parser.parse_args()
    if args.list:
        for port in list_ports.comports(): print(port.device, port.description)
    elif args.port:
        try: run(args.port, args.self_test, args.pipeline)
        except (OSError, RuntimeError, TimeoutError, ValueError) as error:
            parser.exit(1, str(error) + '\n')
    else: parser.error('Can --port COMx hoac --list')
