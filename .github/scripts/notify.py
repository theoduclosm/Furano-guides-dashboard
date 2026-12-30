"""Sends a notification when the report has something new. Checks with no change send nothing."""
import datetime, json, os, subprocess, sys, time, urllib.request, uuid

SITE = 'https://theoduclosm.github.io/Furano-guides-dashboard/'


def compose(old, new):
    """Returns (title, text), or None when nothing relevant changed."""
    if not old or old.get('date') != new['date']:
        go = [r['name'] for r in new['resorts'] if r['call'] == 'GO']
        return new['headline'], ('GO: ' + ', '.join(go) + '. ' if go else 'No resort is GO. ') + new['brief']
    was = {r['id']: r for r in old['resorts']}
    lines, calls = [], []
    for r in new['resorts']:
        o = was.get(r['id'], {'updates': [], 'call': r['call'], 'alerts': []})
        changed = o['call'] != r['call'] and 'NONE' not in (o['call'], r['call'])
        if changed:
            calls.append(f"{r['name']}: {o['call']} to {r['call']}")
        seen = [u['text'] for u in o['updates']]
        texts = [u['text'] for u in r['updates'] if u['text'] not in seen]
        known = [(a['type'], a['level']) for a in o.get('alerts', [])]
        texts += [f"{a['type']} {a['level'].lower()}." for a in r.get('alerts', []) if (a['type'], a['level']) not in known]
        if texts or changed:
            lines.append((not changed, f"{r['name']}: {' '.join(texts) or r['why']}"))
    if not lines:
        return None
    lines.sort(key=lambda x: x[0])
    text = ''
    for i, (_, line) in enumerate(lines):
        if text and len(text) + len(line) > 280:
            text += f'\n{len(lines) - i} more in the report.'
            break
        text += ('\n' if text else '') + line
    return '. '.join(calls[:2]) or new['headline'], text


def live():
    with urllib.request.urlopen(f'{SITE}data.json?t={time.time()}', timeout=20) as r:
        return json.load(r)


def main():
    new = json.load(open('data.json'))
    test = os.environ.get('TEST') == 'true'
    if test:
        note = ('Test notification', 'Notifications are working on this device.')
    else:
        if new['date'] != (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)).strftime('%Y-%m-%d'):
            return print('The report is not from today. Nothing sent.')
        got = subprocess.run(['git', 'show', os.environ.get('BEFORE', '') + ':data.json'], capture_output=True, text=True)
        if got.returncode:
            return print('No earlier report to compare with. Nothing sent.')
        note = compose(json.loads(got.stdout), new)
    if not note:
        return print('No relevant change. Nothing sent.')
    print(note[0], note[1], sep='\n')
    app, key = json.load(open('push.json'))['appId'], os.environ.get('KEY')
    if not app or not key:
        return print('Notifications are not set up yet. Nothing sent.')
    if not test:
        for _ in range(30):  # wait until the page shows this report
            try:
                if live() == new:
                    break
            except Exception as err:
                print('Waiting:', err)
            time.sleep(10)
    body = {'app_id': app, 'target_channel': 'push', 'filters': [{'field': 'tag', 'key': 'report', 'relation': '=', 'value': 'on'}],
            'headings': {'en': note[0]}, 'contents': {'en': note[1]}, 'url': SITE + '#report', 'ttl': 7200,
            'chrome_web_icon': SITE + 'icon-192.png', 'idempotency_key': str(uuid.uuid4())}
    req = urllib.request.Request('https://api.onesignal.com/notifications?c=push', json.dumps(body).encode(),
                                 {'Content-Type': 'application/json', 'Authorization': 'Key ' + key})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            out = r.read().decode()
    except urllib.error.HTTPError as err:
        sys.exit(f'OneSignal refused the message: {err.code} {err.read().decode()[:400]}')
    print(out[:400])
    if json.loads(out).get('errors'):
        print('Accepted, but there may be no device with notifications on.')


if __name__ == '__main__':
    main()
