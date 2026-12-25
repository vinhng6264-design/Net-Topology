"""Sinh các trang topology từ Topo."""
import re, math, ipaddress, collections
from .scene import Page, C, T, SPC, port, LEG_UP, LEG_DOWN
from .parser import natkey
from .analyze import exv, split_desc

OK, NO = C['ok'], C['warn']


def rng(L):
    """['Eth1/1','Eth1/2'] -> Eth1/1-2"""
    if len(L) == 1:
        return L[0]
    m = [re.match(r'^(.*?)(\d+)$', z) for z in L]
    if not all(m) or len({z.group(1) for z in m}) > 1:
        return ', '.join(L)
    n = [int(z.group(2)) for z in m]
    r, st, pv = [], n[0], n[0]
    for z in n[1:] + [None]:
        if z is not None and z == pv + 1:
            pv = z
            continue
        r.append(f'{st}-{pv}' if pv > st else f'{st}')
        st = pv = z
    pre = m[0].group(1)
    return pre + (', ' + re.sub(r'^\D+', '', pre)).join(r)


def rp(z):
    return re.sub(r'_To_.*$', '', z['nport']) + ('' if z['src'] == 'lldp' else '*') if z['nport'] else ''


def fit(t, w, fs):
    """tên dài hơn khung thì thu nhỏ chữ cho vừa"""
    z = min(fs, (w - 8) / max(1, len(t)) / .7)
    return f"<b>{t}</b>" if z >= fs else f"<b style='font-size:{z:.1f}px'>{t}</b>"


def lab(z, t):
    """nhãn cổng; cổng down có thêm lý do, chữ đỏ"""
    if not z.get('down'):
        return t
    if re.match(r'^([0-9a-f]{4}\.){2}', t):     # MAC dài, chỉ cần lý do
        t = ''
    return f"<span style='color:{C['down']}'>{(t + ' ' + z['down']).strip()}</span>"


def peer31(a):
    i = ipaddress.ip_interface(a)
    if i.network.prefixlen < 30:
        return '?'
    return next((f'{x}/{i.network.prefixlen}' for x in (i.network if i.network.prefixlen == 31 else i.network.hosts()) if x != i.ip), '?')


class Builder:
    def __init__(b, A, name='', stamp=''):
        b.A, b.nm, b.stamp = A, name, stamp
        b.fcol = {}
        k = 0
        for f, g in A.families.items():
            if g['role'] == 'leaf':
                b.fcol[f] = ['leaf', 'leaf2', 'leaf3'][k % 3]
                k += 1
            else:
                b.fcol[f] = g['role']
        b.leaf = [f for f, g in A.families.items() if g['role'] == 'leaf' and any(n in A.fabric for t in g['pairs'] for n in t)]
        b.bord = [t for f, g in A.families.items() if f not in b.leaf for t in g['pairs'] if any(n in A.fabric for n in t)]
        b.other = [t for f, g in A.families.items() if f not in b.leaf for t in g['pairs'] if not any(n in A.fabric for n in t)]
        # tổng quan và Spine-Leaf bỏ các cặp leaf mà cả hai con chưa có log; chưa leaf nào có log thì vẽ hết để trang không trống
        L = [n for f in b.leaf for t in A.families[f]['pairs'] for n in t]
        some = any(b.log(n) for n in L)
        b.shown = {f: P for f in b.leaf if (P := [t for t in A.families[f]['pairs'] if not some or any(b.log(n) for n in t)])}
        b.nhide = len(L) - sum(len(t) for P in b.shown.values() for t in P)

    log = lambda b, n: b.A.nodes[n]['log']
    role = lambda b, n: b.A.nodes[n]['role']
    s = lambda b, n: b.A.short(n)

    def ck(b, n):
        return 'spine' if n in b.A.spines else b.fcol.get(b.A.famno(n)[0], b.role(n))

    def site(b, n):
        m = re.match(r'^([A-Z]{3}\d{4})[._-](?:([A-D]\d\d)[._-])?', n)
        return (m.group(1), m.group(2) or '') if m else ('', b.A.nodes[n]['rack'])

    def mg(b, n):
        return b.A.ip(n, 'mgmt0').split('/')[0]

    def ptitle(b, t):
        return t + (f': {b.nm}' if b.nm else '')

    # ================= tổng quan vật lý
    def overview(b):
        A = b.A
        if not A.spines:
            return b.generic()
        nf = sum(len(A.adj[s]) for s in A.spines) - sum(len(A.mgmt(s)) for s in A.spines)
        p = Page('01 VL Tổng quan', b.ptitle('TOPOLOGY VẬT LÝ TỔNG QUAN'), f'{len(A.spines)} Spine, {len(A.fabric)} thiết bị Leaf/Service/BGW, {nf} link fabric. Mỗi link ghi cổng ở hai đầu: đầu trên là cổng Spine, đầu dưới là cổng leaf. ' + (f'Không vẽ {b.nhide} Leaf chưa có log. ' if b.nhide else '') + b.stamp, 'overview')
        PG, x0, IW, IB = 6, 60, 270, 240
        rows = list(b.shown.items())
        BW, BG, BH = 258, 150, 104
        ext = [b.extgroups(t) for t in b.bord]
        # nhóm có hơn 4 thiết bị ngoài fabric thì xếp so le hai hàng, dây của hàng trên đi qua khe của hàng dưới
        zig = [len(x) > 4 for x in ext]
        step = [IW / 2 if z else IW for z in zig]
        wb = [max((len(x) - 1) * w + IB, 2 * BW + BG + 40) + 80 for x, w in zip(ext, step)]
        np, fg = sum(len(r) for _, r in rows), 50 * max(len(rows) - 1, 0)
        TW = max(np * 98 + fg, sum(wb), 1700)
        PIT = max(98, min(150, (TW - fg) / max(np, 1)))       # ít leaf thì ô leaf to ra cho vừa bề ngang
        LWD = min(64, (PIT - PG - 8) / 2)
        z = LWD / 42
        IC, FS, FT = min(LWD - 4, 54), min(14, 10 * z), min(10, 7 * z)
        LH = IC + 2.4 * (FS + FT) + 16
        hl = lambda g: 11.5 * sum(l.count('<br>') + 1 for l in g['lines'][:8]) + (11.5 if len(g['lines']) > 8 else 0)
        rowh = [max([hl(g) for x, z in zip(ext, zig) for n, g in enumerate(x) if (z and n % 2) == q] or [0]) for q in (0, 1)]
        YE = [170, 170 + (64 + rowh[0] + 60 if any(zig) else 0)]
        YT = max(YE[0] + rowh[0], YE[1] + rowh[1]) + 64 + 34
        YB = YT + 130
        YS = YB + 400
        YW, YL = YS + 390, YS + 510
        plen = lambda P: [math.dist(P[n], P[n + 1]) for n in range(len(P) - 1)]

        def rel(P, d, end=False):
            t = sum(plen(P)) or 1
            return (1 - 2 * d / t) if end else (2 * d / t - 1)
        NS = len(A.spines)
        SW = min(520, TW / NS - 60)
        sx, sb = {}, {}
        for n, S in enumerate(A.spines):
            sx[S] = x0 + TW * ((n + 1) / (NS + 1) if NS != 2 else (.335, .665)[n])
            m = A.mgmt(S)
            sb[S] = p.box(sx[S] - SW / 2, YS, SW, 96, f"<b style='font-size:18px'>{b.s(S)}</b><br>{S}<br>" + (f"mgmt0 {b.mg(S)}" + (f" ↔ {b.s(m[0]['nbr'])} {m[0]['nport']}" if m else '') if b.log(S) else '<i>chưa có log</i>'), SPC[n % 4], T['spine'], 12, 'strokeWidth=2.5;spacingLeft=96;align=left;', node=S)
            p.icon(sb[S], 10, 8, 80, 'spine')
        # leaf
        tot = sum(len(t) for _, r in rows for t in r)
        used = sum(len(r) for _, r in rows) * PIT + 50 * max(len(rows) - 1, 0)
        x, nn = x0 + (TW - used) / 2, 0
        for f, prs in rows:
            gx, cc = x, b.fcol[f]
            p.v(gx - 10, YL - 14, len(prs) * PIT + 12, LH + 114, '', f'rounded=1;arcSize=6;absoluteArcSize=1;fillColor={T[cc]};strokeColor={C[cc]};html=1;')
            for t in prs:
                ids = []
                for q, k in enumerate(t):
                    lx, lg = x + q * (LWD + PG), b.log(k)
                    st, rk = b.site(k)
                    fa, no = A.famno(k)
                    i = p.box(lx, YL, LWD, LH, f"<b>{fa.split('_')[0][:5]}<br>{no:02d}</b><br><span style='font-size:{FT:.1f}px'>{st}<br>{rk or '&nbsp;'}</span>", C[cc] if lg else C['none'], '#FFFFFF' if lg else T['none'], round(FS, 1), f'verticalAlign=top;spacingTop={IC + 4:.0f};' + ('' if lg else 'dashed=1;'), node=k)
                    p.icon(i, (LWD - IC) / 2, 3, IC, 'leaf', not lg)
                    ids.append(i)
                    U = sorted(A.uplinks(k), key=lambda z: (A.spines.index(z['nbr']), natkey(z['port'])))
                    for m, u in enumerate(U):
                        S = u['nbr']
                        cx = lx + LWD * (m + .5) / len(U)
                        fr = .03 + .94 * (nn + .5) / tot
                        P = [(sx[S] - SW / 2 + fr * SW, YS + 96), (cx, YW), (cx, YL)]
                        p.e(sb[S], i, fr, 1, (cx - lx) / LWD, 0, w=.9, **port(u), pts=[(cx, YW)], labs=[(u['nport'], rel(P, 88, True)), (u['port'], rel(P, 30, True))] if len(U) < 4 else [], fs=round(min(11, 9 * z), 1), lst='horizontal=0;', link=u['id'])
                    nn += 1
                v = A.info(t)
                if v:
                    p.e(ids[0], ids[1], 1, .25, 0, .25, w=2.4, **(b.peer(v) if v['sure'] else dict(col='#C9CFD4', dash=True)))
                    p.text(x - 4, YL + LH + 3, 2 * LWD + PG + 8, 34, (f"vPC {v['dom']}<br>" + ('Fabric Peering' if v['virt'] else rng([z[0] for z in v['links']]) if v['links'] else '')) if v['sure'] else 'cặp suy đoán', round(min(10, 8 * z), 1), C['peer'] if v['sure'] else '#7A848C', 'center')
                x += PIT
            nl = sum(not b.log(k) for t in A.families[f]['pairs'] for k in t)
            al = sum(len(t) for t in A.families[f]['pairs'])
            hid = al - sum(len(t) for t in prs)
            p.text(gx - 10, YL + LH + 42, len(prs) * PIT + 12, 24, f'<b>{f}: {al} thiết bị</b>', 18, C[cc], 'center')
            p.text(gx - 10, YL + LH + 67, len(prs) * PIT + 12, 26, f'{al - nl} có log' + (f', {nl} chưa có log ' + ('(viền đứt)' if not hid else '(không vẽ)' if hid == nl else f'(không vẽ {hid})') if nl else ''), 12, '#4A5560', 'center')
            x += 50
        # border
        gap = (TW - sum(wb)) / max(len(b.bord), 1)
        X = x0
        seq = []
        for t, items, w, zz, sp in zip(b.bord, ext, wb, zig, step):
            cx = X + (w + gap) / 2
            X += w + gap
            cc, lg = b.ck(t[0]), any(b.log(k) for k in t)
            bw = len(t) * BW + (len(t) - 1) * BG + 40
            box = p.v(cx - bw / 2, YB - 30, bw, BH + 46, f"<b>{' / '.join(b.s(k) for k in t)}</b>", f'rounded=1;arcSize=6;absoluteArcSize=1;fillColor={T[cc] if lg else "#FAFAFA"};strokeColor={C[cc] if lg else C["none"]};dashed={0 if lg else 1};html=1;verticalAlign=top;fontSize=13;fontColor={C[cc]};strokeWidth=1.8;fontFamily=Helvetica;')
            p.own[box] = '|'.join(t)
            ids = []
            for q, k in enumerate(t):
                lk = b.log(k)
                m = A.mgmt(k)
                sub = f"mgmt0 {b.mg(k)}" + (f"<br>↔ {b.s(m[0]['nbr'])} {m[0]['nport']}" if m else '') if lk else '<i>chưa có log</i>'
                i = p.box(cx - bw / 2 + 20 + q * (BW + BG), YB, BW, BH, f"<b style='font-size:14px'>{b.s(k)}</b><br><span style='font-size:9px'>{k}</span><br><span style='font-size:9.5px'>{sub}</span>", C[cc] if lk else C['none'], '#FFFFFF' if lk else T['none'], 10, 'spacingLeft=62;align=left;strokeWidth=1.6;' + ('' if lk else 'dashed=1;'), node=k)
                p.icon(i, 5, BH / 2 - 30, 58, b.role(k), not lk)
                ids.append(i)
                seq.append((i, k))
            v = A.info(t)
            if v:
                for n, z in enumerate(v['links'][:3]):
                    p.h(ids[0], ids[1], YB + 24 + n * 32, w=2.6, **port(dict(down=z[2])), labs=[(z[0], -.62), (z[1], .62)], fs=9)
                p.text(cx - BG / 2 + 20, YB + 78, BG - 40, 18, f"vPC {v['dom']}" if v['sure'] else 'chưa có log', 9.5, C['peer'] if v['sure'] else '#7A848C', 'center')
            gb = p.g[box]
            for n, g in enumerate(items):
                mid = cx + (n - (len(items) - 1) / 2) * sp
                low = zz and n % 2 == 1
                bx, ye, hh = mid - IB / 2, YE[low], hl(g)
                mid = bx + 20 if low else mid           # hàng dưới ra dây ở mép trái để nhãn không đè lên dây của hàng trên
                i = p.box(bx, ye, IB, 64, f"<b>{g['t']}</b><br><span style='font-size:9.5px'>{g['sub']}</span>", C[g['role']], T[g['role']], 11.5, 'spacingLeft=60;align=left;strokeWidth=1.5;', node=g['nodes'][0] if len(g['nodes']) == 1 else '|'.join(g['nodes']))
                p.icon(i, 6, 7, 50, g['role'])
                fx = .04 + .92 * (n + .5) / len(items)
                P = [(mid, ye + 64), (mid, YT), (gb[0] + fx * gb[2], gb[1])]
                p.e(i, box, (mid - bx) / IB, 1, fx, 0, w=1.6, **port(g), pts=[P[1]], labs=[('<br>'.join(g['lines'][:8]) + ('<br>…' if len(g['lines']) > 8 else ''), rel(P, 14 + hh / 2))], fs=9.5, lst='align=left;')
        nent = collections.Counter(z['nbr'] for _, k in seq for z in A.uplinks(k))
        ent = collections.Counter()
        for i, k in seq:
            U = sorted(A.uplinks(k), key=lambda z: (A.spines.index(z['nbr']), natkey(z['port'])))
            gb = p.g[i]
            for n, u in enumerate(U):
                S = u['nbr']
                fx = (n + 1) / (len(U) + 1)
                ax = gb[0] + fx * gb[2]
                fr = .05 + .9 * (ent[S] + .5) / nent[S]
                ent[S] += 1
                ex = sx[S] - SW / 2 + fr * SW
                P = [(ax, YB + BH), (ax, YB + BH + 56), (ex, YS - 46), (ex, YS)]
                p.e(i, sb[S], fx, 1, fr, 0, w=1.8, **port(u), pts=P[1:3], labs=[(lab(u, u['port']), rel(P, 34)), (u['nport'], rel(P, 20, True))], fs=9.5, link=u['id'])
        p.mx += 70
        p.legend(60, 104, b.LEG)
        return p

    def extgroups(b, t):
        """gom hàng xóm ngoài fabric của một cặp thành nhóm (FW01/FW02 -> 1 ô)"""
        A = b.A
        G = collections.OrderedDict()
        for k in t:
            for z in A.access(k):
                r = b.role(z['nbr'])
                if r == 'server' and not b.log(z['nbr']):
                    r = 'server'
                G.setdefault((r, A.groupname(z['nbr'])), []).append((k, z))
        out = []
        order = dict(router=0, switch=1, leaf=2, firewall=3, ips=4, waf=5, lb=6, storage=7, server=8)
        for (r, g), L in sorted(G.items(), key=lambda q: (order.get(q[0][0], 9), natkey(q[1][0][1]['port']))):
            ns = sorted({z['nbr'] for _, z in L}, key=natkey)
            nums = [re.search(r'(\d+)$', A.short(n)) for n in ns]
            lab = A.short(ns[0]) if len(ns) == 1 else g + ' ' + ', '.join(m.group(1) if m else n for m, n in zip(nums, ns))
            H = collections.OrderedDict()
            for k, z in L:
                H.setdefault((z['po'], k, z['nbr'] if z['po'] and len({q['nbr'] for w, q in L if w == k and q['po'] == z['po']}) > 1 else ''), []).append(z)
            lines = []
            for (po, k, nb), zz in sorted(H.items(), key=lambda q: (natkey(q[0][0]), natkey(q[0][1]))):
                rr = [rp(z) for z in zz]
                nn = re.search(r'(\d+)$', nb)
                lines.append((f'Po{po} · ' if po else '') + f"{b.s(k)} {rng([z['port'] for z in zz])} ↔ " + (f'({nn.group(1)}) ' if nn else '') + (', '.join(q for q in rr if q) or 'chưa rõ') + ''.join(f"<br><span style='color:{C['down']}'>{z['port']} {z['down']}</span>" for z in zz if z['down']))
            out.append(dict(t=lab, sub=dict(router='Router', switch='Switch', leaf='Leaf', firewall='Firewall', lb='Load balancer', ips='IPS', waf='WAF', storage='Storage', server='Server').get(r, r), role=r, nodes=ns, lines=lines, down=all(z['down'] for _, z in L)))
        return out

    def generic(b):
        """mạng không có Spine: xếp tầng theo vai trò"""
        A = b.A
        p = Page('01 VL Tổng quan', b.ptitle('TOPOLOGY VẬT LÝ TỔNG QUAN'), f'Không nhận ra Spine theo tên, thiết bị được xếp tầng theo vai trò. {b.stamp}', 'overview')
        tiers = [('router',), ('firewall', 'ips', 'waf', 'lb'), ('bgw', 'lsv', 'spine'), ('leaf', 'switch'), ('server', 'storage')]
        big = [[n for n, d in A.nodes.items() if d['role'] in r and (d['role'] not in ('server', 'storage') or len(A.nodes) < 60)] for r in tiers]
        big = [sorted(r, key=lambda n: (not b.log(n), natkey(n))) for r in big if r]
        W = max([len(r) for r in big] + [1]) * 220
        ids, y = {}, 150
        for r in big:
            for k, n in enumerate(r):
                lg = b.log(n)
                c = b.ck(n)
                x = 60 + (W - len(r) * 220) / 2 + k * 220
                ids[n] = p.box(x, y, 180, 70, f'<b>{b.s(n)}</b><br>{b.mg(n) or b.site(n)[0]}', C[c] if lg else C['none'], T[c] if lg else T['none'], 11, 'spacingLeft=52;align=left;' + ('' if lg else 'dashed=1;'), node=n)
                p.icon(ids[n], 5, 13, 44, b.role(n), not lg)
            y += 240
        G = collections.OrderedDict()
        for z in A.links:
            if z['a'] in ids and z['b'] in ids and not z['ap'].startswith('mgmt'):
                G.setdefault((z['a'], z['b']), []).append(z)
        for (m, n), zz in G.items():
            ga, gb = p.g[ids[m]], p.g[ids[n]]
            if ga[1] > gb[1]:
                m, n, ga, gb = n, m, gb, ga
                zz = [dict(z, ap=z['bp'], bp=z['ap']) for z in zz]
            same = ga[1] == gb[1]
            r = ga[0] < gb[0]
            lb = [(rng(sorted({z['ap'] for z in zz}, key=natkey)), -.6), (rng(sorted({z['bp'] for z in zz}, key=natkey)), .6)]
            p.e(ids[m], ids[n], (1 if r else 0) if same else .5, .5 if same else 1, (0 if r else 1) if same else .5, .5 if same else 0, w=1.4, **port(dict(down=all(z['down'] for z in zz))), labs=lb, fs=9, link=zz[0]['id'])
        return p

    # ================= dải spine-leaf
    def band(b, p, x0, y0, prs, mode, title):
        A = b.A
        LW, GAP, PP, BH = 122, 22, 292, 60
        H1, LH = (150, 124) if mode == 'phy' else (165, 138)
        W = len(prs) * PP - PP + 2 * LW + GAP
        p.text(x0, y0 - 26, 900, 22, f'<b>{title}</b>', 13, '#0B3C5D')
        SP = A.spines[:2]
        bars = {}
        yl = y0 + BH + H1
        for n, S in enumerate(SP):
            sub = f"mgmt {A.ip(S, 'mgmt0')}" if mode == 'phy' else f"Lo0 {A.ip(S, 'Lo0')} · AS {A.D[S]['asn'] if S in A.D else '?'}"
            bars[S] = p.box(x0 - 10, y0 if n == 0 else yl + LH + H1, W + 20, BH, f'<b style="font-size:14px">{S}</b> &nbsp; <span style="font-size:11px">{sub}</span>', SPC[n], T['spine'], 12, 'strokeWidth=2;', node=S)
            p.icon(bars[S], 10, 3, 54, 'spine')
        for n, t in enumerate(prs):
            x = x0 + n * PP
            v = A.info(t)
            cc = b.ck(t[0])
            col = C[cc]
            sure = v and v['sure']
            p.v(x - 8, yl - 22, len(t) * LW + (len(t) - 1) * GAP + 16, LH + 44, '', f'rounded=1;arcSize=6;absoluteArcSize=1;fillColor=none;strokeColor={col if sure else C["none"]};dashed={0 if sure else 1};html=1;')
            ids = []
            for q, k in enumerate(t):
                lg = b.log(k)
                lx = x + q * (LW + GAP)
                if mode == 'phy':
                    t_ = f"<b>{b.s(k)}</b><br><span style='font-size:9px'>{' · '.join(z for z in b.site(k) if z)}<br>" + (f'mgmt {b.mg(k)}' if lg else '<i>chưa có log</i>') + '</span>'
                elif lg:
                    l1 = A.D[k]['intf'].get('Lo1', {}).get('ip', [])
                    sec = l1[1:] and l1[1] or ''
                    t_ = f"<b>{b.s(k)}</b><br><span style='font-size:9px'>Lo0 {A.ip(k, 'Lo0')}" + (f"<br>VTEP {l1[0].split('/')[0]}" if l1 else '') + (f"<br>vPC VTEP {sec.split('/')[0]}" if sec else '') + '</span>'
                else:
                    t_ = f"<b>{b.s(k)}</b><br><span style='font-size:9px'>" + (f"Lo0 {v['ka']}<br>(theo keepalive)" if v and v.get('ka') else '<i>chưa có log</i>') + '</span>'
                i = p.box(lx, yl, LW, LH, t_, col if lg else C['none'], T[cc] if lg else T['none'], 12, 'verticalAlign=top;spacingTop=53;' + ('' if lg else 'dashed=1;'), node=k)
                p.icon(i, LW / 2 - 25, 4, 50, b.role(k), not lg)
                ids.append(i)
                for S in SP:
                    us = [u for u in A.uplinks(k) if u['nbr'] == S]
                    for j, u in enumerate(us):
                        cx = lx + LW / 2 + (0 if len(us) == 1 else -34 + 68 * j / (len(us) - 1))
                        if mode == 'phy':
                            sl, ll = u['nport'], u['port']
                        else:
                            sl, ll = A.ip(S, u['nport']), A.ip(k, u['port'])
                            if not ll and sl:
                                ll = f'<i>{peer31(sl)}*</i>'
                            if len(us) > 1:
                                f2 = lambda z: re.sub(r'\d+\.\d+\.(?=\d+\.\d)', '.', z)
                                sl, ll = f"{u['nport']}<br>{f2(sl)}", f"{u['port']}<br>{f2(ll)}"
                        kw = dict(w=1.3, fs=9, link=u['id'], **port(u))
                        sl, ll = (lab(u, sl), ll) if u['down'] else (sl, ll)
                        if S == SP[0]:
                            p.vl(bars[S], i, cx, labs=[(sl, -.78), (ll, .62)], **kw)
                        else:
                            p.vl(i, bars[S], cx, labs=[(ll, -.62), (sl, .78)], **kw)
            if sure:
                t2 = 'vPC Fabric Peering (không cáp peer-link)' if v['virt'] else 'peer-link: ' + ', '.join(z[0] for z in v['links'])
                if mode == 'l3':
                    pv = [(i, A.ip(k, i)) for k in t if b.log(k) for i, e in A.D[k]['intf'].items() if i.startswith('Vlan') and not e.get('vrf') and e.get('ip')]
                    t2 = f"{pv[0][0]} {pv[0][1].split('/')[0]} ↔ {pv[-1][1].split('/')[0]}" if len(pv) > 1 else 'Fabric Peering' if v['virt'] else ''
                p.e(ids[0], ids[1], 1, .35, 0, .35, w=2.5, **b.peer(v))
                p.text(x + LW / 2 + 38, yl - 21, LW + GAP - 76, 18, f"vPC {v['dom']}", 9, col, 'center')
                p.text(x - 4, yl + LH + 2, 2 * LW + GAP + 8, 18, t2, 8.5, C['peer'], 'center', 'labelBackgroundColor=#FFFFFF;')
            elif v:
                p.text(x - 4, yl + LH + 2, 2 * LW + GAP + 8, 18, 'Cặp suy theo số hiệu', 8.5, '#7A848C', 'center', 'labelBackgroundColor=#FFFFFF;')
        return yl + LH + H1 + BH

    def spineleaf(b, mode):
        A = b.A
        if not A.spines:
            return []
        out = []
        leg = b.LEG[:3]
        for n, f in enumerate(b.shown):
            prs = (b.bord if n == 0 else []) + b.shown[f]
            nm = f'{f}' if n else ' + '.join(dict.fromkeys(A.famno(t[0])[0] for t in b.bord)) + (' + ' if b.bord else '') + f
            if mode == 'phy':
                p = Page(f'VL Spine-Leaf {f}', f'VẬT LÝ: SPINE ↔ {nm}', 'Nhãn hai đầu link là cổng vật lý. Thanh Spine được lặp lại ở từng dải để link không cắt nhau.', 'phy')
            else:
                p = Page(f'L3 Underlay {f}', f'LAYER 3: UNDERLAY SPINE ↔ {nm}', 'Nhãn trên link là IP hai đầu. IP nghiêng có dấu * là địa chỉ còn lại của /31 vì thiết bị đó chưa có log.', 'l3')
            p.legend(60, 92, leg)
            y = 160
            wd = lambda g: len(g) * 292 - 26          # khớp PP, LW, GAP trong band
            W = wd(prs[:10])
            for q in range(0, len(prs), 10):
                g = prs[q:q + 10]
                y = b.band(p, 60 + (max(1680, W) - wd(g)) / 2, y, g, mode, f'{b.s(g[0][0])} đến {b.s(g[-1][-1])}') + 80
            out.append(p)
        return out

    # ================= vẽ một cặp / một node
    def rows(b, t):
        """gom link access của 1 hoặc 2 thiết bị theo hàng xóm; hai hàng xóm cùng nhóm ở hai bên được ghép chung hàng"""
        A = b.A
        side = []
        for k in t:
            G = collections.OrderedDict()
            for z in A.access(k):
                G.setdefault(z['nbr'], []).append(z)
            side.append(G)
        if len(side) == 1:
            side.append({})
        R, done = [], set()
        for n, L in side[0].items():
            if n in side[1]:
                R.append((n, L, n, side[1][n]))
                done.add(n)
            else:
                m = next((q for q in side[1] if q not in side[0] and q not in done and A.groupname(q) == A.groupname(n) and {z['port'] for z in side[1][q]} & {z['port'] for z in L}), None)
                if m:
                    done.add(m)
                R.append((n, L, m, side[1][m] if m else []))
        for m, L in side[1].items():
            if m not in done:
                R.append((None, [], m, L))
        return sorted(R, key=lambda r: natkey((r[1] or r[3])[0]['port']))

    def pair(b, p, x, y, t, LW, G, MW, rh, big):
        A = b.A
        a, c = t[0], t[1] if len(t) > 1 else None
        R = b.rows(t)
        gh = lambda r: max(max(len(r[1]), len(r[3]), 1) * rh, 42 if big else 0)
        up = [S for S in A.spines if any(z['nbr'] == S for k in t for z in A.adj[k])] if big else []
        tot = sum(gh(r) + 6 for r in R) + len(up) * 48 + (48 if big else 0)
        ids = []
        for q, k in enumerate(t):
            cc, lg = b.ck(k), b.log(k)
            i = p.box(x if q == 0 else x + LW + 2 * G + MW, y, LW, tot + 92, f"{fit(b.s(k), LW, 11.5)}<br><span style='font-size:8.5px'>{b.mg(k) if lg else 'chưa có log'}</span>", C[cc] if lg else C['none'], T[cc] if lg else T['none'], 11.5, 'verticalAlign=top;spacingTop=54;strokeWidth=1.6;' + ('' if lg else 'dashed=1;'), node=k)
            p.icon(i, LW / 2 - 25, 4, 50, b.role(k), not lg)
            ids.append(i)
        v = A.info(t)
        if v and len(ids) == 2:
            if v['virt'] or not v['links']:
                p.h(ids[0], ids[1], y + 30, col=C['peer'], w=2.4, dash=True, labs=[(f"vPC domain {v['dom']} · Fabric Peering qua Spine" if v['virt'] else 'peer-link: chưa có log', 0)], fs=10)
            for j, z in enumerate(v['links'][:3]):
                p.h(ids[0], ids[1], y + 22 + j * 26, w=2.4, **port(dict(down=z[2])), labs=[(z[0], -.9), (f"vPC domain {v['dom']} · peer-link", 0), (z[1], .9)], fs=9)
        yy, mx = y + 92, x + LW + G

        def draw(m, L, left, h, w=1.3):
            off = (h - len(L) * rh) / 2
            for j, z in enumerate(L):
                yl = yy + off + j * rh + rh / 2
                r = lab(z, rp(z)) if z['down'] else rp(z) or ('(không có LLDP)' if big else '')
                kw = dict(w=w, fs=9 if big else 8, link=z['id'], **port(z))
                if left:
                    p.h(ids[0], m, yl, labs=[(z['port'], -.68), (r, .42)], **kw)
                else:
                    p.h(m, ids[1], yl, labs=[(r, -.42), (z['port'], .68)], **kw)
        if big:
            for S in up:
                m = p.box(mx, yy, MW, 42, f'<b>{S}</b>', SPC[A.spines.index(S) % 4], T['spine'], 10.5, 'spacingLeft=44;', node=S)
                p.icon(m, 5, 2, 38, 'spine')
                for q, k in enumerate(t):
                    L = [z for z in A.adj[k] if z['nbr'] == S]
                    rh0 = rh
                    draw(m, L[:1] if len(L) * rh > 42 else L, q == 0, 42, 2)
                yy += 48
        for (n1, L1, n2, L2) in R:
            h = gh((n1, L1, n2, L2))

            def mk(n, L, X, w):
                r = b.role(n)
                c_ = r if r in C else 'ext'
                po = ', '.join(dict.fromkeys(('vPC ' + z['vpc'] if z['vpc'] else 'Po' + z['po']) for z in L if z['po']))
                ex = ' · '.join(q for q in (b.A.nodes[n]['rack'], po) if q)
                multi = big or max(len(L1), len(L2)) > 1
                vl = ''
                if big and L:
                    vl = b.A.D.get(L[0]['a'], {}).get('intf', {}).get('Po' + L[0]['po'], {}).get('vlans', '') if L[0]['po'] else ''
                    vl = f' · VLAN {vl[:60]}' if vl else ''
                i = p.box(X, yy, w, h, f'<b>{n}</b>' + (('<br>' if multi else ' · ') + ex + vl if ex or vl else ''), C[c_], T[c_], 10 if big else 9, f"spacingLeft={44 if big else 26};", node=n)
                p.icon(i, 4, h / 2 - (19 if big else 13), 38 if big else 26, r)
                return i
            if n1 and n2 and n1 != n2:
                m1, m2 = mk(n1, L1, mx, MW / 2 - 6), mk(n2, L2, mx + MW / 2 + 6, MW / 2 - 6)
            else:
                m1 = m2 = mk(n1 or n2, L1 or L2, mx, MW)
            draw(m1, L1, True, h)
            draw(m2, L2, False, h)
            yy += h + 6
        if big:
            ms = [A.mgmt(k) for k in t]
            if any(ms):
                for q, k in enumerate(t):
                    for z in ms[q][:1]:
                        w = MW if len(t) == 1 else MW / 2 - 6
                        i = p.box(mx + q * (MW / 2 + 6), yy, w, 42, f"<b>{z['nbr']}</b><br>mgmt {b.mg(k)}", C['mgmt'], T['mgmt'], 10, 'spacingLeft=44;', node=z['nbr'])
                        p.icon(i, 4, 2, 38, 'switch')
                        draw(i, [z], q == 0, 42)
                yy += 48
        return yy

    LEG = [LEG_UP, LEG_DOWN, (C['peer'], 1, 3, 'vPC Fabric Peering (không có cáp)'), ('#FFFFFF', 0, 1, 'Dấu * hoặc không có nhãn đầu xa: lấy từ description, không thấy LLDP')]

    def peer(b, v):
        if v['virt']:
            return dict(col=C['peer'], dash=True)
        return port(dict(down=v['links'] and all(z[2] for z in v['links'])))

    def pairpage(b, t):
        p = Page('VL ' + ' / '.join(b.s(k) for k in t), 'VẬT LÝ: ' + ' / '.join(b.s(k) for k in t), 'Nhãn sát thiết bị là cổng của thiết bị, nhãn ở giữa là cổng đầu xa (dấu * lấy từ description).', 'phy')
        p.legend(60, 92, b.LEG)
        b.pair(p, 60, 140, t, 150, 250, 560, 30, True)
        return p

    def access(b):
        out = []
        for f in b.leaf:
            prs = [t for t in b.A.families[f]['pairs'] if any(b.log(k) for k in t)]
            for q in range(0, len(prs), 4):
                g = prs[q:q + 4]
                nm = f'{b.s(g[0][0])} đến {b.s(g[-1][-1])}'
                p = Page(f'VL Access {b.s(g[0][0])}-{b.A.famno(g[-1][-1])[1]:02d}', f'VẬT LÝ: SERVER / STORAGE ĐẤU VÀO {nm}', 'Tên server lấy từ description. Nhãn sát leaf là cổng leaf, nhãn sát server là Port ID nhận qua LLDP.', 'access')
                p.legend(60, 92, b.LEG)
                x = 60
                for t in g:
                    b.pair(p, x, 140, t, 84, 150, 316, 25, False)
                    x += 2 * 84 + 2 * 150 + 316 + 70
                out.append(p)
        return out

    def node(b, n):
        """sơ đồ sao quanh 1 node bất kỳ"""
        A = b.A
        p = Page(b.s(n), '', '', 'node')
        L = A.adj[n]
        G = collections.OrderedDict()
        order = lambda z: (0 if z['nbr'] in A.spines else 1 if z['peer'] or z['nbr'] == A.pair.get(n) else 3 if z['port'].startswith('mgmt') else 2)
        for z in sorted(L, key=lambda z: (order(z), natkey(z['port'] or '~'))):
            G.setdefault((order(z), z['nbr']), []).append(z)
        rh = 22
        H = sum(max(len(v) * rh, 34) + 6 for v in G.values())
        lg, cc = b.log(n), b.ck(n)
        cc = cc if cc in C else 'ext'
        i0 = p.box(20, 20, 150, max(H, 130), f"{fit(b.s(n), 150, 12)}<br><span style='font-size:9px'>{b.mg(n) if lg else 'chưa có log'}</span>", C[cc] if lg else C['none'], T[cc], 12, 'verticalAlign=top;spacingTop=70;strokeWidth=1.8;', node=n)
        p.icon(i0, 43, 6, 62, b.role(n), False)
        y = 20
        for (o, nb), zz in G.items():
            h = max(len(zz) * rh, 34)
            r = b.role(nb)
            c = 'spine' if nb in A.spines else b.ck(nb)
            c = c if c in C else 'ext'
            ex = ' · '.join(q for q in (A.nodes[nb]['rack'], ', '.join(dict.fromkeys(('vPC ' + z['vpc'] if z['vpc'] else 'Po' + z['po']) for z in zz if z['po']))) if q)
            i = p.box(480, y, 330, h, f'<b>{nb}</b>' + (f'<br>{ex}' if ex else ''), C[c], T[c], 10, 'spacingLeft=40;' + ('' if b.log(nb) else 'dashed=1;'), node=nb)
            p.icon(i, 4, h / 2 - 16, 32, r)
            off = (h - len(zz) * rh) / 2
            for j, z in enumerate(zz):
                p.h(i0, i, y + off + j * rh + rh / 2, w=1.6, **port(z), labs=[(z['port'] or '?', -.62), (lab(z, rp(z)) if z['down'] else rp(z) or '(không có LLDP)', .5)], fs=9, link=z['id'])
            y += h + 6
        return p

    # ================= sơ đồ riêng của các node được chọn
    TIER = dict(router=0, switch=0, firewall=1, ips=1, waf=1, lb=1, bgw=2, lsv=2, spine=3, leaf=4, mgmt=5, server=6, storage=6)

    def sub(b, nodes, title='Sơ đồ các node được chọn', nb=False):
        A = b.A
        N = [n for n in dict.fromkeys(nodes) if n in A.nodes]
        if nb:
            for n in list(N):
                N += [z['nbr'] for z in A.adj[n] if z['nbr'] not in N and not z['port'].startswith('mgmt') and not z['nport'].startswith('mgmt')]
            N = list(dict.fromkeys(N))
        if not N:
            raise ValueError('Chưa chọn node nào')
        if len(N) > 100:
            raise ValueError(f'{len(N)} node là quá nhiều cho một sơ đồ riêng. Bỏ bớt node hoặc tắt "Kèm node kết nối trực tiếp".')
        Z = [z for z in A.links if z['a'] in N and z['b'] in N and not z['ap'].startswith('mgmt') and not z['bp'].startswith('mgmt')]
        t = {n: b.TIER.get(b.role(n), 6) for n in N}
        rows = [sorted((n for n in N if t[n] == k), key=lambda n: natkey(A.short(n))) for k in sorted(set(t.values()))]
        side = collections.defaultdict(list)         # (node, trên/dưới) -> link
        for z in Z:
            if t[z['a']] != t[z['b']]:
                hi, lo = (z['a'], z['b']) if t[z['a']] < t[z['b']] else (z['b'], z['a'])
                side[(hi, 1)].append(z)
                side[(lo, 0)].append(z)
        GAP = 120
        ww = {n: max(190 if t[n] == 6 and len(N) > 12 else 250, 46 * max(len(side[(n, 0)]), len(side[(n, 1)])) + 20) for n in N}
        lines = rows
        W = max([sum(ww[n] + GAP for n in r) - GAP for r in lines] + [700])
        p = Page(title, title, f'{len(N)} node, {len(Z)} link giữa các node này. {b.stamp}', 'sub')
        p.legend(60, 92, b.LEG[:2])
        ids, y, X = {}, 150, {}
        for r in lines:
            x = 60 + (W - (sum(ww[n] + GAP for n in r) - GAP)) / 2
            for n in r:
                lg, c = b.log(n), 'spine' if n in A.spines else b.ck(n)
                c = c if c in C else 'ext'
                sb = b.mg(n) or __import__('nettopo.inventory', fromlist=['x']).ipname(n) or ('chưa có log' if not lg else '')
                ids[n] = p.box(x, y, ww[n], 88, f"{fit(b.s(n), ww[n] - 74, 16)}<br><span style='font-size:{min(9, (ww[n] - 82) / len(n) / .64):.1f}px'>{n if n != b.s(n) else '&nbsp;'}</span><br><span style='font-size:11px'>{sb}</span>", C[c], T[c] if lg else '#FFFFFF', 12, 'strokeWidth=2;spacingLeft=70;align=left;' + ('' if lg else 'dashed=1;'), node=n)
                p.icon(ids[n], 8, 14, 60, b.role(n), not lg)
                X[n] = x + ww[n] / 2
                x += ww[n] + GAP
            y += 88 + 190
        slot = {}
        for (n, k), L in side.items():
            L.sort(key=lambda z: (X[z['b'] if z['a'] == n else z['a']], natkey(z['ap'] if z['a'] == n else z['bp'])))
            for i, z in enumerate(L):
                slot[(n, z['id'])] = (i + .5) / len(L)
        short = lambda q: '' if re.match(r'^([0-9a-f]{4}\.){2}', q) else q
        same = collections.Counter()
        for z in Z:
            a_, b_ = z['a'], z['b']
            if t[a_] == t[b_]:
                m, n, pm, pn = (a_, b_, z['ap'], z['bp']) if X[a_] < X[b_] else (b_, a_, z['bp'], z['ap'])
                k = same[(m, n)]
                same[(m, n)] += 1
                if p.g[ids[m]][1] == p.g[ids[n]][1] and k < 4:
                    p.e(ids[m], ids[n], 1, .16 + .22 * k, 0, .16 + .22 * k, w=2.4, **port(z), labs=[(f'{short(pm)} ↔ {short(pn)}', 0)] if True else [], fs=9, link=z['id'])
                continue
            hi, lo, ph, pl = (a_, b_, z['ap'], z['bp']) if t[a_] < t[b_] else (b_, a_, z['bp'], z['ap'])
            gh, gl = p.g[ids[hi]], p.g[ids[lo]]
            L = max(1, math.dist((gh[0] + slot[(hi, z['id'])] * gh[2], gh[1] + 88), (gl[0] + slot[(lo, z['id'])] * gl[2], gl[1])))
            p.e(ids[hi], ids[lo], slot[(hi, z['id'])], 1, slot[(lo, z['id'])], 0, w=1.8, **port(z), labs=[(short(ph), 2 * min(16 * L / max(20, gl[1] - gh[1] - 88), L / 3) / L - 1), (lab(z, short(pl)), 1 - 2 * min(16 * L / max(20, gl[1] - gh[1] - 88), L / 3) / L)], fs=10, link=z['id'])
        p.mx, p.my = 60 + W, y - 170
        return p

    # ================= OOB
    def oob(b):
        A = b.A
        M = collections.defaultdict(list)
        for h in A.D:
            for z in A.mgmt(h):
                M[z['nbr']].append((z['nport'], z['port'], h, z['down']))
        if not M:
            return []
        p = Page('VL OOB Mgmt', 'VẬT LÝ: MẠNG QUẢN TRỊ OOB', 'Theo LLDP trên cổng mgmt của các thiết bị có log.', 'mgmt')
        cx, cy = [60 + i * 620 for i in range(4)], [120] * 4
        for sw, L in sorted(M.items(), key=lambda z: natkey(b.s(z[0]))):
            L.sort(key=lambda z: natkey(z[0]))
            c = min(range(4), key=lambda i: cy[i])
            x, y, H = cx[c], cy[c], max(len(L) * 34, 76)
            s = p.box(x, y, 190, H - 6, f'<b>{sw}</b>', C['mgmt'], T['mgmt'], 10.5, 'spacingTop=34;', node=sw)
            p.icon(s, 66, 2 if H < 90 else H / 2 - 56, 58, 'switch')
            o = (H - len(L) * 34) / 2
            for j, (np, lp, h, dn) in enumerate(L):
                k = b.ck(h)
                d = p.box(x + 310, y + o + j * 34, 270, 28, f'<b>{h}</b><br>{A.ip(h, lp)}', C.get(k, C['ext']), T.get(k, T['ext']), 9, 'spacingLeft=24;', node=h)
                p.icon(d, 3, 2, 24, b.role(h))
                p.h(s, d, y + o + j * 34 + 14, w=1.2, **port(dict(down=dn)), labs=[(np, -.4), (lp, .55)], fs=9)
            cy[c] += H + 24
        return [p]

    # ================= L3 tổng quan
    def l3over(b):
        A = b.A
        if not A.spines:
            return []
        asn = sorted({d['asn'] for d in A.D.values() if d['asn']})
        rr = [h for h in A.spines if h in A.D and 'route-reflector-client' in A.D[h]['cfg']]
        p = Page('L3 Tổng quan', 'TOPOLOGY LAYER 3 TỔNG QUAN', f"BGP AS {', '.join(asn) or '?'}" + (', Spine làm Route Reflector' if rr else '') + (', underlay OSPF' if any(d['ospf'] for d in A.D.values()) else '') + '.', 'l3')
        n1, n2 = len(b.bord), len(b.leaf)
        W = max(n1 * 560, n2 * 760, 1300)

        def bx(x, y, w, h, t, c, ic, dash=False, node=None):
            i = p.box(x, y, w, h, t, C[c], T[c] if not dash else T['none'], 11, 'align=left;strokeWidth=1.8;spacingLeft=72;' + ('dashed=1;' if dash else ''), node=node)
            p.icon(i, 8, h / 2 - 27, 54, ic, dash)
            return i
        vr = lambda k: len([v for v in A.D[k]['vrf'] if v != 'management'])
        top = []
        for n, t in enumerate(b.bord):
            L = [k for k in t if b.log(k)]
            tx = f"<b>{' / '.join(b.s(k) for k in t)}</b>"
            if L:
                l1 = [A.D[k]['intf'].get('Lo1', {}).get('ip', []) for k in L]
                fw = [g['t'] for g in b.extgroups(t) if g['role'] in ('firewall', 'router', 'switch')]
                tx += f"<br>Lo0 {', '.join(A.ip(k, 'Lo0').split('/')[0] for k in L)}" + (f"<br>vPC VTEP {l1[0][1].split('/')[0]}" if l1 and len(l1[0]) > 1 else '') + f'<br>{vr(L[0])} VRF<br><span style="font-size:9px">Nối: ' + ', '.join(fw[:7]) + '</span>'
            else:
                tx += '<br>Chưa có log'
            top.append(bx(60 + W * (n + .5) / n1 - 250, 130, 500, 150, tx, b.ck(t[0]), b.role(t[0]), not L, t[0]))
        mid = []
        for n, S in enumerate(A.spines):
            mid.append(bx(60 + W * (n + .5) / len(A.spines) - 240, 460, 480, 96, f"<b>{S}</b><br>Lo0 {A.ip(S, 'Lo0')}<br>{len(A.uplinks(S)) or len([z for z in A.adj[S] if z['nbr'] in A.fabric])} link L3 xuống fabric", 'spine', 'spine', node=S))
        for n, f in enumerate(b.leaf):
            L = [k for t in A.families[f]['pairs'] for k in t if b.log(k)]
            nets = sorted({str(ipaddress.ip_interface(A.ip(z['nbr'], z['nport'])).network.supernet(new_prefix=24)) for t in A.families[f]['pairs'] for k in t for z in A.uplinks(k) if A.ip(z['nbr'], z['nport'])}, key=natkey)
            nv = len({v for k in L for v in A.D[k]['vrf']} - {'management'})
            ns = len({i for k in L for i, e in A.D[k]['intf'].items() if e.get('any')})
            al = sum(len(t) for t in A.families[f]['pairs'])
            i = bx(60 + W * (n + .5) / n2 - 350, 740, 700, 130, f"<b style='font-size:14px'>{f}: {al} thiết bị</b> ({len(L)} có log)<br>Uplink /31 trong {', '.join(nets) or '?'}<br>{nv} VRF, {ns} SVI anycast gateway", b.fcol[f], 'leaf', not L)
            for m, S in enumerate(mid):
                p.e(S, i, .2 + .6 * (n + .5) / n2, 1, .3 + .4 * (m + .5) / len(mid), 0, col=SPC[m % 4], w=1.6)
        for n, t in enumerate(top):
            for m, S in enumerate(mid):
                p.e(t, S, .3 + .4 * (m + .5) / len(mid), 1, .1 + .8 * (n + .5) / n1, 0, col=SPC[m % 4], w=1.6)
        return [p]

    # ================= VRF qua firewall
    def vrfpage(b, t):
        A = b.A
        L = [k for k in t if b.log(k)]
        if not L:
            return None
        ha, hb = L[0], L[-1]
        Da = A.D[ha]
        I = Da['intf']
        R = collections.defaultdict(collections.OrderedDict)
        for v, d in Da['vrf'].items():
            for r in d['routes']:
                m = re.match(r'ip route (?:vrf \S+ )?(\S+) Vlan(\d+) (\d+\.\d+\.\d+\.\d+)(.*)$', r)
                if m and I.get('Vlan' + m.group(2), {}).get('vrf') == v:
                    x = re.search(r'tag \d+ (\d+)$', m.group(4).strip()) or re.match(r'^ (\d+)$', m.group(4))
                    R[v].setdefault((int(m.group(2)), m.group(3), int(x.group(1)) if x else 1), []).append(m.group(1))
        upl = collections.defaultdict(list)
        nbpo = {}
        for k in L:
            for z in A.access(k):
                nbpo.setdefault((k, 'Po' + z['po'] if z['po'] else z['port']), z['nbr'])
            for i, e in A.D[k]['intf'].items():
                if e.get('ip') and e.get('vrf') and not i.startswith(('Vlan', 'Lo', 'mgmt')):
                    upl[e['vrf']].append((k, i, e, nbpo.get((k, i.split('.')[0]), '?')))
        if not R and not upl:
            return None
        # nhóm VLAN -> thiết bị theo trunk
        grp = collections.OrderedDict()
        for z in A.access(ha):
            po = 'Po' + z['po'] if z['po'] else z['port']
            vl = frozenset(x for x in exv(I.get(po, {}).get('vlans', '')) if I.get(f'Vlan{x}', {}).get('ip') and not I[f'Vlan{x}'].get('any'))
            if vl:
                g = grp.setdefault(vl, [])
                if z['nbr'] not in g:
                    g.append(z['nbr'])
        dev = lambda vlan: next(((k, g) for k, g in grp.items() if vlan in k), (None, None))
        prim, back = collections.OrderedDict(), {}
        for v in R:
            for k, px in R[v].items():
                if k[2] > 1:
                    back.setdefault((v, frozenset(px)), k)
                else:
                    prim.setdefault(dev(k[0])[0], []).append((v, k, px))
        out_ = lambda px: not ({'0.0.0.0/0', '10.0.0.0/8'} & set(px))
        last = lambda s: '.' + s.split('/')[0].split('.')[-1]

        def vlab(vl, nh=None):
            e = I[f'Vlan{vl}']
            c = A.ip(hb, f'Vlan{vl}')
            return f"<b>Vlan{vl}</b> {ipaddress.ip_interface(e['ip'][0]).network}<br>IP {last(e['ip'][0])}" + (f' / {last(c)}' if hb != ha and c else '') + (f" · VIP {last(e['vip'][0])}" if e.get('vip') else '') + (f' · NH {last(nh)}' if nh else '')

        def subs(v, mx=3):
            r = [(int(i[4:]), str(ipaddress.ip_interface(e['ip'][0]).network)) for i, e in I.items() if i.startswith('Vlan') and e.get('any') and e.get('vrf') == v and e.get('ip')]
            return ', '.join(f'{n} (V{i})' for i, n in r[:mx]) + (f' +{len(r) - mx}' if len(r) > mx else '')
        pfx = lambda X: ', '.join(X[:3]) + (f' +{len(X) - 3}' if len(X) > 3 else '')
        nmt = ' / '.join(b.s(k) for k in t)
        p = Page('L3 VRF ' + nmt.replace(' / ', '-'), f'LAYER 3: VRF TRÊN {nmt}', f"IP ghi theo thứ tự {' / '.join(b.s(k) for k in L)}. NH là next-hop. Định tuyến lấy từ static route trong VRF.", 'l3')
        p.legend(60, 92, [(C['firewall'], 0, 2, 'Đường chính (qua firewall)'), (NO, 1, 2, 'Đường dự phòng (AD cao hơn)'), (C['ext'], 0, 2, 'Uplink ra ngoài')])
        XB, XI, XF, XO, XM = 60, 520, 1270, 1730, 2400
        WB, WI, WF, WO, WM, RH = 140, 430, 160, 340, 210, 74
        y0 = y = 150
        cc = b.ck(ha)
        bars = []

        def vbox(X, yy, w, h, v, tx):
            return p.box(X, yy, w, h, f"<b>{v}</b> · L3VNI {Da['vrf'].get(v, {}).get('vni') or '-'}<br><span style='font-size:9px'>{tx}</span>", C[cc], T[cc], 10)

        def ext(yy, h, names):
            r = b.role(names[0]) if names and names[0] in A.nodes else 'switch'
            i = p.box(XM, yy, WM, h, '<b>' + ', '.join(b.s(n) if n in A.nodes else n for n in names[:3]) + '</b>', C.get(r, C['ext']), T.get(r, T['ext']), 9.5, 'spacingLeft=38;', node=names[0] if names and names[0] in A.nodes else None)
            p.icon(i, 4, h / 2 - 15, 30, r)
            return i

        def nexth(k, v, net):
            for r in A.D[k]['vrf'].get(v, {}).get('routes', []):
                for w in r.split():
                    try:
                        if ipaddress.ip_address(w) in net:
                            return last(w)
                    except ValueError:
                        pass
            return '?'

        def right(v, i, yy, bk):
            """link bên phải của VRF ngoài: uplink + dự phòng"""
            for k, n, e, nb in sorted(upl.get(v, []), key=lambda z: natkey(z[1])):
                net = ipaddress.ip_interface(e['ip'][0]).network
                m = ext(yy, 34, [nb])
                p.h(i, m, yy + 17, col=C['ext'], w=1.5, labs=[(f"{b.s(k)} {n} {e['ip'][0]} → {nexth(k, v, net)}", 0)], fs=8.5)
                yy += 38
            for k in bk:
                m = ext(yy, 34, dev(k[0])[1] or ['?'])
                p.h(i, m, yy + 17, col=NO, w=1.4, dash=True, labs=[(vlab(k[0], k[1]), 0)], fs=8.5)
                yy += 38
        shown = set()
        ins_all = [k for g in prim.values() for k in g if not out_(k[2])]
        for g, items in prim.items():
            ins = [k for k in items if not out_(k[2])]
            outs = [k for k in items if out_(k[2])]
            # SVI trên cùng trunk nhưng không có route
            have = {k[1][0] for k in items}
            extra = [x for x in sorted(g or []) if x not in have]
            hr = [max(len(upl.get(v, [])) + (1 if back.get((v, frozenset(px))) else 0), 1.5) * 38 + 14 for v, k, px in outs] + [52] * len(extra)
            H = max(len(ins) * RH, sum(hr), 110)
            names = grp.get(g) or ['next-hop']
            r = b.role(names[0]) if names[0] in A.nodes else 'firewall'
            f = p.box(XF, y, WF, H - 10, '<b>' + '<br>'.join(b.s(n) if n in A.nodes else n for n in names[:4]) + '</b>', C.get(r, C['ext']), T.get(r, T['ext']), 10, 'strokeWidth=2;spacingTop=44;', node=names[0] if names[0] in A.nodes else None)
            p.icon(f, WF / 2 - 25, max(2, (H - 10) / 2 - 60), 50, r)
            yy = y + (H - len(ins) * RH) / 2
            for v, k, px in ins:
                i = vbox(XI, yy, WI, RH - 14, v, 'GW: ' + (subs(v) or 'không có SVI anycast') + '<br>Route: ' + pfx(px))
                yc = yy + (RH - 14) / 2
                p.h(i, f, yc, col=C['firewall'], w=1.6, labs=[(vlab(k[0], k[1]), 0)], fs=9)
                bk = back.get((v, frozenset(px)))
                if bk:
                    bars.append((i, yc, bk))
                shown.add(v)
                yy += RH
            yy = y + (H - sum(hr)) / 2
            for (v, k, px), h in zip(outs, hr):
                i = vbox(XO, yy, WO, h - 12, v, ('GW: ' + subs(v, 2) + '<br>' if subs(v) else '') + f'Route về {len(px)} dải: {pfx(px)}')
                p.h(f, i, yy + (h - 12) / 2, col=C['firewall'], w=1.8, labs=[(vlab(k[0], k[1]), 0)], fs=9)
                bk = back.get((v, frozenset(px)))
                right(v, i, yy + 2, [bk] if bk else [])
                shown.add(v)
                yy += h
            for x in extra:
                v = I[f'Vlan{x}'].get('vrf', '?')
                i = p.box(XO, yy, WO, 40, f"<b>{v}</b><br><span style='font-size:9px'>Vlan{x} có trên trunk nhưng không có route</span>", C['none'], T['none'], 10, 'dashed=1;')
                p.h(f, i, yy + 20, col=C['firewall'], w=1.2, labs=[(vlab(x), 0)], fs=9)
                shown.add(v)
                yy += 52
            y += H + 24
        for v in upl:
            if v in shown:
                continue
            h = len(upl[v]) * 38 + 6
            rt = pfx([r.split()[2] for r in Da['vrf'].get(v, {}).get('routes', []) if r.startswith('ip route')])
            i = vbox(XO, y, WO, max(h, 46), v, ('GW: ' + subs(v, 2) + '<br>' if subs(v) else '') + ('Route: ' + rt if rt else 'không có static route'))
            right(v, i, y + 3, [])
            shown.add(v)
            y += max(h, 46) + 12
        if bars:
            G = collections.OrderedDict()
            for i, yc, bk in bars:
                G.setdefault(dev(bk[0])[0], []).append((i, yc, bk))
            for g, bb in G.items():
                names = grp.get(g) or ['next-hop']
                r = b.role(names[0]) if names[0] in A.nodes else 'switch'
                ya, yz = min(z[1] for z in bb) - 34, max(z[1] for z in bb) + 34
                f = p.box(XB, ya, WB, max(yz - ya, 110), '<b>' + '<br>'.join(b.s(n) if n in A.nodes else n for n in names[:4]) + '</b>', C.get(r, C['ext']), T.get(r, T['ext']), 10, 'spacingTop=30;', node=names[0] if names[0] in A.nodes else None)
                p.icon(f, WB / 2 - 25, 4, 50, r)
                for i, yc, bk in bb:
                    p.h(f, i, yc, col=NO, w=1.4, dash=True, labs=[(vlab(bk[0], bk[1]), 0)], fs=9)
        rest = [v for v in Da['vrf'] if v not in shown and v != 'management']
        if rest:
            p.text(60, y + 6, 2400, 40, 'VRF không có uplink hoặc static route qua firewall: <b>' + ', '.join(rest) + '</b>', 11, '#4A5560')
        return p

    # ================= bảng VRF
    def vrftable(b, f):
        A = b.A
        L = [k for t in A.families[f]['pairs'] for k in t if b.log(k)]
        if not L:
            return None
        V = collections.OrderedDict()
        for k in L:
            d = A.D[k]
            for v, e in d['vrf'].items():
                if v != 'management':
                    V.setdefault(v, dict(vni=e['vni'], sv={}))
            for i, e in d['intf'].items():
                if i.startswith('Vlan') and e.get('any') and e.get('vrf'):
                    q = V.setdefault(e['vrf'], dict(vni='không có vrf context', sv={}))
                    vl = d['vlan'].get(i[4:], {})
                    q['sv'].setdefault(int(i[4:]), (vl.get('vni', ''), (e.get('ip') or [''])[0], (e.get('ip6') or [''])[0], vl.get('name') or e.get('desc', '')))
        if not any(q['sv'] for q in V.values()):
            return None
        p = Page(f'L3 VRF-VLAN {f}', f'LAYER 3: VRF, VLAN, VNI VÀ ANYCAST GATEWAY TRÊN {f}', f'Tổng hợp từ {len(L)} thiết bị có log, lấy giá trị của thiết bị đầu tiên. Khác biệt giữa các thiết bị xem trang Ghi chú.', 'l3')
        W, cy, cc = 560, [110] * 4, b.fcol[f]
        for v, q in V.items():
            rows, run = [], []

            def fl():
                if run:
                    rows.append((f'{run[0]}-{run[-1]}' if len(run) > 1 else str(run[0]), '', 'chưa gán IP', '', f'{len(run)} VLAN'))
                    run.clear()
            for i in sorted(q['sv']):
                e = q['sv'][i]
                if not e[1]:
                    if run and i != run[-1] + 1:
                        fl()
                    run.append(i)
                    continue
                fl()
                rows.append((str(i),) + e)
            fl()
            H = 34 + sum(16 + (12 if r[3] else 0) for r in rows) + (0 if rows else 17)
            k = min(range(4), key=lambda i: cy[i])
            tb = "<table style='width:100%;font-size:10px;border-collapse:collapse' cellpadding='1'>" + ''.join(f"<tr><td width='70'>Vlan{r[0]}</td><td width='76'>{r[1]}</td><td width='172'><b>{r[2]}{'<br>' + r[3] if r[3] else ''}</b></td><td>{r[4][:38]}</td></tr>" for r in rows) + '</table>' if rows else "<span style='font-size:10px'>Không có SVI anycast (chỉ L3VNI)</span>"
            i = p.v(60 + k * (W + 20), cy[k], W, H, f"{v} · L3VNI {q['vni'] or '-'}", f'swimlane;html=1;startSize=22;fontSize=11.5;fontStyle=1;fillColor={C[cc]};fontColor=#FFFFFF;strokeColor={C[cc]};swimlaneFillColor=#FFFFFF;collapsible=0;fontFamily=Helvetica;')
            p.v(4, 24, W - 8, H - 26, tb, 'text;html=1;whiteSpace=wrap;align=left;verticalAlign=top;fontColor=#1B2430;overflow=hidden;fontFamily=Helvetica;', parent=i)
            cy[k] += H + 14
        return p

    def notes(b):
        A = b.A
        ch = A.checks()
        p = Page('Ghi chú & bất thường', 'GHI CHÚ VÀ ĐIỂM CẦN KIỂM TRA', 'Tự động rút ra khi đối chiếu LLDP với description và so cấu hình giữa các thiết bị.', 'notes')

        def note(x, y, w, t, items, c):
            h = 46 + sum(8 + 16 * math.ceil(len(re.sub('<[^>]+>', '', i)) / (w / 6.1)) for i in items)
            p.box(x, y, w, h, f"<b style='font-size:14px;color:{c}'>{t}</b><br>" + ''.join(f"<p style='margin:7px 0'>{i}</p>" for i in items), c, '#FFFFFF', 11.5, 'align=left;verticalAlign=top;spacing=12;')
            return y + h + 20
        y = 110
        hi = [c['text'] for c in ch if c['sev'] == 'high']
        if hi:
            y = note(60, y, 900, 'Cần kiểm tra', hi, C['firewall'])
        y2 = 110
        lo = [c['text'] for c in ch if c['sev'] != 'high']
        if lo:
            y2 = note(990, y2, 900, 'Lệch description, cấu hình lưu ý', lo[:60] + ([f'… và {len(lo) - 60} mục khác'] if len(lo) > 60 else []), C['lb'])
        nl = [n for n in A.fabric if not b.log(n)]
        lk = [z for z in A.links if z['src'] != 'lldp']
        note(60, y, 900, 'Phạm vi dữ liệu', [f'{len(A.D)} thiết bị có log.', f'{len(nl)} thiết bị fabric chưa có log' + (': ' + ', '.join(b.s(n) for n in sorted(nl, key=lambda n: natkey(b.s(n)))[:70]) if nl else '') + '.', f'{len(lk)} cổng lấy thông tin từ description vì không có LLDP.', 'LLDP được ưu tiên hơn description. Tên server lấy theo description.'], C['spine'])
        return p

    def allpages(b):
        P = [b.overview()] + b.spineleaf('phy') + [b.pairpage(t) for t in b.bord + b.other if any(b.log(k) for k in t)] + b.access() + b.oob() + b.l3over() + b.spineleaf('l3')
        for t in b.bord:
            q = b.vrfpage(t)
            if q:
                P.append(q)
        for f in b.leaf:
            q = b.vrftable(f)
            if q:
                P.append(q)
        P.append(b.notes())
        for n, q in enumerate(P):
            if n:
                q.name = f'{n + 1:02d} {q.name}'
        return P
