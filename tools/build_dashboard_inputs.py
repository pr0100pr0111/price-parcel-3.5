"""Сборка одного каталога для дашборда из выгрузок A/B и оценщика координатора.

PROVISIONAL (без --final): evaluate --strict-contract, без допуска к сдаче.
FINAL (--final): evaluate --final, нужны подтверждённый эталон и сверка 25%.
Перед запуском все входы проверяются на наличие; каталог --out должен быть новым.
"""
import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def need(path, label):
    path = Path(path)
    if not path.is_file():
        raise SystemExit(f'Нет файла {label}: {path}')
    return path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', required=True)
    p.add_argument('--predictions-a', required=True)
    p.add_argument('--predictions-b', required=True)
    p.add_argument('--version-a', required=True)
    p.add_argument('--version-b', required=True)
    p.add_argument('--evaluator', required=True, help='каталог, внутри которого лежит priceparcel')
    p.add_argument('--inputs-dir', help='распакованный архив входов; отсюда data/sources.csv')
    p.add_argument('--gold', default=str(ROOT / 'data/gold_standard.csv'))
    p.add_argument('--sources', default=str(ROOT / 'data/sources.csv'))
    p.add_argument('--sections', default=str(ROOT / 'data/sections.csv'))
    p.add_argument('--dataset', default=str(ROOT / 'config/dataset.json'))
    p.add_argument('--review-source', default=str(ROOT / 'data/review-source-v1.csv'))
    p.add_argument('--review-folder', default=str(ROOT / 'data/review-final-v1'))
    p.add_argument('--benchmarks', help='CSV замеров (может содержать method)')
    p.add_argument('--restart', help='CSV проверок перезапуска (может содержать method)')
    p.add_argument('--final', action='store_true')
    p.add_argument('--note', default='', help='короткое пояснение к прогону')
    a = p.parse_args()

    out = Path(a.out)
    if out.exists():
        raise SystemExit(f'Каталог уже существует: {out}. Нужен новый --out.')
    evaluator = Path(a.evaluator)
    if not (evaluator / 'priceparcel').is_dir():
        raise SystemExit(f'В --evaluator нет пакета priceparcel: {evaluator}')

    gold = need(a.gold, 'gold')
    pa = need(a.predictions_a, 'predictions A')
    pb = need(a.predictions_b, 'predictions B')
    sources = Path(a.sources)
    if a.inputs_dir:
        sources = Path(a.inputs_dir) / 'data/sources.csv'
    sections = need(a.sections, 'sections')
    dataset = need(a.dataset, 'dataset') if a.final else None
    if a.final:
        sources = need(sources, 'sources')
        need(a.review_source, 'review-source')
        need(a.review_folder, 'review-folder')

    cmd = [
        sys.executable, '-m', 'priceparcel', 'evaluate',
        '--gold', str(gold.resolve()), '--out', str(out.resolve()),
        '--prediction', 'regex=' + str(pa.resolve()),
        '--prediction', 'html=' + str(pb.resolve()),
        '--version', 'regex=' + a.version_a, '--version', 'html=' + a.version_b,
    ]
    if a.final:
        cmd += [
            '--final', '--dataset', str(Path(dataset).resolve()),
            '--sources', str(Path(sources).resolve()),
            '--sections', str(Path(sections).resolve()),
            '--review-source-gold', str(Path(a.review_source).resolve()),
            '--review-folder', str(Path(a.review_folder).resolve()),
        ]
    else:
        cmd += ['--strict-contract']

    env = dict(os.environ)
    old = env.get('PYTHONPATH', '')
    env['PYTHONPATH'] = str(evaluator.resolve()) + (os.pathsep + old if old else '')
    # запускаем не из корня проекта: там лежит свой старый priceparcel
    work = tempfile.mkdtemp(prefix='priceparcel-eval-')
    result = subprocess.run(cmd, cwd=work, env=env)
    if result.returncode != 0:
        raise SystemExit(f'evaluate вернул {result.returncode}; каталог {out} не считается готовым')

    for label, path, name in [('benchmarks', a.benchmarks, 'benchmarks.csv'),
                              ('restart', a.restart, 'restart_checks.csv')]:
        if path:
            shutil.copyfile(need(path, label), out / name)

    # эталон кладём рядом, чтобы дашборд читал эксперимент целиком
    shutil.copyfile(gold, out / 'gold_standard.csv')

    manifest_path = out / 'evaluation_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    build = {
        'mode': 'FINAL' if a.final else 'PROVISIONAL',
        'note': a.note,
        'built_at': datetime.now().isoformat(timespec='seconds'),
        'evaluator': str(evaluator.resolve()),
        'gold_sha256': sha(gold),
        'predictions': {'regex': sha(pa), 'html': sha(pb)},
        'sections_sha256': sha(sections),
        'sources_sha256': sha(sources) if Path(sources).is_file() else '',
        'versions': {'regex': a.version_a, 'html': a.version_b},
        'evaluation': {
            'final_evaluation': bool(manifest.get('final_evaluation')),
            'methods': manifest.get('methods'),
            'gold_rows': manifest.get('gold_rows'),
        },
        'benchmarks_sha256': sha(out / 'benchmarks.csv') if (out / 'benchmarks.csv').exists() else '',
        'restart_sha256': sha(out / 'restart_checks.csv') if (out / 'restart_checks.csv').exists() else '',
    }
    (out / 'build_manifest.json').write_text(json.dumps(build, ensure_ascii=False, indent=2), encoding='utf-8')
    if not a.final:
        (out / 'PROVISIONAL.txt').write_text(
            'PROVISIONAL: evaluate --strict-contract без --final.\n'
            'Это не финальные метрики и не допуск к сдаче.\n', encoding='utf-8')
    print(f'Готово: {out} | mode={build["mode"]}')
    print('Дальше: python run_app.py --data-dir', out)


if __name__ == '__main__':
    main()
