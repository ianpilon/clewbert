"""Clewbert for X (the Chrome extension, github.com/ianpilon/clewbert-for-x) asks, for a post the user stops on in X:
does it fit any board they watch, how could they use it, and is it an idea for a post of their own, a possible customer,
or news about their market?

Answered on the model on the user's own machine when there is one (CANVAS_MODEL_URL, or a local model picked for the
voice in Settings), else on the model Settings picks for the voice. Board summaries go into the question, so a local
model keeps board contents on the user's machine. Only the post comes in from outside.

- A board is described by its brief (briefs.py: summary and main points), or, before it has one, its name and first words.
- One post at a time (the GX10 answers one thing at a time), and none while the voice is being asked something.
- Answers are kept by post address, so scrolling back past a post asks nothing again.
"""
import http.client, json, threading, time, urllib.parse
import models, talk

SYSTEM = """You help the user decide what to do with a post they are reading on X. You get what the user does, short
descriptions of the boards they are working on (numbered), and the post. Judge what the post is about, not single matching words.
Reply with JSON only:
{"fits": [{"board": <number>, "fit": <0.0 to 1.0>, "why": "<at most 15 words: what in the post connects to that board's work>"}],
 "remix": "<at most 25 words: one concrete way the user could use this post in the best-fitting board's work, or empty>",
 "post_idea": "<at most 25 words: an angle for a post the user could write for their own audience, starting from this post, or empty>",
 "lead": "<at most 20 words: why the person posting could be a customer of the user's, or empty>",
 "signal": "<at most 20 words: what this says about a competitor, a customer type, prices or rules in the user's market, or empty>"}
Rules:
- At most 2 boards, and only with fit 0.3 or more. A board fits when the post would be useful material for its work.
  Most posts fit no board: then "fits" is [].
- Leave a field empty unless it is clearly true. Most posts are not a post idea, a lead or a signal.
- A lead is a person or business with the problem the user solves, posting as themselves. Never a vendor, an investor,
  a journalist, or someone selling the same thing as the user.
- Use only what is in the post and the descriptions. Do not invent facts, names or numbers."""

LOCK = threading.Lock()   # one post at a time
ANSWERS = {}              # post address -> answer
ANSWERS_MAX = 600
BOARD_TEXT = {}           # board id -> (time, text)
BOARD_TEXT_SECS = 600
YIELD_SECS = 20           # same as briefs.py: the voice goes first


def board_text(bid, briefer, read_board, reader):
    """(name, about 120 words on one board): its brief, or its first words before a brief exists."""
    hit = BOARD_TEXT.get(bid)
    if hit and time.time() - hit[0] < BOARD_TEXT_SECS:
        return hit[1]
    board = read_board(bid)
    name = board.get('name') or 'Untitled board'
    brief = ((briefer.load(bid) or {}).get('brief')) or {}
    words = (brief.get('summary') or '').strip()
    points = [str(p.get('text') or '').strip() for s in brief.get('sections') or [] for p in (s.get('points') or [])]
    if points:
        words += ' ' + ' '.join(points[:6])
    if not words.strip():
        bits = []
        for it in sorted(board.get('items') or [], key=lambda i: -(float(i.get('w') or 0) * float(i.get('h') or 0)))[:12]:
            try:
                bits.append(talk.item_words(it, reader)[1])
            except Exception:   # one item that will not read must not hide the board
                continue
        words = ' '.join(bits)
    text = '%s: %s' % (name, ' '.join(words.split()[:120]))
    BOARD_TEXT[bid] = (time.time(), (name, text))
    return name, text


def local_chat(msgs, max_tokens, timeout=60):
    """One call: the model on the user's own machine (a local model picked for the voice, else CANVAS_MODEL_URL), or,
    when there is none, the model Settings picks for the voice. -> the reply as JSON, or {'_text': ...}."""
    local = models.local('voice') or ((talk.MODEL_URL, talk.MODEL) if talk.MODEL_URL else None)
    if not local:
        try:
            return talk.chat(msgs, max_tokens, timeout=timeout, job='voice')
        except models.NoModel:
            raise OSError('no model is set up: pick one for the voice in Settings')
        except (KeyError, ValueError, IndexError, TypeError) as e:
            raise OSError('the model did not answer properly: %s' % type(e).__name__)
    url, model = local
    body = json.dumps({'model': model, 'messages': msgs, 'temperature': .2, 'max_tokens': max_tokens,
                       'chat_template_kwargs': {'enable_thinking': False}}).encode()
    u = urllib.parse.urlsplit(url)
    conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=timeout)
    try:
        conn.request('POST', u.path, body, {'Content-Type': 'application/json'})
        resp = conn.getresponse()
        if resp.status != 200:
            raise OSError('model answered %d' % resp.status)
        content = json.loads(resp.read())['choices'][0]['message']['content'] or ''
    except (http.client.HTTPException, ValueError, KeyError, IndexError, TypeError) as e:   # every way the model can fail is one OSError
        raise OSError('the model did not answer properly: %s' % type(e).__name__)
    finally:
        conn.close()
    return talk.parse_json(content)


def short(x, n):
    return ' '.join(str(x or '').split()[:n])


def match(req, briefer, read_board, reader):
    """req: {post: {url, author, text}, boards: [board ids], about: what the user does, wants: {ideas, leads, signals}}.
    -> {fits: [{board, name, fit, why}], remix, post_idea, lead, signal}, or {busy: true} when the model is taken."""
    post = req.get('post') or {}
    url = str(post.get('url') or '')[:300]
    text = str(post.get('text') or '').strip()[:2000]
    bids = [str(b) for b in (req.get('boards') or [])][:20]
    if not text or not bids:
        raise ValueError
    key = url + '|' + ','.join(sorted(bids))   # watching other boards = a new question
    if url and key in ANSWERS:
        return ANSWERS[key]
    if time.time() - talk.LAST_ASK[0] < YIELD_SECS:   # the voice is in use: Clewbert for X asks again later
        return {'busy': True}
    if not LOCK.acquire(timeout=30):
        return {'busy': True}
    try:
        boards = []
        for bid in bids:
            try:
                boards.append((bid, board_text(bid, briefer, read_board, reader)))
            except (OSError, ValueError, KeyError):   # a board that was deleted, or will not read
                continue
        if not boards:
            raise ValueError
        listing = '\n'.join('[%d] %s' % (n + 1, t) for n, (_, (_, t)) in enumerate(boards))
        user = 'WHAT THE USER DOES:\n%s\n\nBOARDS:\n%s\n\nPOST by %s:\n%s' % (
            short(req.get('about'), 250) or 'Not given.', listing, short(post.get('author'), 8) or 'someone', text)
        out = local_chat([{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': user}], 500)
    finally:
        LOCK.release()

    wants = req.get('wants') or {}
    names = {bid: name for bid, (name, _) in boards}
    fits = []
    for f in out.get('fits') or []:
        try:
            n, fit = int(f.get('board')), max(0.0, min(1.0, float(f.get('fit'))))
        except (TypeError, ValueError, AttributeError):
            continue
        if 1 <= n <= len(boards) and fit >= .3 and boards[n - 1][0] not in [x['board'] for x in fits]:
            bid = boards[n - 1][0]
            fits.append({'board': bid, 'name': names[bid], 'fit': round(fit, 2), 'why': short(f.get('why'), 20)})
    fits = sorted(fits, key=lambda x: -x['fit'])[:2]
    answer = {
        'fits': fits,
        'remix': short(out.get('remix'), 30) if fits else '',
        'post_idea': short(out.get('post_idea'), 30) if wants.get('ideas', True) else '',
        'lead': short(out.get('lead'), 25) if wants.get('leads', True) else '',
        'signal': short(out.get('signal'), 25) if wants.get('signals', True) else '',
    }
    if url:
        if len(ANSWERS) >= ANSWERS_MAX:
            ANSWERS.pop(next(iter(ANSWERS)))
        ANSWERS[key] = answer
    return answer
