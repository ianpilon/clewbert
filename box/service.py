#!/usr/bin/env python3
"""A computer of its own for a Clewbert coding agent: one Docker container ("box") per job, on a machine that is
not the one holding the boards.

Usage: BOX_TOKEN=<secret> service.py PORT [BIND]      (every request needs the token in X-Token)
Needs: docker, and the image built once from the Dockerfile beside this file:  docker build -t ccbox:1 .

Inside its box the agent is root and can do anything: install, download, build, start servers, run for hours.
What the box cannot do, and why:
  - see a file of the machine it runs on: no folder is shared in, it is not privileged, it has no Docker socket
  - reach a machine on the home network or the tailnet: a firewall inside the box's own network space refuses every
    private address (10/8, 172.16/12, 192.168/16, 100.64/10, link-local). The rules are put there by a helper that
    holds the right to change them (NET_ADMIN); the box itself never has that right, so root in the box cannot lift them
  - be reached from outside: no port is published, and new connections in are dropped
  - starve the machine: memory, processors and process count are capped
It holds no keys. What goes in is only what the canvas sends (a command, a file); what comes out is only what the
canvas asks for (what was printed, a file).

  POST /b/<box>/run   {command, wait}  run one command line in the box's terminal session; wait up to `wait` seconds.
                                       The session stays open: the folder, exported variables and anything left running
                                       carry over. -> {out, done, code, cwd, secs}; done false = still running
  POST /b/<box>/read  {wait}           what was printed since the last look (waits up to `wait` s for the command to end)
  POST /b/<box>/stop                   end the running command (and, if it will not go, everything running in the box)
  PUT  /b/<box>/file?path=             write a file in the box (body = its bytes)
  GET  /b/<box>/file?path=             a file from the box
  GET  /b/<box>/log?tail=N             the newest part of the terminal as a person would read it
  POST /b/<box>/close                  delete the box and everything in it
  GET  /health
"""
import json, os, re, secrets, shutil, subprocess, sys, threading, time, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

PORT = int(sys.argv[1])
BIND = sys.argv[2] if len(sys.argv) > 2 else '0.0.0.0'
TOKEN = os.environ.get('BOX_TOKEN', '')
IMAGE = os.environ.get('BOX_IMAGE', 'ccbox:1')
HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(HERE, 'logs')
BOX = re.compile(r'^[a-z0-9]{6,40}$')
MEMORY, SWAP, CPUS, PIDS = '4g', '8g', '8', '2000'   # per box (memory-swap is memory + swap together)
MAX_RUNNING = 2              # boxes awake at once: the machine also serves a model and has about 6 GB to spare
IDLE_STOP = 6 * 3600         # a box nobody used for this long is put to sleep (its files stay, what was running ends)
BUSY_STOP = 24 * 3600        # ... unless a command is still running: then this long
IDLE_DELETE = 7 * 86400      # a sleeping box nobody used for this long is deleted
MAX_BOX_BYTES = 60 << 30     # a box that has written more than this is refused new commands until it tidies up
MIN_FREE = 40 << 30          # ... and so is every box while the machine's disk has less than this free
MAX_WAIT = 600               # seconds one request may wait for a command
KEEP_OUT = 2 << 20           # bytes of printed output kept in memory per box
MAX_LOG = 2 << 20            # bytes of terminal log kept per box (the oldest part is dropped)
MAX_PUT = 500 << 20
MAX_GET = 2 << 30
PRIVATE = ['0.0.0.0/8', '10.0.0.0/8', '100.64.0.0/10', '169.254.0.0/16', '172.16.0.0/12', '192.168.0.0/16',
           '224.0.0.0/4', '240.0.0.0/4']
FIREWALL = ('set -e; iptables -F OUTPUT; iptables -F INPUT; iptables -A OUTPUT -o lo -j ACCEPT; '
            + ''.join('iptables -A OUTPUT -d %s -j REJECT; ' % n for n in PRIVATE)
            + 'iptables -A INPUT -i lo -j ACCEPT; iptables -A INPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT; '
              'iptables -P INPUT DROP; iptables -P FORWARD DROP; '
              'ip6tables -P OUTPUT DROP 2>/dev/null || true; ip6tables -P INPUT DROP 2>/dev/null || true; '
              'test "$(iptables -S OUTPUT | grep -c REJECT)" = %d' % len(PRIVATE))
MARK = re.compile(rb'\x1eCC ([0-9a-f]{16}) (-?\d+) ([^\x1e]*)\x1e\n?')


class Refused(Exception):
    pass


def docker(*args, data=None, timeout=120):
    """-> (exit code, stdout bytes, stderr text)."""
    p = subprocess.run(['docker'] + list(args), input=data, capture_output=True, timeout=timeout)
    return p.returncode, p.stdout, p.stderr.decode('utf-8', 'replace').strip()


def state(name):
    """'running', 'exited' ..., or None when there is no such container."""
    code, out, _ = docker('inspect', '-f', '{{.State.Status}}', name)
    return out.decode().strip() if code == 0 else None


class Box:
    def __init__(self, bid):
        self.id, self.name = bid, 'ccbox-' + bid
        self.lock = threading.RLock()       # one request at a time changes the box
        self.cv = threading.Condition()     # the reader tells waiters about new output
        self.proc = None                    # the session's shell (docker exec -i ... bash)
        self.shell_pid = None               # its process id inside the box
        self.out, self.base, self.seen = bytearray(), 0, 0   # printed output; offset of out[0]; how far the agent has read
        self.hold = b''
        self.running, self.code, self.cwd, self.since = None, None, '/work', 0.0   # running = the nonce of the command in flight
        self.used = time.time()
        self.size = 0
        self.log = os.path.join(LOGS, bid + '.log')

    # ---- the container ----
    def up(self):
        """The box exists, is awake and is sealed. Its network rules live in its network space, which is made new each
        time the container starts: so they are put back on every start, before any command can run."""
        st = state(self.name)
        if st == 'running':
            return
        awake = [b for b in list(BOXES.values()) if b is not self and state(b.name) == 'running']
        if len(awake) >= MAX_RUNNING:
            idle = sorted((b for b in awake if not b.running), key=lambda b: b.used)
            if not idle:
                raise Refused('%d other jobs are using their computers right now and the machine has no room for one more: try again '
                              'when one of them has ended' % len(awake))
            idle[0].sleep()
        if st is None:
            code, _, err = docker('run', '-d', '--name', self.name, '--hostname', 'box', '--label', 'ccbox=1', '--init',
                                  '--memory', MEMORY, '--memory-swap', SWAP, '--cpus', CPUS, '--pids-limit', PIDS,
                                  '--cap-drop', 'NET_RAW', '--security-opt', 'no-new-privileges',
                                  '--dns', '1.1.1.1', '--dns', '8.8.8.8', '--sysctl', 'net.ipv6.conf.all.disable_ipv6=1',
                                  IMAGE, 'sleep', 'infinity')
        else:
            code, _, err = docker('start', self.name)
        if code:
            raise Refused('the box could not be started: ' + err[:300])
        code, _, err = docker('run', '--rm', '--network', 'container:' + self.name, '--cap-add', 'NET_ADMIN', '--user', 'root',
                              IMAGE, 'sh', '-c', FIREWALL)
        if code:   # never a box without its seal
            docker('rm', '-f', self.name)
            raise Refused('the box could not be sealed, so it was not started: ' + err[:300])

    def sleep(self):
        with self.lock:
            self.end_session()
            docker('stop', '-t', '5', self.name, timeout=60)

    def close(self):
        with self.lock:
            self.end_session()
            docker('rm', '-f', self.name, timeout=120)
            try:
                os.remove(self.log)
            except OSError:
                pass

    # ---- the terminal session ----
    def end_session(self):
        p, self.proc = self.proc, None
        if p and p.poll() is None:
            p.kill()
        with self.cv:
            if self.running:
                self.running, self.code = None, None
            self.cv.notify_all()

    def session(self):
        if self.proc and self.proc.poll() is None:
            return
        self.up()
        self.hold = b''
        self.proc = subprocess.Popen(['docker', 'exec', '-i', self.name, 'bash', '--noprofile', '--norc'], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
        threading.Thread(target=self.reader, args=(self.proc,), daemon=True).start()
        nonce = secrets.token_hex(8)
        with self.cv:
            self.running, self.code, self.since = nonce, None, time.time()
        self.proc.stdin.write(('mkdir -p /tmp/.cc %s; cd %s 2>/dev/null || cd /work; printf \'\\036CC %s %%s %%s\\036\\n\' $$ "$PWD"\n'
                               % (sh(self.cwd), sh(self.cwd), nonce)).encode())
        with self.cv:
            if not self.cv.wait_for(lambda: self.running != nonce, 30):
                self.end_session()
                raise Refused('the terminal in the box did not start')
            self.shell_pid, self.code = self.code, None   # the first marker carries the shell's own process id

    def reader(self, proc):
        fd = proc.stdout.fileno()
        while True:
            try:
                chunk = os.read(fd, 65536)
            except OSError:
                chunk = b''
            if not chunk:
                break
            data, self.hold = self.hold + chunk, b''
            while data:
                m = MARK.search(data)
                if m:
                    self.emit(data[:m.start()])
                    with self.cv:
                        if m.group(1).decode() == self.running:
                            self.running, self.code, self.cwd = None, int(m.group(2)), m.group(3).decode('utf-8', 'replace') or self.cwd
                        self.cv.notify_all()
                    data = data[m.end():]
                    continue
                at = data.find(b'\x1e')
                if at >= 0 and len(data) - at < 4096:   # maybe the start of a marker: wait for the rest of it
                    self.emit(data[:at])
                    self.hold = data[at:]
                else:
                    self.emit(data)
                data = b''
        with self.cv:   # the shell ended (an `exit`, or the box went down)
            if self.proc is proc and self.running:
                self.running, self.code = None, None
            self.cv.notify_all()

    def emit(self, data):
        if not data:
            return
        with self.cv:
            self.out += data
            if len(self.out) > KEEP_OUT:
                cut = len(self.out) - KEEP_OUT // 2
                del self.out[:cut]
                self.base += cut
            self.cv.notify_all()
        self.write_log(data)

    def write_log(self, data):
        with open(self.log, 'ab') as f:
            f.write(data)
        if os.path.getsize(self.log) > MAX_LOG:   # keep the newest part, from a line start
            with open(self.log, 'rb') as f:
                f.seek(-MAX_LOG // 2, os.SEEK_END)
                keep = f.read().split(b'\n', 1)[-1]
            with open(self.log + '.tmp', 'wb') as f:
                f.write(b'[earlier lines dropped]\n' + keep)
            os.replace(self.log + '.tmp', self.log)

    def new_output(self):
        with self.cv:
            lost = self.seen < self.base   # more was printed than is kept: the oldest part is gone
            text = bytes(self.out[max(self.seen, self.base) - self.base:])
            self.seen = self.base + len(self.out)
        return ('[the oldest part of the output was dropped]\n' if lost else '') + text.decode('utf-8', 'replace')

    def result(self, wait):
        """Wait up to `wait` seconds for the running command, then what was printed since the last look."""
        t0 = time.time()
        with self.cv:
            self.cv.wait_for(lambda: not self.running, max(0, min(float(wait or 0), MAX_WAIT)))
            done, code, cwd = not self.running, self.code, self.cwd
        if done:
            time.sleep(0.05)   # the last lines printed before the marker are already in; this lets a stray late one land
        return {'out': self.new_output(), 'done': done, 'code': code if done else None, 'cwd': cwd,
                'secs': round(time.time() - (self.since or t0), 1), 'alive': bool(self.proc and self.proc.poll() is None)}

    def run(self, command, wait):
        command = str(command or '').strip()
        if not command:
            raise Refused('no command given')
        with self.lock:
            self.used = time.time()
            if self.running and self.proc and self.proc.poll() is None:
                raise Refused('a command is still running in this terminal (%d s so far). Look at it (read), or stop it, before the next one'
                              % (time.time() - self.since))
            if self.size > MAX_BOX_BYTES and not re.match(r'^\s*(rm|du|ls|df|find|cd|pwd|apt-get clean|pip cache|npm cache)\b', command):
                raise Refused('this computer has written %d GB, over its limit of %d GB: delete what is not needed (rm, du and ls '
                              'still run), then go on about ten minutes later' % (self.size >> 30, MAX_BOX_BYTES >> 30))
            if shutil.disk_usage('/').free < MIN_FREE:
                raise Refused('the machine this computer runs on is nearly out of disk; nothing more can be run until space is freed')
            self.session()
            code, _, err = docker('exec', '-i', self.name, 'sh', '-c', 'cat > /tmp/.cc/cmd', data=command.encode() + b'\n')
            if code:
                raise Refused('the command could not be handed to the box: ' + err[:200])
            nonce = secrets.token_hex(8)
            with self.cv:
                self.running, self.code, self.since = nonce, None, time.time()
                self.seen = self.base + len(self.out)   # what was printed before this command and never read belongs to the log only
            self.write_log(b'$ ' + command.encode() + b'\n')
            try:   # sourced, so cd and export carry over and a syntax error cannot derail the session; stdin shut so nothing waits for typing
                self.proc.stdin.write(('. /tmp/.cc/cmd < /dev/null; printf \'\\036CC %s %%s %%s\\036\\n\' $? "$PWD"\n' % nonce).encode())
            except OSError:
                self.end_session()
                raise Refused('the terminal in the box had ended; run the command again for a fresh one')
        return self.result(wait)

    def read(self, wait):
        self.used = time.time()
        return self.result(wait)

    def stop(self):
        """End the running command line. Ctrl-C to whatever it is running, for 3 seconds; if it is still there, everything
        in the box is ended and the terminal starts fresh in the same folder."""
        with self.lock:
            self.used = time.time()
            if not self.running or not self.proc or self.proc.poll() is not None:
                return dict(self.result(0), stopped='nothing was running')
            t0 = time.time()
            while self.running and time.time() - t0 < 3:   # again and again: a line of several programs (a; b; c) starts the next when one ends
                docker('exec', self.name, 'pkill', '-INT', '-P', str(self.shell_pid))
                with self.cv:
                    self.cv.wait_for(lambda: not self.running, 0.15)
            if not self.running:
                return dict(self.result(0), stopped='the command was stopped; the terminal is as it was')
            docker('exec', self.name, 'sh', '-c', 'kill -9 -1')   # all but the box's first process
            self.end_session()
            self.write_log(b'\n[stopped: everything running in the box was ended]\n')
            return dict(self.result(0), stopped='the command would not stop, so everything running in the box was ended. The terminal '
                                               'is fresh: same folder and files, but exported variables and background programs are gone')

    # ---- files ----
    def path(self, p):
        p = str(p or '').strip()
        if not p or '\x00' in p or '\n' in p:
            raise Refused('give the path of a file')
        return p if p.startswith('/') else os.path.normpath(os.path.join(self.cwd, p))

    def put(self, p, data):
        with self.lock:
            self.used = time.time()
            self.up()
            p = self.path(p)
            code, _, err = docker('exec', '-i', self.name, 'sh', '-c', 'mkdir -p "$(dirname "$1")" && cat > "$1"', 'sh', p, data=data, timeout=600)
            if code:
                raise Refused('the file could not be written: ' + err[:200])
            return {'path': p, 'size': len(data)}

    def get(self, p):
        """-> (path, size, a process whose stdout is the file's bytes)."""
        with self.lock:
            self.used = time.time()
            self.up()
            p = self.path(p)
            code, out, _ = docker('exec', self.name, 'sh', '-c', 'test -f "$1" && stat -L -c %s "$1"', 'sh', p)
            if code:
                raise Refused('there is no file at %s in the box' % p)
            size = int(out.decode().strip() or 0)
            if size > MAX_GET:
                raise Refused('that file is %d MB; at most %d MB can leave the box in one piece' % (size >> 20, MAX_GET >> 20))
            return p, size, subprocess.Popen(['docker', 'exec', self.name, 'cat', '--', p], stdout=subprocess.PIPE)


def sh(text):
    return "'" + str(text).replace("'", "'\\''") + "'"


BOXES, BOXES_LOCK = {}, threading.Lock()


def box(bid):
    with BOXES_LOCK:
        if bid not in BOXES:
            BOXES[bid] = Box(bid)
        return BOXES[bid]


def housekeeping():
    """Sleeping, deleting and weighing the boxes, every 10 minutes."""
    while True:
        try:
            code, out, _ = docker('ps', '-a', '--size', '--filter', 'label=ccbox=1', '--format', '{{.Names}}\t{{.State}}\t{{.Size}}', timeout=600)
            for line in out.decode().splitlines() if code == 0 else []:
                name, st, size = (line.split('\t') + ['', ''])[:3]
                b = box(name[6:])
                m = re.match(r'([\d.]+)\s*([kMGT]?)B', size)
                b.size = int(float(m.group(1)) * {'': 1, 'k': 1e3, 'M': 1e6, 'G': 1e9, 'T': 1e12}[m.group(2)]) if m else 0
                if os.path.exists(b.log):
                    b.used = max(b.used if b.proc else 0, os.path.getmtime(b.log))
                idle = time.time() - b.used
                if st == 'running' and idle > (BUSY_STOP if b.running else IDLE_STOP):
                    b.sleep()
                elif st != 'running' and idle > IDLE_DELETE:
                    b.close()
                    with BOXES_LOCK:
                        BOXES.pop(b.id, None)
        except Exception as e:   # the service must outlive a bad round
            print('housekeeping: %s: %s' % (type(e).__name__, e), flush=True)
        time.sleep(600)


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def reply(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def route(self, method):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        parts = [p for p in u.path.split('/') if p]
        n = int(self.headers.get('Content-Length') or 0)
        if not TOKEN or not secrets.compare_digest(self.headers.get('X-Token', ''), TOKEN):
            self.close_connection = True   # the body was not read
            return self.reply(403, {'error': 'wrong or missing token'})
        if method == 'GET' and parts == ['health']:
            code, out, _ = docker('ps', '-a', '--filter', 'label=ccbox=1', '--format', '{{.Names}} {{.State}}')
            return self.reply(200, {'ok': code == 0 and docker('image', 'inspect', IMAGE)[0] == 0, 'image': IMAGE,
                                    'boxes': out.decode().split('\n')[:-1], 'free_gb': shutil.disk_usage('/').free >> 30})
        if len(parts) != 3 or parts[0] != 'b' or not BOX.match(parts[1]):
            self.close_connection = True
            return self.reply(404, {'error': 'no such address'})
        b, what = box(parts[1]), parts[2]
        try:
            if method == 'PUT' and what == 'file':
                if n > MAX_PUT:
                    return self.reply(413, {'error': 'at most %d MB can go into the box in one piece' % (MAX_PUT >> 20)})
                data = b''
                while len(data) < n:
                    piece = self.rfile.read(min(1 << 20, n - len(data)))
                    if not piece:
                        break
                    data += piece
                return self.reply(200, b.put((q.get('path') or [''])[0], data))
            if method == 'GET' and what == 'file':
                p, size, proc = b.get((q.get('path') or [''])[0])
                self.send_response(200)
                self.send_header('Content-Type', 'application/octet-stream')
                self.send_header('Content-Length', str(size))
                self.end_headers()
                left = size
                while left > 0:
                    piece = proc.stdout.read(min(1 << 20, left))
                    if not piece:
                        break
                    self.wfile.write(piece)
                    left -= len(piece)
                proc.kill()
                if left:   # the file shrank while it was read: the length promised cannot be kept
                    self.close_connection = True
                return
            if method == 'GET' and what == 'log':
                tail = max(1, min(int((q.get('tail') or ['200000'])[0]), MAX_LOG))
                try:
                    with open(b.log, 'rb') as f:
                        f.seek(0, os.SEEK_END)
                        size = f.tell()
                        f.seek(max(0, size - tail))
                        text = f.read()
                except OSError:
                    text = b''
                return self.reply(200, {'text': text.decode('utf-8', 'replace'), 'running': bool(b.running)})
            if method == 'POST':
                a = json.loads(self.rfile.read(n) or b'{}') if n else {}
                if what == 'run':
                    return self.reply(200, b.run(a.get('command'), a.get('wait', 60)))
                if what == 'read':
                    return self.reply(200, b.read(a.get('wait', 0)))
                if what == 'stop':
                    return self.reply(200, b.stop())
                if what == 'close':
                    b.close()
                    with BOXES_LOCK:
                        BOXES.pop(b.id, None)
                    return self.reply(200, {'closed': True})
            return self.reply(404, {'error': 'no such address'})
        except Refused as e:
            return self.reply(200, {'error': str(e)})
        except subprocess.TimeoutExpired:
            return self.reply(200, {'error': 'Docker did not answer in time'})
        except (ValueError, OSError) as e:
            return self.reply(200, {'error': '%s: %s' % (type(e).__name__, e)})

    def do_GET(self):
        self.route('GET')

    def do_POST(self):
        self.route('POST')

    def do_PUT(self):
        self.route('PUT')


if __name__ == '__main__':
    if not TOKEN:
        sys.exit('BOX_TOKEN is not set')
    os.makedirs(LOGS, exist_ok=True)
    threading.Thread(target=housekeeping, daemon=True).start()
    print('box service on %s:%d, image %s' % (BIND, PORT, IMAGE), flush=True)
    ThreadingHTTPServer((BIND, PORT), Handler).serve_forever()
