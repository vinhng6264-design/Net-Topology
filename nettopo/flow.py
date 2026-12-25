"""Flow traffic do người dùng khai báo (danh sách node/IP theo thứ tự, hoặc kết quả traceroute) -> vẽ chồng lên sơ đồ.
Không tính định tuyến: chỉ nhận ra thiết bị theo tên/IP và nối các chặng bằng link vật lý có trong topology."""
import collections, copy, ipaddress, re
from .analyze import exv, CNET
from .inventory import ipname
from .parser import natkey, clean

COLORS = ['#16953F', '#E30613', '#7B2CBF', '#E8720C', '#8A6D00', '#C2185B']     # flow mặc định màu xanh lá; mọi flow vẽ nét đứt
IPRE = re.compile(r'(?<![\d.])\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(?![\d.])')
up = lambda z: not z['down'] and not z['port'].startswith(('mgmt', 'Mg')) and not z['nport'].startswith(('mgmt', 'Mg'))


def canon(x):
    """'NX93180_LEAF_03' -> 'nx 93180 leaf 3': bỏ dấu ngăn cách, bỏ số 0 đứng đầu"""
    return ' '.join(str(int(t)) if t.isdecimal() else t for t in re.findall(r'[^\W\d_]+|\d+', x.lower()))


def score(names, raw, qc, toks):
    """0 là khớp nhất, None là không khớp"""
    b = None
    for x in names:
        c = canon(x)
        r = 0 if f' {qc} ' in f' {c} ' else 1 if raw in x.lower() or re.sub(r'[\W_]', '', raw) in re.sub(r'[\W_]', '', x.lower()) else 2 if qc in c else 3 if all(t in c for t in toks) else None
        if r is not None and (b is None or r < b):
            b = r
    return b


class Index:
    def __init__(s, A):
        s.A, s.own, s.host, s.svi = A, collections.defaultdict(list), collections.defaultdict(list), []
        for h, d in A.D.items():
            for i, e in d['intf'].items():
                for a in e.get('ip', []):
                    try:
                        q = ipaddress.ip_interface(a)
                    except ValueError:
                        continue
                    s.own[str(q.ip)].append((h, i, e.get('vrf', ''), bool(e.get('any'))))
                    if not e.get('any') and i.startswith('Vlan') or '.' in i or i.startswith(('Po', 'Eth')):
                        s.svi.append((q.network, h, i))
                for a in e.get('vip', []):
                    s.own[a].append((h, i, e.get('vrf', ''), False))
        for n in A.nodes:
            if ipname(n):
                s.host[ipname(n)].append(n)

    def behind(s, ip):
        """IP nằm trong dải kết nối của một interface: thiết bị ngoài fabric nối qua VLAN/cổng đó"""
        out = {}
        for net, h, i in s.svi:
            if net.prefixlen < 28 or ipaddress.ip_address(ip) not in net:
                continue
            for z in s.A.access(h):
                if not up(z) or z['nbr'] in s.A.D:
                    continue
                po = 'Po' + z['po'] if z['po'] else z['port']
                e = s.A.D[h]['intf'].get(po, {})
                if int(i[4:]) in exv(e.get('vlans', '')) if i.startswith('Vlan') else po == i.split('.')[0] or z['port'] == i.split('.')[0]:
                    out[z['nbr']] = f"{ip} nối qua {i} của {s.A.short(h)}"
        fw = {n: t for n, t in out.items() if s.A.nodes[n]['role'] in ('firewall', 'lb', 'ips', 'waf')}
        return fw or out

    def name(s, t):
        A, raw, qc = s.A, t.lower(), canon(t)
        for f in (lambda n: n.lower() == raw, lambda n: A.short(n).lower() == raw, lambda n: canon(A.short(n)) == qc):
            L = [n for n in A.nodes if f(n)]
            if L:
                return L
        if len(raw) < 2 or not qc:
            return []
        R = collections.defaultdict(list)
        for n in A.nodes:
            k = score((n, A.short(n)), raw, qc, qc.split())
            if k is not None:
                R[k].append(n)
        return R[min(R)] if R else []


def index(A):
    if not hasattr(A, '_ix'):
        A._ix = Index(A)
    return A._ix


def parse(text):
    """-> [[các node/IP cùng một chặng]]; None trong danh sách là chặng không trả lời"""
    text = text[:200000]
    L = [x for x in text.replace('\r', '').split('\n') if x.strip()]
    tr = [x for x in L if re.match(r'^\s*\d{1,2}[\s.:|]+\S', x) and (IPRE.search(x) and re.search(r'\bms(ec)?\b|\*', x) or re.search(r'\*\s+\*', x))]
    if tr:
        pre = [clean(x) for x in L[:L.index(tr[0])] if len(x) < 80 and not re.search(r'trac(e|ing)|hops|over a max|[#$>]', x, re.I)]     # dòng ghi thêm phía trên: node nguồn
        return [[x] for x in pre] + [list(dict.fromkeys(IPRE.findall(re.sub(r'^\s*\d{1,2}[\s.:|]+', '', x)))) or None for x in tr], True
    out = []
    for x in L:
        for h in re.split(r'\s*(?:->|=>|→|>|,|;)\s*', x.strip()):
            h = re.sub(r'^\d{1,2}[.)]\s+', '', h.strip())
            if h:
                out.append(None if re.fullmatch(r'[*\s]+', h) else [clean(q) for q in re.split(r'\s*(?:/(?!\d)|\||\+|&)\s*', h) if clean(q)])
    return out[:60], False


def resolve(A, text):
    X = index(A)
    hops, tr = parse(text)
    if not any(hops):
        raise ValueError('Nhập ít nhất một node hoặc IP, mỗi chặng một dòng')
    S, warn, miss = [], [], 0
    for k, h in enumerate(hops):
        if h is None:
            miss += 1
            continue
        nodes, det, cand = [], [], []
        for t in h:
            m = re.fullmatch(r'(\d{1,3}(?:\.\d{1,3}){3})(?:/\d+)?', t)
            if m:
                ip = m[1]
                try:
                    ipaddress.ip_address(ip)
                except ValueError:
                    raise ValueError(f'IP {ip} không hợp lệ')
                o = X.own.get(ip, [])
                hs = list(dict.fromkeys(q[0] for q in o))
                if o and any(q[3] for q in o) and len(hs) > 2:
                    cand += hs
                    det.append(f'{ip}: gateway anycast {o[0][1]}')
                elif o:
                    nodes += hs
                    det.append(f"{ip}: {o[0][1]}" + (f", VRF {o[0][2]}" if o[0][2] else ''))
                elif X.host.get(ip):
                    nodes += X.host[ip]
                    det.append(f'{ip}: nhận ra theo tên')
                else:
                    b = X.behind(ip)
                    nodes += b
                    det.append(next(iter(b.values())) if b else ip)
            else:
                L = X.name(t)
                if not L:
                    raise ValueError(f'Không tìm thấy thiết bị "{t}" ở chặng {k + 1}')
                if len(L) > 1:
                    raise ValueError(f'"{t}" ở chặng {k + 1} khớp {len(L)} thiết bị: ' + ', '.join(A.short(n) for n in sorted(L, key=natkey)[:6]) + ('…' if len(L) > 6 else '') + '. Ghi rõ hơn.')
                nodes += L
        S.append(dict(nodes=list(dict.fromkeys(nodes)), cand=cand, det=det + ([f'{miss} chặng trước đó không trả lời'] if miss else []), text=' / '.join(h), auto=False))
        miss = 0
    if miss:
        warn.append(f'{miss} chặng cuối không trả lời')
    # gateway anycast: chọn leaf nối với chặng liền trước hoặc liền sau
    for k, s in enumerate(S):
        if s['cand'] and not s['nodes']:
            for j in (k - 1, k + 1):
                if 0 <= j < len(S) and S[j]['nodes'] and A.nodes[S[j]['nodes'][0]]['role'] not in CNET:
                    near = {z['nbr'] for n in S[j]['nodes'] for z in A.adj[n] if up(z)}
                    s['nodes'] = [n for n in s['cand'] if n in near]
                    if s['nodes']:
                        break
            if not s['nodes']:
                warn.append(f"{s['text']} là gateway có trên {len(set(s['cand']))} leaf. Thêm tên server hoặc leaf ở chặng bên cạnh để biết leaf nào.")
    out = []
    for s in S:
        if out and s['nodes'] and set(s['nodes']) == set(out[-1]['nodes']):        # cùng thiết bị, gộp
            out[-1]['det'] += s['det']
            continue
        a, b = out[-1]['nodes'] if out else [], s['nodes']
        if a and b and not any(z['nbr'] in b and not z['port'].startswith('mgmt') for n in a for z in A.adj[n]):
            for p in (layers(A, a, b) or [])[1:-1]:
                out.append(dict(nodes=p, det=['Tự thêm: thiết bị nằm giữa hai chặng'], text='', auto=True))
        out.append(s)
    segs = []
    for a, b in zip(out, out[1:]):
        Z = [dict(id=z['id'], a=n, ap=z['port'], b=z['nbr'], bp=z['nport'], down=z['down']) for n in a['nodes'] for z in A.adj[n] if z['nbr'] in b['nodes'] and not z['port'].startswith('mgmt') and not z['nport'].startswith('mgmt')]
        ok = [z for z in Z if not z['down']]
        if Z and not ok:
            warn.append(f"Mọi link giữa {A.short(a['nodes'][0])} và {A.short(b['nodes'][0])} đang down")
        elif a['nodes'] and b['nodes'] and not Z:
            warn.append(f"Không thấy link nào giữa {A.short(a['nodes'][0])} và {A.short(b['nodes'][0])} trong log, vẽ nét đứt")
        segs.append(ok or Z)
    for s in out:
        if not s['nodes'] and not s.get('cand'):
            warn.append(f"{s['text']} không có trong log, vẽ thành ô riêng")
    return dict(trace=tr, warn=list(dict.fromkeys(warn)), segs=segs, stages=[dict(nodes=s['nodes'], text=s['text'], det=s['det'], auto=s['auto'], names=[dict(n=n, s=A.short(n), role=A.nodes[n]['role']) for n in s['nodes']]) for s in out])


def layers(A, a, b, cap=6):
    """mọi đường vật lý ngắn nhất giữa hai chặng, theo lớp"""
    dist, q = {n: 0 for n in a}, collections.deque(a)
    while q:
        n = q.popleft()
        if dist[n] < cap and n not in b:
            for z in A.adj[n]:
                if up(z) and not z['peer'] and z['nbr'] not in dist:
                    dist[z['nbr']] = dist[n] + 1
                    q.append(z['nbr'])
    T = [n for n in b if n in dist]
    if not T:
        return None
    k = min(dist[n] for n in T)
    L = [[n for n in T if dist[n] == k]]
    for j in range(k - 1, -1, -1):
        L.append(sorted({z['nbr'] for n in L[-1] for z in A.adj[n] if up(z) and not z['peer'] and dist.get(z['nbr']) == j}, key=natkey))
    return L[::-1]


def overlay(d, flows, A):
    """d: scene json; flows: [(kết quả resolve, màu)] -> scene mới: phần ngoài flow có cờ o (mờ), link của flow tô màu, thêm ô cho node không có trong trang"""
    d = copy.deepcopy(d)
    own = lambda x: set((x.get('n') or x.get('o_') or '').split('|')) - {''}
    keep = {n for r, _ in flows for s in r['stages'] for n in s['nodes']}
    for b in d['b']:
        if not own(b) & keep and not (b['y'] < 60 and 'text' in b['s']):
            b['o'] = 1
    for i in d['i']:
        if not own(i) & keep:
            i['o'] = 1
    base = [dict(e, o=1) for e in d['e']]
    pos, hot, extra = {}, [], []
    for b in d['b']:
        for n in (b.get('n') or '').split('|'):
            if n and n not in pos:
                pos[n] = b
    H = max([b['y'] + b['h'] for b in d['b']] + [0])
    for f, (r, col) in enumerate(flows):
        St = r['stages']
        key = lambda k: [n if n in pos else n for n in St[k]['nodes']] or [f"?{St[k]['text']}"]
        todo = [k for k in range(len(St)) if any(n not in pos for n in key(k))]
        for _ in range(len(St) + 1):          # đặt ô cho node chưa có trong trang, cạnh chặng đã có vị trí
            for k in list(todo):
                nb = [pos[n] for j in (k - 1, k + 1) if 0 <= j < len(St) for n in key(j) if n in pos]
                if not nb and len(todo) < len(St):
                    continue
                cx = sum(b['x'] + b['w'] / 2 for b in nb) / len(nb) if nb else d['w'] / 2
                top = bool(nb) and min(b['y'] for b in nb) < H * .35
                y = min(b['y'] for b in nb) - 120 if top else (max(b['y'] + b['h'] for b in nb) + 62 if nb else H + 40)
                N = [n for n in key(k) if n not in pos]
                for q, n in enumerate(N[:6]):
                    x = cx - len(N[:6]) * 125 + q * 250 + 5
                    while any(abs(e['x'] - x) < 245 and abs(e['y'] - y) < 74 for e in extra):
                        x += 250
                    real = n in A.nodes
                    role = A.nodes[n]['role'] if real else ''
                    t = A.short(n) if real else n[1:]
                    b = dict(x=round(x, 1), y=round(y, 1), w=240, h=64, n=n if real else None, x_=1, v=f"<b style='font-size:{min(14, 300 / max(len(t), 1)):.1f}px'>{t}</b><br><span style='font-size:11px'>{ipname(n) if real else 'không có trong log'}</span>",
                             s=f"rounded=1;html=1;whiteSpace=wrap;fillColor=#FFFFFF;strokeColor={col};strokeWidth=2;fontSize=13;fontColor=#1B2430;" + (f'spacingLeft=52;align=left;' if real else 'align=center;dashed=1;'))
                    extra.append(b)
                    pos[n] = b
                    if real:
                        d['i'].append(dict(x=b['x'] + 6, y=b['y'] + 10, z=44, k=role, d=False, n=n))
                todo.remove(k)
        # link
        for k in range(len(St) - 1):
            ids = {z['id'] for z in r['segs'][k]}
            a, b = set(key(k)), set(key(k + 1))
            hit, seen = False, set()
            for e in d['e']:
                ea, eb = set((e.get('a') or '').split('|')) - {''}, set((e.get('b') or '').split('|')) - {''}
                if not ea or not eb or ea & eb and e.get('k') is None:
                    continue
                fw, bw = bool(ea & a and eb & b), bool(ea & b and eb & a)
                if (e.get('k') in ids) if e.get('k') is not None else (fw or bw):
                    q = dict(e, c=col, w=max(e['w'] * 2, 4), fl=1, rv=0 if fw else 1, p=[(x + 5 * f, y) for x, y in e['p']], d=False)
                    hot.append(q)
                    hit = True
                    seen |= {(x, y) for x in ea | eb for y in ea | eb}
            for x in key(k):
                for y in key(k + 1):
                    if (x, y) in seen or x not in pos or y not in pos:
                        continue
                    zz = [z for z in r['segs'][k] if (z['a'], z['b']) == (x, y)]
                    if not zz and hit and x in A.nodes and y in A.nodes:
                        continue
                    if not zz and x in A.nodes and y in A.nodes and r['segs'][k]:
                        continue
                    A_, B_ = pos[x], pos[y]
                    ca, cb = A_['x'] + A_['w'] / 2, B_['x'] + B_['w'] / 2
                    if A_['y'] + A_['h'] <= B_['y']:
                        P = [(ca, A_['y'] + A_['h']), (cb, B_['y'])]
                    elif B_['y'] + B_['h'] <= A_['y']:
                        P = [(ca, A_['y']), (cb, B_['y'] + B_['h'])]
                    else:
                        g = ca < cb
                        P = [(A_['x'] + (A_['w'] if g else 0), A_['y'] + A_['h'] / 2), (B_['x'] + (0 if g else B_['w']), B_['y'] + B_['h'] / 2)]
                    pr = lambda q: ', '.join(dict.fromkeys(z[q] for z in zz if z[q] and '.' not in z[q]))[:30]
                    hot.append(dict(p=[(round(u + 5 * f, 1), round(v, 1)) for u, v in P], c=col, w=4, d=False, f=10, l=[(t, p) for t, p in ((pr('ap'), -.55), (pr('bp'), .55)) if t], r=False, al='', k=None, fl=1 if zz else 2, rv=0))
        # số thứ tự chặng
        num = collections.defaultdict(list)
        for k in range(len(St)):
            for n in key(k):
                if n in pos:
                    num[id(pos[n])].append((k + 1, pos[n]))
        for L in num.values():
            b = L[0][1]
            t = ', '.join(dict.fromkeys(str(k) for k, _ in L))
            d.setdefault('g', []).append(dict(x=b['x'] + 22 * f, y=b['y'], t=t, c=col))
    way = collections.defaultdict(set)          # link đi cả hai chiều: tách thành hai làn
    for e in hot:
        way[frozenset((e['p'][0], e['p'][-1]))].add(e['p'][0] if not e['rv'] else e['p'][-1])
    once = set()
    for e in hot:
        k = frozenset((e['p'][0], e['p'][-1]))
        e['bi'] = int(len(way[k]) > 1)
        q = (k, e['p'][0] if not e['rv'] else e['p'][-1])
        e['dup'] = q in once
        once.add(q)
    hot = [e for e in hot if not e.pop('dup')]
    d['e'] = base + hot
    d['b'] += extra
    # dời toàn bộ nếu ô thêm vào vượt mép
    mx, my = min([0] + [b['x'] - 30 for b in extra]), min([0] + [b['y'] - 30 for b in extra])
    if mx < 0 or my < 0:
        for L in (d['b'], d['i'], d.get('g', [])):
            for b in L:
                b['x'] -= mx
                b['y'] -= my
        for e in d['e']:
            e['p'] = [(x - mx, y - my) for x, y in e['p']]
    d['w'] = round(max(d['w'] - mx, max([b['x'] + b['w'] + 40 for b in extra] + [0])))
    d['h'] = round(max(d['h'] - my, max([b['y'] + b['h'] + 40 for b in extra] + [0])))
    for b in d['b']:
        b.pop('x_', None)
    return d
