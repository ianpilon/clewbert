"""Sharing single boards with named people, to look at only (2026-12-15).

Who may see which board is kept in <data>/shares.json, apart from the boards themselves, so a board save can never
change it and a guest never receives it:
  {"owners": ["you@example.com"], "aud": ["<the Cloudflare Access app for /shared>"], "boards": {"<board id>": ["guest@example.com"]}}

A guest reaches only addresses under /shared/ (Cloudflare lets them no further), and server.py answers those from the
few read-only routes in Handler.shared, each checked here: the board must be shared with the signed-in email, and a
picture or file must be on such a board. Owners looking at /shared/ see every board that is shared with anyone.
"""
import json, os, re, threading

EMAIL = re.compile(r'^[a-z0-9._%+-]{1,64}@[a-z0-9.-]{1,180}\.[a-z]{2,24}$')
HASH = re.compile(r'[0-9a-f]{64}')
MOST = 20   # people on one board


class Shares:
    def __init__(self, data, board_path):
        self.path = os.path.join(data, 'shares.json')
        self.board_path = board_path
        self.lock = threading.Lock()
        self.seen = (None, {})        # the file as last read: (its mtime, what it held)
        self.hashes = {}              # board id -> (board mtime, the pictures and files it holds)

    def _all(self):
        try:
            mtime = os.stat(self.path).st_mtime
        except OSError:
            return {}
        if self.seen[0] != mtime:
            try:
                with open(self.path) as f:
                    got = json.load(f)
            except (OSError, ValueError):
                return {}             # a file that will not read shares nothing
            self.seen = (mtime, got if isinstance(got, dict) else {})
        return self.seen[1]

    def _emails(self, key):
        v = self._all().get(key)
        return [str(e).strip().lower() for e in v] if isinstance(v, list) else []

    def owners(self):
        return self._emails('owners')

    def auds(self):
        v = self._all().get('aud')
        return [str(a) for a in v if a] if isinstance(v, list) else []

    def people(self, bid):
        v = (self._all().get('boards') or {}).get(bid)
        return [str(e) for e in v] if isinstance(v, list) else []

    def guests(self):
        return {e for v in (self._all().get('boards') or {}).values() if isinstance(v, list) for e in v}

    def set(self, bid, emails):
        """Replaces who the board is shared with. -> the list as kept. ValueError names an address that is not one."""
        out = []
        for e in emails:
            e = str(e).strip().lower()
            if not EMAIL.match(e):
                raise ValueError(e[:80])
            if e not in out:
                out.append(e)
        if len(out) > MOST:
            raise ValueError('more than %d people' % MOST)
        with self.lock:
            all_ = dict(self._all())
            boards = dict(all_.get('boards') or {})
            if out:
                boards[bid] = out
            else:
                boards.pop(bid, None)
            all_['boards'] = boards
            tmp = self.path + '.tmp'
            with open(tmp, 'w') as f:
                json.dump(all_, f, indent=1)
            os.replace(tmp, self.path)
            self.seen = (None, {})
        return out

    def can(self, email, bid, owner=False):
        """May this person see this board? Only a board that is shared, and still there."""
        who = self.people(bid)
        return bool(who) and (owner or email in who) and os.path.exists(self.board_path(bid))

    def boards_for(self, email, owner=False):
        return {bid for bid in (self._all().get('boards') or {}) if self.can(email, bid, owner)}

    def _held(self, bid):
        path = self.board_path(bid)
        try:
            mtime = os.stat(path).st_mtime
            if self.hashes.get(bid, (None,))[0] != mtime:
                with open(path) as f:
                    self.hashes[bid] = (mtime, set(HASH.findall(f.read())))
        except OSError:
            return set()
        return self.hashes[bid][1]

    def holds(self, email, name, owner=False):
        """Is this picture or file (named by its content hash) on a board this person may see?"""
        m = HASH.match(name or '')
        return bool(m) and any(m.group(0) in self._held(bid) for bid in self.boards_for(email, owner))
