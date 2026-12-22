from collector.expand import OUT, Path, requests, hashlib, csv, json, datetime, timezone, ThreadPoolExecutor

EXTRA = dict(iskra='https://www.iskraservice.ru/remont-smartfonov/',
             okkazan='https://ok-kazan.ru/remont-planshetov/',
             ekc='https://ekc196.ru/remont-telefonov/',
             chinilkin='https://chinilkin.pro/remont-smartfonov.html',
             pcremont='https://pcremont-kazan.ru/uslugi/planshet/',
             fixit='https://fixitcentr.ru/remont-ekb/smartfonov',
             ditell='https://www.kazan.ditell.ru/remont_planshetov',
             redevice='https://kzn.re-device.ru/planshet')


def capture(pair):
    site, url = pair
    folder = OUT / site
    folder.mkdir(parents=True, exist_ok=True)
    file = 'source.html'
    log = folder / 'source.json'
    if log.exists():
        return
    record = dict(url=url, at=datetime.now(timezone.utc).isoformat())
    try:
        r = requests.get(url, timeout=15)
        record.update(status=r.status_code, final=r.url)
        if r.status_code == 200 and 'html' in r.headers.get('Content-Type',''):
            (folder / file).write_bytes(r.content)
            record.update(file=file, sha256=hashlib.sha256(r.content).hexdigest())
    except requests.RequestException as exc:
        record.update(error=str(exc))
    log.write_text(json.dumps(record, ensure_ascii=False))


if __name__ == '__main__':
    urls = {r['site_id']: r['evidence_url'] for r in csv.DictReader(open('docs/ownership_review.csv'))
            if r['evidence_url'].startswith('https://')}
    urls.update(usbshop44='https://usbshop44.ru/', electronik_spb='https://shushary.electronik-spb.com/about')
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(capture, (urls | EXTRA).items()))
