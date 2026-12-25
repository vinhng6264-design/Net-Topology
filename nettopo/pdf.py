"""Xuất scene ra PDF vector, không cần trình duyệt hay drawio. Mỗi sơ đồ luôn nằm trọn một trang."""
import html, io, re, base64, threading
from html.parser import HTMLParser
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
from reportlab.lib.colors import HexColor as _Hex

MM = 72 / 25.4
SIZES = dict(A0=(841, 1189), A1=(594, 841), A3=(297, 420), A4=(210, 297))      # mm, còn lại là khổ gốc
LOCK = threading.Lock()
DIM = [False]


def HexColor(h):
    """màu; khi đang vẽ phần mờ thì pha với nền trắng"""
    if not DIM[0]:
        return _Hex(h)
    v = [round(255 - (255 - int(h[i:i + 2], 16)) * .13) for i in (1, 3, 5)]
    return _Hex('#%02x%02x%02x' % tuple(v))

FN = {(0, 0): 'NT', (1, 0): 'NTB', (0, 1): 'NTI', (1, 1): 'NTB'}


def fonts():
    if 'NT' not in pdfmetrics.getRegisteredFontNames():
        for n, f in (('NTB', 'Bold'), ('NTI', 'Italic'), ('NT', 'Regular')):
            pdfmetrics.registerFont(TTFont(n, str(Path(__file__).parent / 'fonts' / f'LiberationSans-{f}.ttf')))


def style(s):
    return dict(x.split('=', 1) if '=' in x else (x, '1') for x in s.split(';') if x)


class Doc(HTMLParser):
    """HTML con của nhãn -> danh sách khối: ('line', [run]) | ('gap', px) | ('row', [(rộng, [run])], cỡ chữ)"""
    def __init__(s, fs, col):
        super().__init__(convert_charrefs=True)
        s.st, s.out, s.cur, s.cells, s.w = [dict(b=0, i=0, s=fs, c=col)], [], [], None, None

    def flush(s, force=False):
        if s.cur or force:
            s.out.append(('line', s.cur, s.st[-1]['s']))
        s.cur = []

    def handle_starttag(s, t, at):
        at = dict(at)
        css = {k.strip(): v.strip() for k, v in (x.split(':', 1) for x in (at.get('style') or '').split(';') if ':' in x)}
        n = dict(s.st[-1], t=t)
        if t == 'br':
            if s.cells is not None:
                x = s.st[-1]
                return s.cur.append(('\n', FN[x['b'], x['i']], x['s'], x['c']))
            return s.flush(True)
        if t in ('b', 'strong'):
            n['b'] = 1
        if t in ('i', 'em'):
            n['i'] = 1
        if css.get('font-size', '').endswith('px'):
            n['s'] = float(css['font-size'][:-2])
        if re.match(r'^#[0-9a-fA-F]{6}$', css.get('color', '')):
            n['c'] = css['color']
        if t == 'p':
            s.flush()
            n['m'] = float((re.match(r'([\d.]+)px', css.get('margin', '')) or [0, 0])[1])
            s.out.append(('gap', n['m']))
        if t == 'tr':
            s.flush()
            s.cells = []
        if t == 'td':
            s.cur, s.w = [], float(at.get('width') or 0)
        s.st.append(n)

    def handle_endtag(s, t):
        if t == 'br' or not any(x.get('t') == t for x in s.st):
            return
        if t == 'p':
            s.flush()
            s.out.append(('gap', s.st[-1].get('m', 0)))
        if t == 'td' and s.cells is not None:
            s.cells.append((s.w, s.cur))
            s.cur = []
        if t == 'tr' and s.cells is not None:
            s.out.append(('row', s.cells, s.st[-1]['s']))
            s.cells = None
        while s.st.pop().get('t') != t:
            pass

    def handle_data(s, d):
        d = re.sub(r'\s+', ' ', d)
        if d and (d != ' ' or s.cur):
            x = s.st[-1]
            s.cur.append((d, FN[x['b'], x['i']], x['s'], x['c']))


W = {}


def width(t, f, z):
    k = (t, f)
    if k not in W:
        if len(W) > 200000:
            W.clear()
        W[k] = pdfmetrics.stringWidth(t, f, 1)
    return W[k] * z


def wrap(runs, mw):
    """ngắt dòng theo từ như trình duyệt -> [[(chữ, font, cỡ, màu, rộng)]]"""
    for k, r in enumerate(runs):
        if r[0] == '\n':
            return wrap(runs[:k], mw) + wrap(runs[k + 1:], mw)
    words, new = [], True         # mỗi từ là danh sách mảnh, có thể khác kiểu chữ
    for t, f, z, c in runs:
        for x in re.findall(r' |[^ \-]+-?|-', t):
            if x == ' ':
                words.append(None)
                new = True
            else:
                p = (x, f, z, c, width(x, f, z))
                if new or words[-1] is None or words[-1][-1][0].endswith('-'):
                    words.append([p])
                else:
                    words[-1].append(p)
                new = False
    L, cur, cw, sp = [], [], 0, False
    for w in words:
        if w is None:
            sp = bool(cur)
            continue
        ww = sum(p[4] for p in w)
        s = width(' ', w[0][1], w[0][2]) if sp else 0
        if cur and mw and cw + s + ww > mw + .5:
            L.append(cur)
            cur, cw, s = [], 0, 0
        if s:
            cur.append((' ', w[0][1], w[0][2], w[0][3], s))
        cur += w
        cw += s + ww
        sp = False
    return L + [cur] if cur or not L else L


def layout(v, fs, col, mw):
    """-> [(cao, [(lệch x, rộng ô, dòng, trong bảng)])]"""
    d = Doc(fs, col)
    d.feed(v)
    d.flush()
    out = []
    for b in d.out:
        if b[0] == 'gap':           # lề của hai đoạn liền nhau gộp làm một, như trình duyệt
            if out and not out[-1][1] and out[-1][2:]:
                out[-1] = (max(b[1], out[-1][0]), [], 1)
            else:
                out.append((b[1], [], 1))
        elif b[0] == 'line':
            for l in wrap(b[1], mw):
                out.append((1.2 * max([p[2] for p in l] or [b[2]]), [(0, None, l, False)]))
        else:
            tot = sum(w for w, _ in b[1])
            free = [k for k, (w, _) in enumerate(b[1]) if not w]
            ws = [w or max(20, (mw - tot) / len(free)) for w, _ in b[1]]
            x, cs = 0, []
            for w, (_, r) in zip(ws, b[1]):
                cs.append((x + 1, w - 2, wrap(r, w - 2)))
                x += w
            n = max(len(c[2]) for c in cs)
            for i in range(n):
                out.append((1.2 * b[2] + (2 if i == n - 1 else 0), [(x, w, l[i], True) for x, w, l in cs if i < len(l)]))
    return [(z[0], z[1]) for z in out]


def put(c, L, x, y, w, h, al, va):
    H = sum(a for a, _ in L)
    t = y if va == 'top' else y + h - H if va == 'bottom' else y + (h - H) / 2
    for a, seg in L:
        for dx, cw, l, tab in seg:
            lw = sum(p[4] for p in l)
            px = x + dx if tab or al == 'left' else x + w - lw if al == 'right' else x + (w - lw) / 2
            z = max([p[2] for p in l] or [0])
            base = t + 1.2 * z / 2 + z * .345
            k = 0
            while k < len(l):          # gộp các mảnh cùng kiểu
                j, s, q = k, '', 0
                while j < len(l) and l[j][1:4] == l[k][1:4]:
                    s += l[j][0]
                    q += l[j][4]
                    j += 1
                c.setFont(l[k][1], l[k][2])
                c.setFillColor(HexColor(l[k][3]))
                c.saveState()
                c.translate(px, base)
                c.scale(1, -1)
                c.drawString(0, 0, s)
                c.restoreState()
                px += q
                k = j
        t += a


def chevrons(P, fw, bi=0, step=3.6):
    """các mũi tên > dọc theo đường gấp khúc -> [[3 điểm]]; bi: lệch sang phải theo chiều đi"""
    out, left = [], step * fw / 2
    for (x, y), (u, v) in zip(P, P[1:]):
        n = ((u - x) ** 2 + (v - y) ** 2) ** .5
        if not n:
            continue
        a, b = (u - x) / n, (v - y) / n
        ox, oy = (-b * 2.4 * fw, a * 2.4 * fw) if bi else (0, 0)
        while left < n:
            cx, cy = x + a * left + ox, y + b * left + oy
            f = lambda s, t: (cx + a * s * fw - b * t * fw, cy + b * s * fw + a * t * fw)
            out.append([f(-.75, -1.45), f(.75, 0), f(-.75, 1.45)])
            left += step * fw
        left -= n
    return out


def hopnote(d, L):
    """thêm bảng ghi các hop dưới sơ đồ. L: kết quả resolve, kèm color. Bản web: hopnote trong app.js"""
    if not L:
        return d
    with LOCK:
        fonts()
    fs = max(14, d['w'] / 115)
    x, w, y, pad = d['w'] * .02, d['w'] * .96, d['h'] + fs, fs * .6
    B = [dict(x=x, y=y, w=w, h=fs * 1.6, v='<b>Traffic chiều đi</b>', s=f'text;align=left;fontSize={fs:.1f};fontColor=#1B2430')]
    y += fs * 1.8
    for r in L:
        col = r['color']
        H = [html.escape(' / '.join(q['s'] for q in s['names']) or s['text']) for s in r['stages']]
        v = f"<span style='color:{col}'><b> → </b></span>".join(H)
        h = sum(a for a, _ in layout(v, fs, '#1B2430', w - 2 * pad - 8)) + pad
        B.append(dict(x=x, y=y, w=fs * .3, h=h, v='', s=f'fillColor={col}'))
        B.append(dict(x=x + pad, y=y, w=w - pad, h=h, v=v, s=f'text;align=left;fontSize={fs:.1f};fontColor=#1B2430'))
        y += h + fs * .5
    return dict(d, b=d['b'] + B, h=round(y + fs * .5))


def draw(c, d, img):
    if any(x.get('o') for x in d['b']):           # khung bao, rồi phần mờ, rồi phần của flow vẽ đè lên
        frame = lambda x: 'o_' in x and not x.get('o')
        f = lambda o: dict(d, b=[{k: v for k, v in x.items() if k != 'o'} for x in d['b'] if bool(x.get('o')) == o and not frame(x)], i=[x for x in d['i'] if bool(x.get('o')) == o], e=[x for x in d['e'] if bool(x.get('o')) == o], g=[])
        draw(c, dict(d, b=[x for x in d['b'] if frame(x)], i=[], e=[], g=[]), img)
        DIM[0] = True
        try:
            draw(c, f(True), img)
        finally:
            DIM[0] = False
        draw(c, f(False), img)
        for q in d.get('g', []):
            w = max(22, 9 * len(q['t']) + 8)
            c.setFillColor(HexColor(q['c']))
            c.roundRect(q['x'] - 11, q['y'] - 13, w, 22, 11, 0, 1)
            put(c, layout(f"<b>{q['t']}</b>", 12, '#FFFFFF', 0), q['x'] - 11, q['y'] - 13, w, 22, 'center', 'middle')
        return
    ok = lambda v: re.match(r'^#[0-9a-fA-F]{6}$', v or '')
    for b in d['b']:
        s = style(b['s'])
        x, y, w, h = b['x'], b['y'], b['w'], b['h']
        fs, col = float(s.get('fontSize', 12)), s.get('fontColor') if ok(s.get('fontColor')) else '#1B2430'
        c.setLineWidth(float(s.get('strokeWidth', 1)))
        c.setDash([3, 3] if s.get('dashed') == '1' else [])
        fill, stroke = ok(s.get('fillColor')), ok(s.get('strokeColor')) and 'text' not in s
        if stroke:
            c.setStrokeColor(HexColor(s['strokeColor']))
        if 'swimlane' in s:
            c.setFillColor(HexColor('#FFFFFF'))
            c.rect(x, y, w, h, 1 if stroke else 0, 1)
            if fill:
                c.setFillColor(HexColor(s['fillColor']))
                c.rect(x, y, w, 22, 1 if stroke else 0, 1)
            c.setDash([])
            v = b['v'] if '<b>' in b['v'] or s.get('fontStyle') != '1' else f"<b>{b['v']}</b>"
            put(c, layout(v, fs, col, 0), x + 6, y, w - 12, 22, s.get('align', 'center'), 'middle')
            continue
        if fill or stroke:
            if fill:
                c.setFillColor(HexColor(s['fillColor']))
            c.roundRect(x, y, w, h, 4 if stroke else 0, 1 if stroke else 0, 1 if fill else 0)
        c.setDash([])
        if b['v']:
            g = lambda k, z=0: float(s.get(k, z))
            l, r, t, u = g('spacingLeft') + g('spacing', 3), g('spacingRight') + 3, g('spacingTop') + g('spacing', 2), g('spacingBottom') + 2
            put(c, layout(b['v'], fs, col, w - l - r), x + l, y + t, w - l - r, h - t - u, s.get('align', 'center'), s.get('verticalAlign', 'middle'))
    for e in d['e']:
        c.setStrokeColor(HexColor(e['c']))
        c.setLineWidth(e['w'])
        if e.get('fl'):
            fw = max(2.4, d['w'] / 1280)
            c.setDash([])
            c.setLineCap(1)
            c.setLineJoin(1)
            c.setLineWidth(fw * .85)
            for q in chevrons(e['p'][::-1] if e.get('rv') else e['p'], fw, e.get('bi'), 6 if e['fl'] == 2 else 3.6):
                p = c.beginPath()
                p.moveTo(*q[0])
                p.lineTo(*q[1])
                p.lineTo(*q[2])
                c.drawPath(p)
            c.setLineCap(0)
            c.setLineJoin(0)
            continue
        c.setDash([6, 5] if e['d'] else [])
        p = c.beginPath()
        p.moveTo(*e['p'][0])
        for q in e['p'][1:]:
            p.lineTo(*q)
        c.drawPath(p)
    c.setDash([])
    for i in d['i']:
        k = img(i['k'], i['z'] <= 26)
        if k:
            r, im = k
            w, h = (i['z'], i['z'] / r) if r >= 1 else (i['z'] * r, i['z'])
            c.saveState()
            if i['d'] or DIM[0]:
                c.setFillAlpha(.13 if DIM[0] else .4)
            c.translate(i['x'] + (i['z'] - w) / 2, i['y'] + (i['z'] + h) / 2)
            c.scale(1, -1)
            c.drawImage(im, 0, 0, w, h, mask='auto')
            c.restoreState()
    for e in d['e']:
        P = e['p']
        sg = [((P[k + 1][0] - P[k][0]) ** 2 + (P[k + 1][1] - P[k][1]) ** 2) ** .5 for k in range(len(P) - 1)]
        for t, pos in e['l']:
            q, k = (pos + 1) / 2 * sum(sg), 0
            while k < len(sg) - 1 and q > sg[k]:
                q -= sg[k]
                k += 1
            f = q / sg[k] if sg[k] else 0
            x, y = P[k][0] + (P[k + 1][0] - P[k][0]) * f, P[k][1] + (P[k + 1][1] - P[k][1]) * f
            L = layout(t, e['f'], '#1B2430', 0)
            w = max([sum(p[4] for p in z[2]) for _, sg_ in L for z in sg_] or [0])
            h = sum(a for a, _ in L)
            c.saveState()
            c.translate(x, y)
            if e['r']:
                c.rotate(-90)
            ox = 2 if e['al'] == 'left' and not e['r'] else -w / 2
            c.setFillColor(HexColor('#FFFFFF'))
            c.rect(ox, -h / 2, w, h, 0, 1)
            put(c, L, ox, -h / 2, w, h, 'left' if e['al'] == 'left' else 'center', 'middle')
            c.restoreState()


def pdf(pages, icons, size='', title='Topology'):
    """pages: [Page]; size: '' là khổ gốc (1 px = 1/96 inch), hoặc A0/A1/A3/A4 và tự chọn ngang hay dọc"""
    with LOCK:
        fonts()
        cache = {}

        def img(k, small):
            k = k + ('_s' if small else '')
            if k not in cache:
                q = icons.get(k) or icons.get('server')
                cache[k] = (q['r'], ImageReader(io.BytesIO(base64.b64decode(q['b'])))) if q else None
            return cache[k]
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pageCompression=1)
        c.setTitle(title)
        c.setCreator('Net Topo')
        for n, p in enumerate(pages):
            d = p if isinstance(p, dict) else p.json()
            if size in SIZES:
                a, b = SIZES[size]
                W_, H_ = (max(a, b) * MM, min(a, b) * MM) if d['w'] >= d['h'] else (min(a, b) * MM, max(a, b) * MM)
                m = 7 * MM
                z = min((W_ - 2 * m) / d['w'], (H_ - 2 * m) / d['h'])
            else:
                z, W_, H_ = .75, d['w'] * .75, d['h'] * .75
            c.setPageSize((W_, H_))
            c.bookmarkPage(f'p{n}')
            c.addOutlineEntry(d['name'] or 'Topology', f'p{n}')
            c.translate((W_ - d['w'] * z) / 2, H_ - (H_ - d['h'] * z) / 2)
            c.scale(z, -z)
            draw(c, d, img)
            c.showPage()
        c.save()
        return buf.getvalue()
