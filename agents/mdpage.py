"""A Markdown file as one HTML page, made by code (2026-12-11): every .md file an agent saves gets its page beside it, so
nobody asks an agent to retype a report as HTML (that took a team 25 to 40 minutes and sometimes failed). The words are
never changed: only the Markdown marks become headings, lists, tables, links and quotes. Standard library only."""
import html, re

CSS = """*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:#fafaf8;color:#1c1e21;font:17px/1.65 Charter,'Bitstream Charter','Iowan Old Style',Georgia,serif}
main{max-width:740px;margin:0 auto;padding:56px 24px 96px}
h1,h2,h3,h4{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Inter,Helvetica,Arial,sans-serif;line-height:1.25;color:#0f1114;margin:2em 0 .5em;letter-spacing:-.01em}
h1{font-size:34px;margin-top:0;letter-spacing:-.02em}h2{font-size:23px;padding-top:.9em;border-top:1px solid #e4e4df}h3{font-size:18px}h4{font-size:16px}
p,ul,ol,blockquote,table,pre{margin:0 0 1.1em}ul,ol{padding-left:1.4em}li{margin:.25em 0}li>ul,li>ol{margin:.25em 0 0}
a{color:#1d4ed8;text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:2px;overflow-wrap:anywhere}
strong{font-weight:700;color:#0f1114}
blockquote{padding:.1em 0 .1em 1em;border-left:3px solid #d5d5cf;color:#44474d}blockquote p:last-child{margin-bottom:0}
code{font:14px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;background:#efefea;padding:.1em .35em;border-radius:4px}
pre{background:#f1f1ec;padding:14px 16px;border-radius:8px;overflow-x:auto}pre code{background:none;padding:0}
.tw{overflow-x:auto;margin:0 0 1.3em}table{border-collapse:collapse;width:100%;margin:0;font:14.5px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',Inter,Helvetica,Arial,sans-serif}
th,td{text-align:left;vertical-align:top;padding:9px 12px 9px 0;border-bottom:1px solid #e4e4df}th{font-weight:600;color:#0f1114;border-bottom-color:#bdbdb6}
hr{border:0;border-top:1px solid #e4e4df;margin:2em 0}
@media(max-width:520px){body{font-size:16px}main{padding:32px 18px 64px}h1{font-size:27px}h2{font-size:20px}}
@media print{body{background:#fff}main{padding:0;max-width:none}}"""


def inline(s):
    """One line's marks: code, links, bare links, bold, italic. s is raw text; the result is safe HTML."""
    keep = []

    def hold(h):
        keep.append(h)
        return '\x00%d\x00' % (len(keep) - 1)
    s = re.sub(r'`([^`\n]+)`', lambda m: hold('<code>%s</code>' % html.escape(m.group(1))), s)
    link = lambda url, text: '<a href="%s" target="_blank" rel="noopener">%s</a>' % (html.escape(url, quote=True), text)
    s = re.sub(r'\[([^\]\n]+)\]\((https?://[^\s)]+)\)', lambda m: hold(link(m.group(2), inline(m.group(1)))), s)
    s = re.sub(r'<(https?://[^\s>]+)>', lambda m: hold(link(m.group(1), html.escape(m.group(1)))), s)

    def bare(m):
        url = m.group(0)
        tail = re.search(r'[.,;:!?)\]\'"]+$', url)
        tail = tail.group(0) if tail else ''
        if tail:
            url = url[:-len(tail)]
        return hold(link(url, html.escape(url))) + tail
    s = re.sub(r'https?://[^\s<>\x00]+', bare, s)
    s = html.escape(s, quote=False)
    s = re.sub(r'&lt;(/?)mark&gt;', r'<\1mark>', s)   # the app's own highlight mark
    s = re.sub(r'\*\*(?=\S)(.+?)(?<=\S)\*\*', r'<strong>\1</strong>', s)
    s = re.sub(r'__(?=\S)(.+?)(?<=\S)__', r'<strong>\1</strong>', s)
    s = re.sub(r'(?<![\w*])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![\w*])', r'<em>\1</em>', s)
    s = re.sub(r'(?<![\w_])_(?=\S)([^_\n]+?)(?<=\S)_(?![\w_])', r'<em>\1</em>', s)
    return re.sub(r'\x00(\d+)\x00', lambda m: keep[int(m.group(1))], s)


ITEM = re.compile(r'^(\s*)([-*+]|\d{1,3}[.)])\s+(.*)$')
ROW = re.compile(r'^\s*\|.*\|\s*$')
RULE = re.compile(r'^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$')
cells = lambda line: [c.strip() for c in re.split(r'(?<!\\)\|', line.strip().strip('|'))]


def lists(lines):
    """Bullet and numbered lines (indent = depth) -> nested lists; a line with no mark carries on the item above."""
    out, stack = [], []   # stack: (indent, tag)
    for line in lines:
        m = ITEM.match(line)
        if not m:
            if out and line.strip():
                out[-1] = out[-1] + ' ' + inline(line.strip())
            continue
        ind, tag = len(m.group(1).replace('\t', '    ')), 'ol' if m.group(2)[0].isdigit() else 'ul'
        while stack and ind < stack[-1][0]:
            out.append('</li></%s>' % stack.pop()[1])
        if stack and ind == stack[-1][0] and tag != stack[-1][1]:
            out.append('</li></%s>' % stack.pop()[1])
        if not stack or ind > stack[-1][0]:
            out.append('<%s>' % tag)
            stack.append((ind, tag))
        else:
            out.append('</li>')
        out.append('<li>' + inline(m.group(3)))
    while stack:
        out.append('</li></%s>' % stack.pop()[1])
    return '\n'.join(out)


def body(text):
    lines, out, i = text.replace('\r\n', '\n').replace('\r', '\n').split('\n'), [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif re.match(r'^\s*(```|~~~)', line):   # a code block, kept as written
            mark, j = re.match(r'^\s*(```|~~~)', line).group(1), i + 1
            while j < len(lines) and not lines[j].strip().startswith(mark):
                j += 1
            out.append('<pre><code>%s</code></pre>' % html.escape('\n'.join(lines[i + 1:j])))
            i = j + 1
        elif re.match(r'^\s{0,3}#{1,6}\s', line):
            m = re.match(r'^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$', line)
            n = min(len(m.group(1)), 4)
            out.append('<h%d>%s</h%d>' % (n, inline(m.group(2)), n))
            i += 1
        elif re.match(r'^\s{0,3}([-*_])(\s*\1){2,}\s*$', line):
            out.append('<hr>')
            i += 1
        elif ROW.match(line) and i + 1 < len(lines) and RULE.match(lines[i + 1]) and '-' in lines[i + 1]:
            head, j, rows = cells(line), i + 2, []
            while j < len(lines) and ROW.match(lines[j]):
                rows.append(cells(lines[j]))
                j += 1
            out.append('<div class="tw"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (
                ''.join('<th>%s</th>' % inline(c) for c in head),
                ''.join('<tr>%s</tr>' % ''.join('<td>%s</td>' % inline(c) for c in (r + [''] * len(head))[:max(len(head), len(r))]) for r in rows)))
            i = j
        elif line.lstrip().startswith('>'):
            j = i
            while j < len(lines) and lines[j].lstrip().startswith('>'):
                j += 1
            out.append('<blockquote>%s</blockquote>' % body('\n'.join(re.sub(r'^\s*>\s?', '', l) for l in lines[i:j])))
            i = j
        elif ITEM.match(line):
            j = i + 1
            while j < len(lines) and (ITEM.match(lines[j]) or (lines[j].strip() and lines[j][:1] in ' \t')
                                      or (not lines[j].strip() and j + 1 < len(lines) and ITEM.match(lines[j + 1]))):
                j += 1
            out.append(lists(lines[i:j]))
            i = j
        else:
            j = i + 1
            while j < len(lines) and lines[j].strip() and not re.match(r'^\s*(```|~~~|#{1,6}\s|>)', lines[j]) and not ITEM.match(lines[j]) \
                    and not (ROW.match(lines[j]) and j + 1 < len(lines) and RULE.match(lines[j + 1])):
                j += 1
            out.append('<p>%s</p>' % '<br>'.join(inline(l.strip()) for l in lines[i:j]))
            i = j
    return '\n'.join(out)


def page(name, text):
    """The whole page. Its title is the file's first heading, else the file's name."""
    m = re.search(r'^\s{0,3}#\s+(.+?)\s*$', text, re.M)
    title = re.sub(r'[*_`]', '', m.group(1)) if m else re.sub(r'\.md$', '', name, flags=re.I)
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s</title><style>%s</style></head><body><main>\n%s\n</main></body></html>' % (html.escape(title), CSS, body(text)))
