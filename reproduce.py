"""Reproduce the offline pilot. The command never writes human review data."""
import subprocess
import sys
from pathlib import Path

def main():
    if not Path('config/dataset.json').is_file():
        raise SystemExit('Запустите из корня проекта.')
    for module in ('experiment','report','diagnose'):
        subprocess.run([sys.executable,'-m','priceparcel.'+module],check=True)
    print('Готово. Технические замеры в data/, предварительное сравнение в data/preview/.')

if __name__ == '__main__':
    main()
