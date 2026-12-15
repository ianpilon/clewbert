#!/usr/bin/env python3
"""Checks the wall around shared boards (shares.py, Handler.shared in server.py) on a throwaway server.

Usage: python3 tools/test_sharing.py DATA_DIR [PORT]   (a python that has the cryptography package, as the server needs)
DATA_DIR: a folder with boards/ (at least two boards, each holding a picture) and images/. The first board (by name)
is shared with guest@example.com; the other is shared with nobody. The script signs its own Cloudflare-style tokens
with a key made here (CANVAS_ACCESS_CERTS points the server at it), starts server.py, asks, and stops it.
Add --keep to leave the server and a header-adding door running for a look in a browser:
  http://localhost:PORT+1/shared/  = the guest's view,  http://localhost:PORT/ = the owner's.
"""
import base64, glob, hashlib, http.server, json, os, re, subprocess, sys, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
args = [a for a in sys.argv[1:] if not a.startswith('--')]
DATA, PORT = os.path.abspath(args[0]), int(args[1]) if len(args) > 1 else 18136
B = 'http://127.0.0.1:%d' % PORT
AUD = 'test-aud-for-shared'
b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b'=').decode()

key = os.path.join(DATA, 'test-key.pem')
subprocess.run(['openssl', 'genrsa', '-out', key, '2048'], check=True, capture_output=True)
mod = subprocess.run(['openssl', 'rsa', '-in', key, '-noout', '-modulus'], check=True, capture_output=True, text=True).stdout.strip().split('=')[1]
certs = os.path.join(DATA, 'test-certs.json')
json.dump({'keys': [{'kid': 'k1', 'n': b64(bytes.fromhex(mod)), 'e': b64(b'\x01\x00\x01')}]}, open(certs, 'w'))


def token(email, aud=AUD, exp=3600, kid='k1', spoil=False):
    head = b64(json.dumps({'alg': 'RS256', 'kid': kid}).encode())
    body = b64(json.dumps({'email': email, 'aud': [aud], 'exp': int(time.time()) + exp}).encode())
    sig = subprocess.run(['openssl', 'dgst', '-sha256', '-sign', key], input=(head + '.' + body).encode(), check=True, capture_output=True).stdout
    if spoil:
        body = b64(json.dumps({'email': 'owner@example.com', 'aud': [aud], 'exp': int(time.time()) + exp}).encode())   # the words changed after signing
    return head + '.' + body + '.' + b64(sig)


pics = lambda b: set(re.findall(r'api/images/([0-9a-f]{64}\.(?:jpg|png|pdf))', open('%s/boards/%s.json' % (DATA, b)).read()))
boards = [b for b in sorted(os.path.basename(f)[:-5] for f in glob.glob(DATA + '/boards/*.json')) if pics(b)]   # the server adds boards of its own when it starts: only the ones with pictures count
SHARED, PRIVATE = boards[0], boards[1]
PIC_S, PIC_P = sorted(pics(SHARED))[0], sorted(pics(PRIVATE) - pics(SHARED))[0]
json.dump({'owners': ['owner@example.com'], 'aud': [AUD], 'boards': {SHARED: ['guest@example.com']}}, open(DATA + '/shares.json', 'w'))

srv = subprocess.Popen([sys.executable, os.path.join(HERE, 'server.py'), str(PORT), DATA],
                       env=dict(os.environ, CANVAS_ACCESS_CERTS='file://' + certs), stdout=open(DATA + '/test-server.log', 'w'), stderr=subprocess.STDOUT)


def ask(path, who=None, method='GET', body=None, headers=None, tok=None):
    h = dict(headers or {})
    if who or tok:
        h['Cf-Access-Jwt-Assertion'] = tok or token(who)
        h['Cf-Ray'] = 'test'
    r = urllib.request.Request(B + path, data=body, method=method, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=20) as f:
            return f.status, f.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


for _ in range(60):
    try:
        ask('/api/shares/' + SHARED)
        break
    except OSError:
        time.sleep(.5)

bad = []


def check(name, got, want):
    ok = got == want
    print(('ok   ' if ok else 'FAIL ') + name + ('' if ok else '   got %r, wanted %r' % (got, want)))
    if not ok:
        bad.append(name)


G, O, X = 'guest@example.com', 'owner@example.com', 'stranger@example.com'
sums = lambda: {b: hashlib.sha256(open('%s/boards/%s.json' % (DATA, b), 'rb').read()).hexdigest() for b in boards}
before = sums()
try:
    ids = lambda who: sorted(b['id'] for b in json.loads(ask('/shared/api/boards', who)[1]))
    check('guest: the list holds the shared board only', ids(G), [SHARED])
    check('guest: the shared board opens', ask('/shared/api/boards/' + SHARED, G)[0], 200)
    check('guest: the board says nothing of its space', json.loads(ask('/shared/api/boards/' + SHARED, G)[1]).get('space'), None)
    check('guest: another board does not open', ask('/shared/api/boards/' + PRIVATE, G)[0], 404)
    check('guest: a picture on the shared board', ask('/shared/api/images/' + PIC_S, G)[0], 200)
    check('guest: a picture on another board', ask('/shared/api/images/' + PIC_P, G)[0], 404)
    check('guest: previews of another board are left out', list(json.loads(ask('/shared/api/previews?ids=%s,%s' % (SHARED, PRIVATE), G)[1])), [SHARED])
    check('guest: cannot save the shared board', ask('/shared/api/boards/' + SHARED, G, 'PUT', b'{"items":[]}')[0], 403)
    check('guest: cannot post', ask('/shared/api/boards', G, 'POST', b'{}')[0], 403)
    check('guest: cannot delete', ask('/shared/api/boards/' + SHARED, G, 'DELETE')[0], 403)
    for p in ('api/search?q=a', 'api/shares/' + SHARED, 'api/settings', 'api/integrations', 'api/live/' + SHARED, 'api/talk/all', 'sw.js', 'api/boards/status',
              '../api/boards', '%2e%2e/api/boards', 'api/boards/../../api/boards', 'api/images/../boards/' + PRIVATE + '.json'):
        check('guest: no ' + p, ask('/shared/' + p, G)[0], 404)
    check('guest: the page itself', ask('/shared/', G)[0], 200)
    for p in ('/api/boards', '/api/boards/' + PRIVATE, '/api/boards/' + SHARED, '/', '/api/shares/' + SHARED, '/api/images/' + PIC_P):
        check('guest outside /shared/: no ' + p, ask(p, G)[0], 403)
    check('guest outside /shared/: cannot share a board with themselves', ask('/api/shares/' + PRIVATE, G, 'PUT', json.dumps({'people': [G]}).encode())[0], 403)
    check('stranger: no list', ask('/shared/api/boards', X)[0], 404)
    page = ask('/shared/', X)[1]
    check('stranger: a plain page that names their address, not the app', (b'stranger@example.com' in page, len(page) < 2000), (True, True))
    check('stranger: not even the fonts', ask('/shared/fonts/caveat.woff2', X)[0], 404)
    check('stranger: the shared board does not open', ask('/shared/api/boards/' + SHARED, X)[0], 404)
    check('stranger: no picture', ask('/shared/api/images/' + PIC_S, X)[0], 404)
    check('token for another app', ask('/shared/api/boards', tok=token(G, aud='some-other-app'))[0], 401)
    check('token that ran out', ask('/shared/api/boards', tok=token(G, exp=-60))[0], 401)
    check('token changed after signing', ask('/shared/api/boards', tok=token(G, spoil=True))[0], 401)
    check('token signed by an unknown key', ask('/shared/api/boards', tok=token(G, kid='k2'))[0], 401)
    check('token with no signature', ask('/shared/api/boards', tok=token(G).rsplit('.', 1)[0] + '.')[0], 401)
    check('through Cloudflare with no token at all', ask('/shared/api/boards', headers={'Cf-Ray': 'x'})[0], 401)
    check('owner at /shared/: sees what is shared', ids(O), [SHARED])
    check('owner: the app itself still answers', ask('/api/boards/' + PRIVATE, O)[0], 200)
    check('this machine itself (no Cloudflare): the app answers', ask('/api/boards/' + PRIVATE)[0], 200)
    put = lambda people: ask('/api/shares/' + PRIVATE, method='PUT', body=json.dumps({'people': people}).encode())
    check('owner: a wrong address is refused', put(['not an email'])[0], 422)
    check('owner: shares the other board', json.loads(put([' Guest@Example.com ', 'guest@example.com'])[1]), {'people': [G]})
    check('guest: now sees both', ids(G), sorted([SHARED, PRIVATE]))
    check('guest: and its picture', ask('/shared/api/images/' + PIC_P, G)[0], 200)
    check('owner: stops sharing it', json.loads(put([])[1]), {'people': []})
    check('guest: back to one', ids(G), [SHARED])
    check('guest: the picture is closed again', ask('/shared/api/images/' + PIC_P, G)[0], 404)
    check('guest: the board is closed again', ask('/shared/api/boards/' + PRIVATE, G)[0], 404)
    check('no board file changed', sums(), before)
    print('\n%d failed' % len(bad) if bad else '\nall passed')
    if '--keep' in sys.argv:   # a door that adds the guest's token, so a browser can look as the guest
        class Door(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                code, body = 0, b''
                r = urllib.request.Request(B + self.path, method=self.command, headers={'Cf-Access-Jwt-Assertion': token(G), 'Cf-Ray': 'door', 'Range': self.headers.get('Range') or ''})
                try:
                    with urllib.request.urlopen(r, timeout=30) as f:
                        code, body, ctype = f.status, f.read(), f.headers.get('Content-Type')
                except urllib.error.HTTPError as e:
                    code, body, ctype = e.code, e.read(), e.headers.get('Content-Type')
                self.send_response(code)
                self.send_header('Content-Type', ctype or 'text/plain')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            do_POST = do_PUT = do_DELETE = do_GET

            def log_message(self, *a):
                pass
        print('guest view: http://localhost:%d/shared/   owner view: http://localhost:%d/   (Ctrl-C stops both)' % (PORT + 1, PORT), flush=True)
        http.server.ThreadingHTTPServer(('127.0.0.1', PORT + 1), Door).serve_forever()
finally:
    srv.terminate()
sys.exit(1 if bad else 0)
