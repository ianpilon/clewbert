"""Repeating jobs: a job on a board can be set to start again on a timer (every hour, every day, Monday to Friday, every
week). Each start is a new job of its own, with its own frame, result and budget, made from the same task, the same
selected items and the same intent as the job the timer was set on. After Paperclip's routines (2026-12-14).

Two rules keep it from piling up: a start is skipped while the job started before it is still going (or waiting on the user),
and after the server was down a timer starts its job once, not once for every start it missed.

Kept in <data>/repeats.json, one record per timer:
{id, board, task, ask, selected, mode, member, intent, every, at 'HH:MM', dow, next (seconds), runs [run ids, newest last], skipped, made}
"""
import datetime, json, os, secrets, threading, time

from agents import runner as agents

EVERY = ('hour', 'day', 'weekdays', 'week')
DAYS = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')


def next_start(every, at, dow, after):
    """The first start later than `after` (seconds). hour: one hour on. The others: at HH:MM on the next day that fits."""
    if every == 'hour':
        return after + 3600
    d = datetime.datetime.fromtimestamp(after).replace(hour=int(at[:2]), minute=int(at[3:]), second=0, microsecond=0)
    while d.timestamp() <= after or (every == 'weekdays' and d.weekday() > 4) or (every == 'week' and d.weekday() != dow):
        d += datetime.timedelta(days=1)
    return d.timestamp()


def clock(at):
    """'07:00' as people and the voice say it: '7:00 AM'."""
    h, m = int(at[:2]), at[3:]
    return '%d:%s %s' % (h % 12 or 12, m, 'AM' if h < 12 else 'PM')


def words(rec):
    """'every day at 7:00 AM', as the page and the voice say it."""
    if rec['every'] == 'hour':
        return 'every hour'
    return {'day': 'every day', 'weekdays': 'Monday to Friday', 'week': 'every week on ' + DAYS[rec.get('dow') or 0]}[rec['every']] + ' at ' + clock(rec['at'])


def said(rp):
    """{every, at} a job was asked with -> ', and start it again every day at 7:00 AM', for the offer."""
    at = rp.get('at') or ''
    if rp['every'] == 'hour' or len(at) != 5:
        return ', and start it again every %s' % {'weekdays': 'weekday'}.get(rp['every'], rp['every'])
    return ', and start it again ' + words(dict(rp, dow=datetime.date.today().weekday()))


def when(t):
    """'today at 7:00 AM', 'tomorrow at 7:00 AM', 'on Tuesday, December 16 at 7:00 AM'."""
    d, today = datetime.datetime.fromtimestamp(t), datetime.date.today()
    day = {0: 'today', 1: 'tomorrow'}.get((d.date() - today).days) or 'on %s, %s %d' % (DAYS[d.weekday()], d.strftime('%B'), d.day)
    return '%s at %s' % (day, clock(d.strftime('%H:%M')))


class Repeats:
    def __init__(self, data, runner):
        self.path, self.runner, self.lock = os.path.join(data, 'repeats.json'), runner, threading.Lock()
        try:
            with open(self.path) as f:
                self.all = json.load(f)
        except (OSError, ValueError):
            self.all = []
        runner.repeat_line = self.line   # a task's progress, as the voice reads it, says whether it repeats
        threading.Thread(target=self.loop, daemon=True).start()

    def save(self):
        with open(self.path + '.tmp', 'w') as f:
            json.dump(self.all, f, indent=1)
        os.replace(self.path + '.tmp', self.path)

    def line(self, rid):
        with self.lock:
            rec = next((x for x in self.all if rid in x['runs']), None)
            return rec and 'Repeats: %s (next start %s)' % (words(rec), when(rec['next']))

    def view(self, bid):
        """The timers on one board, for the Tasks list."""
        with self.lock:
            return [{'id': x['id'], 'runs': x['runs'], 'every': x['every'], 'at': x['at'], 'words': words(x), 'when': when(x['next']),
                     'skipped': x.get('skipped', 0)} for x in self.all if x['board'] == bid]

    def set(self, rid, every, at=''):
        """Set, change or (every 'off') remove the timer of a top-level job. -> what to say, or None when it cannot be done."""
        r = self.runner.runs.get(rid)
        if not r or r.get('parent') or every not in EVERY + ('off',):
            return None
        with self.lock:
            rec = next((x for x in self.all if rid in x['runs']), None)
            if every == 'off':
                if not rec:
                    return 'That job was not set to repeat.'
                self.all.remove(rec)
                self.save()
                return 'Done. That job no longer repeats.'
            now = time.time()
            if not rec:
                rec = {'id': secrets.token_hex(6), 'board': r['board'], 'task': r['task'], 'ask': r.get('ask'), 'selected': r.get('selected') or [],
                       'mode': 'team' if r.get('lead') else 'one', 'member': None if r.get('lead') else r.get('member'), 'intent': r.get('intent'),
                       'runs': [rid], 'skipped': 0, 'made': int(now * 1000)}
                self.all.append(rec)
            at = at if len(at) == 5 and at[2] == ':' and at.replace(':', '').isdigit() and at < '24:00' and at[3:] < '60' else \
                rec.get('at') or time.strftime('%H:%M', time.localtime(now))
            rec.update(every=every, at=at, dow=datetime.datetime.fromtimestamp(now).weekday() if rec.get('every') != 'week' or 'dow' not in rec else rec['dow'])
            rec['next'] = next_start(every, at, rec['dow'], now)
            self.save()
            return 'Set. That job now starts again %s. The next start is %s.' % (words(rec), when(rec['next']))

    def loop(self):
        while True:
            time.sleep(30)
            try:
                self.check()
            except Exception as e:   # the timers themselves must never stop
                print('repeats:', e, flush=True)

    def check(self, now=None):
        now = now or time.time()
        due = []
        with self.lock:
            for rec in self.all:
                if rec['next'] > now:
                    continue
                rec['next'] = next_start(rec['every'], rec['at'], rec.get('dow'), now)   # from now: a server that was down starts it once
                last = self.runner.runs.get(rec['runs'][-1])
                if last and last['status'] in agents.ACTIVE:   # the job before it is still going, or waits on the user: no second one beside it
                    rec['skipped'] = rec.get('skipped', 0) + 1
                else:
                    due.append(rec)
                self.save()
        for rec in due:
            try:
                r = self.runner.start(rec['board'], rec['task'], rec['selected'], None, rec['mode'], member=rec.get('member'),
                                      intent=rec.get('intent'), ask=rec.get('ask'))
            except (OSError, ValueError, KeyError):   # its board was deleted: the timer goes with it
                with self.lock:
                    self.all.remove(rec)
                    self.save()
                continue
            with self.lock:
                rec['runs'] = (rec['runs'] + [r['id']])[-50:]
                self.save()
            self.runner.step(r, 'Started by its timer: this job repeats ' + words(rec))
            self.runner.save(r)
