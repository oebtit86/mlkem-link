"""Build Cortex-M4 rieng; khong sua BSP/Vitis va khong tu nap board."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMON = ['-std=gnu11', '-Os', '-Wall', '-Wextra', '-Werror', '-I', str(HERE)]
PORTABLE = ['bridge.c', 'arena.c', 'kem_backend.c']


def find_compiler(explicit):
    candidates = [explicit, os.environ.get('ARM_GCC'), shutil.which('arm-none-eabi-gcc'),
                  r'F:\Xilinx\Vitis\2022.2\gnu\aarch32\nt\gcc-arm-none-eabi\bin\arm-none-eabi-gcc.exe']
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate).resolve()
    raise SystemExit('Thieu arm-none-eabi-gcc. Truyen --compiler DUONG_DAN_GCC hoac dat ARM_GCC.')


def build(board, compiler):
    out = ROOT / 'build_artifacts/stm32_bridge' / board
    out.mkdir(parents=True, exist_ok=True)
    logs = []
    def run(args):
        result = subprocess.run([str(a) for a in args], capture_output=True, text=True)
        logs.append(subprocess.list2cmdline([str(a) for a in args]) + '\n' + result.stdout + result.stderr)
        (out / 'build.log').write_text('\n'.join(logs), encoding='utf-8')
        if result.returncode:
            raise SystemExit(result.stdout + result.stderr)
        return result.stdout

    flags = COMMON + ['-mcpu=cortex-m4', '-mthumb', '-mfloat-abi=soft', '-ffunction-sections',
                      '-fdata-sections', '-fstack-usage', '-fno-common',
                      f'-DBRIDGE_{board.upper()}']
    objects = []
    for name in PORTABLE + ['main.c', 'startup.c']:
        obj = out / (Path(name).stem + '.o')
        run([compiler, *flags, '-c', HERE / name, '-o', obj])
        objects.append(obj)
    elf = out / 'mlkem_bridge.elf'
    run([compiler, *flags, '-nostartfiles', '--specs=nosys.specs', '-T', HERE / 'stm32.ld',
         '-Wl,--gc-sections', f'-Wl,-Map={out / "mlkem_bridge.map"}', *objects, '-o', elf])
    suffix = '.exe' if os.name == 'nt' else ''
    for fmt, ext in [('binary', 'bin'), ('ihex', 'hex')]:
        run([compiler.parent / ('arm-none-eabi-objcopy' + suffix), '-O', fmt, elf, elf.with_suffix('.' + ext)])
    sizes = run([compiler.parent / ('arm-none-eabi-size' + suffix), elf])
    compiler_version = run([compiler, '--version']).splitlines()[0]
    report = {'board_profile': board, 'compiler': compiler_version, 'cpu_hz': 16000000,
              'uart': 'USART2 PA2 TX / PA3 RX, 115200 8N1', 'entropy': 'PC os.urandom via UART',
              'arena_capacity': 32768, 'reserved_stack': 16384, 'sizes': sizes.strip(),
              'elf_sha256': hashlib.sha256(elf.read_bytes()).hexdigest(),
              'validation': 'CROSS-COMPILED ONLY; NOT RUN ON STM32'}
    (out / 'build.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(sizes, end='')
    print(f'Created: {elf}\nChua nap/chay tren STM32.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--board', choices=['f411', 'f405', 'all'], default='all')
    parser.add_argument('--compiler', help='Duong dan arm-none-eabi-gcc')
    args = parser.parse_args()
    gcc = find_compiler(args.compiler)
    for target in (['f411', 'f405'] if args.board == 'all' else [args.board]):
        build(target, gcc)
