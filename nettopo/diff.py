"""So sánh hai phiên bản topology. Mỗi thay đổi: kind, sev(high|warn|info|minor), node, port, text, old, new."""
import re, difflib
from .parser import natkey
from .analyze import exv, CNET

KINDS = dict(node_add='Thêm thiết bị', node_del='Mất thiết bị', link_add='Thêm link', link_del='Mất link', link_move='Đổi đấu nối', port_change='Đổi cổng đầu xa',
             lldp_lost='Mất LLDP', lldp_back='Có LLDP', ip='Đổi IP', vrf='Đổi VRF', vlan='Đổi VLAN', po='Đổi port-channel/vPC', desc='Đổi description', route='Đổi static route',
             intf='Đổi interface', config='Đổi cấu hình khác', shut='Đổi trạng thái shutdown', state='Cổng up/down', hw='Đổi phần cứng')


def _cut(s, n=300):
    s = str(s)
    return s if len(s) <= n else s[:n] + '…'


def _rg(v):
    v = sorted(v)
    out, st, pv = [], None, None
    for x in v + [None]:
        if st is None:
            st = pv = x
        elif x is not None and x == pv + 1:
            pv = x
        else:
            out.append(f'{st}-{pv}' if pv != st else str(st))
            st = pv = x
    return ','.join(out)


def diff(A, B):
    """A, B: Topo cũ / mới"""
    out = []
    s = B.short

    def add(kind, sev, node, text, old='', new='', port=''):
        out.append(dict(kind=kind, sev=sev, node=node, port=port, text=text, old=_cut(old), new=_cut(new)))
    # --- thiết bị
    na, nb = set(A.nodes), set(B.nodes)
    for n in sorted(nb - na, key=natkey):
        r = B.nodes[n]['role']
        add('node_add', 'warn' if r in CNET or B.nodes[n]['log'] else 'info', n, f'Thêm {r} {n}')
    for n in sorted(na - nb, key=natkey):
        r = A.nodes[n]['role']
        add('node_del', 'high' if r in CNET or A.nodes[n]['log'] else 'warn', n, f'Không còn thấy {r} {n}')
    for n in sorted(set(B.D) - set(A.D), key=natkey):
        if n in na:
            add('node_add', 'info', n, f'{s(n)} lần đầu có log')
    # --- phần cứng (chỉ khi cả hai bản đều có show inventory / show version)
    for h in sorted(set(A.D) & set(B.D), key=natkey):
        x, y = A.D[h].get('hw') or {}, B.D[h].get('hw') or {}
        if x.get('sn') and y.get('sn') and x['sn'] != y['sn']:
            add('hw', 'high', h, f"{s(h)}: đổi serial, có thể đã thay thiết bị", x['sn'], y['sn'])
        if x.get('parts') and y.get('parts'):
            p, q = {z[0]: z[1:] for z in x['parts']}, {z[0]: z[1:] for z in y['parts']}
            for k in sorted(set(p) | set(q), key=natkey):
                if p.get(k) != q.get(k) and not re.search('chassis', k, re.I):
                    add('hw', 'info', h, f"{s(h)}: {'gỡ' if k not in q else 'lắp thêm' if k not in p else 'thay'} {k}", ' '.join(p.get(k, [])), ' '.join(q.get(k, [])))
    # --- link theo từng cổng của thiết bị có log

    def ports(T):
        P = {}
        for h in T.D:
            for z in T.adj[h]:
                if z['port'] and (z['me'] == 'a' or z['src'] == 'lldp' or z['down']):
                    P[(h, z['port'])] = z
        return P
    pa, pb = ports(A), ports(B)
    rep, st = set(), set()
    both = set(A.D) & set(B.D)
    for k in sorted(set(pa) | set(pb), key=lambda z: (natkey(z[0]), natkey(z[1]))):
        h, p = k
        if h not in both:
            continue
        x, y = pa.get(k), pb.get(k)
        z = y or x
        ident = frozenset([(h, p), (z['nbr'], z['nport'])])
        core = lambda q: q and (q['nbr'] in A.D or q['nbr'] in B.D or q['role'] if 'role' in q else B.nodes.get(q['nbr'], A.nodes.get(q['nbr'], {})).get('role') in CNET)
        sv = 'high' if core(x) or core(y) else 'warn'
        if x and not y:
            if ident not in rep:
                add('link_del', sv, h, f"{s(h)} {p}: mất link tới {x['nbr']} {x['nport']}".rstrip(), f"{x['nbr']} {x['nport']}", '', p)
        elif y and not x:
            if ident not in rep:
                add('link_add', 'warn' if sv == 'high' else 'info', h, f"{s(h)} {p}: thêm link tới {y['nbr']} {y['nport']}".rstrip(), '', f"{y['nbr']} {y['nport']}", p)
        elif x['nbr'] != y['nbr']:
            add('link_move', sv, h, f"{s(h)} {p}: chuyển từ {x['nbr']} sang {y['nbr']}", f"{x['nbr']} {x['nport']}", f"{y['nbr']} {y['nport']}", p)
        else:
            if bool(x['down']) != bool(y['down']):
                if ident not in rep:
                    add('state', (sv if y['down'] != 'shutdown' else 'warn') if y['down'] else 'info', h, f"{s(h)} {p} ↔ {s(y['nbr'])} {y['nport']}".rstrip() + (f": chuyển sang down ({y['down']})" if y['down'] else ': đã up lại'), x['down'] or 'up', y['down'] or 'up', p)
                    st.add((h, p))
                    st.add((y['nbr'], y['nport']))
            elif y.get('one') and not x.get('one') and ident not in rep:
                add('lldp_lost', 'high', h, f"{s(h)} {p} ↔ {s(y['nbr'])} {y['nport']}: chỉ còn một phía thấy LLDP", '', '', p)
            elif x['src'] == 'lldp' and y['src'] != 'lldp':
                add('lldp_lost', 'high' if sv == 'high' else 'warn', h, f"{s(h)} {p}: không còn thấy LLDP của {y['nbr']}, link có thể đang down", x['nport'], '', p)
            elif x['src'] != 'lldp' and y['src'] == 'lldp':
                add('lldp_back', 'info', h, f"{s(h)} {p}: đã thấy LLDP của {y['nbr']}", '', y['nport'], p)
            elif x['nport'] != y['nport']:
                net = B.nodes[y['nbr']]['role'] not in ('server', 'storage')
                if net and ident in rep:
                    continue
                add('port_change', 'warn' if net else 'minor', h, f"{s(h)} {p} ↔ {y['nbr']}: cổng đầu xa đổi {x['nport'] or '?'} → {y['nport'] or '?'}", x['nport'], y['nport'], p)
        rep.add(ident)
        # server thật phía sau cổng (serial/hostname LLDP) đổi trong khi description giữ nguyên
        if x and y and x['nbr'] == y['nbr'] and x['src'] == y['src'] == 'lldp' and x['lldp'] != y['lldp'] and x['lldp'][:9].count('-') == 1 and y['lldp'][:9].count('-') == 1:
            add('link_move', 'high', h, f"{s(h)} {p}: serial server phía sau thay đổi dù description giữ nguyên", x['lldp'], y['lldp'], p)
    # --- interface, VRF, VLAN, route
    F = [('ip', 'ip', 'warn', 'IP'), ('ip6', 'ip', 'info', 'IPv6'), ('vip', 'ip', 'warn', 'VIP'), ('vrf', 'vrf', 'high', 'VRF'), ('vlans', 'vlan', 'warn', 'trunk allowed VLAN'), ('acc', 'vlan', 'warn', 'access VLAN'),
         ('cg', 'po', 'warn', 'channel-group'), ('vpc', 'po', 'warn', 'vPC'), ('dot1q', 'vlan', 'warn', 'dot1q'), ('desc', 'desc', 'info', 'description')]
    for h in sorted(both, key=natkey):
        a, b = A.D[h], B.D[h]
        if a.get('hash') == b.get('hash') and a.get('hash'):
            continue
        if not a['cfg'] or not b['cfg']:
            continue
        ia, ib = a['intf'], b['intf']
        for i in sorted(set(ia) | set(ib), key=natkey):
            x, y = ia.get(i), ib.get(i)
            if x is None or y is None:
                e = y if x is None else x
                t = ', '.join(q for q in (', '.join(e.get('ip', [])), e.get('vrf', ''), e.get('desc', '')) if q)
                if i.startswith(('Vlan', 'Po', 'Lo', 'BE')) or t:
                    add('intf', 'warn', h, f"{s(h)}: {'thêm' if x is None else 'xóa'} {i}" + (f' ({t})' if t else ''), '' if x is None else t, t if x is None else '', i)
                continue
            for f, k, sv, nm in F:
                u, w = x.get(f, ''), y.get(f, '')
                if u != w:
                    if f in ('vlans', 'desc') and y.get('cg') and ia.get('Po' + y['cg'], {}).get(f, '') == u and ib.get('Po' + y['cg'], {}).get(f, '') == w:
                        continue
                    if f == 'vlans':
                        U, W = exv(u), exv(w)
                        d = ([f'thêm {_rg(W - U)}'] if W - U else []) + ([f'bỏ {_rg(U - W)}'] if U - W else [])
                        if not d:
                            continue
                        add(k, sv, h, f"{s(h)} {i}: {nm} {', '.join(d)}", u, w, i)
                    else:
                        j = lambda v: ', '.join(v) if isinstance(v, list) else v
                        add(k, sv, h, f"{s(h)} {i}: {nm} {j(u) or '(trống)'} → {j(w) or '(trống)'}", j(u), j(w), i)
            if bool(x.get('shut')) != bool(y.get('shut')) and (h, i) not in st:
                add('shut', 'warn', h, f"{s(h)} {i}: {'bị shutdown' if y.get('shut') else 'đã no shutdown'}", '', '', i)
        for v in sorted(set(a['vlan']) | set(b['vlan']), key=natkey):
            x, y = a['vlan'].get(v), b['vlan'].get(v)
            if x != y:
                f = lambda e: f"{e['name']} VNI {e['vni'] or '-'}" if e else ''
                add('vlan', 'info' if x is None else 'warn', h, f"{s(h)}: " + (f'thêm VLAN {v} ({f(y)})' if x is None else f'xóa VLAN {v} ({f(x)})' if y is None else f'VLAN {v}: {f(x)} → {f(y)}'), f(x), f(y))
        for v in sorted(set(a['vrf']) | set(b['vrf'])):
            x, y = a['vrf'].get(v), b['vrf'].get(v)
            if x is None or y is None:
                add('vrf', 'warn', h, f"{s(h)}: {'thêm' if x is None else 'xóa'} VRF {v}")
                continue
            if x['vni'] != y['vni']:
                add('vrf', 'high', h, f"{s(h)}: VRF {v} đổi L3VNI {x['vni']} → {y['vni']}", x['vni'], y['vni'])
            for t in sorted(set(y['routes']) - set(x['routes'])):
                add('route', 'warn', h, f"{s(h)} VRF {v}: thêm {t}", '', t)
            for t in sorted(set(x['routes']) - set(y['routes'])):
                add('route', 'warn', h, f"{s(h)} VRF {v}: bỏ {t}", t, '')
        if a['vpc'] != b['vpc']:
            add('po', 'high', h, f"{s(h)}: cấu hình vPC domain thay đổi", str(a['vpc']), str(b['vpc']))
        if a['cfg'] != b['cfg'] and not any(c['node'] == h and c['kind'] in ('intf', 'ip', 'vrf', 'vlan', 'po', 'desc', 'route', 'shut') for c in out):
            n = sum(1 for l in difflib.ndiff(a['cfg'].split('\n')[:0], []) if l) or 0
            add('config', 'info', h, f"{s(h)}: running-config thay đổi ở phần khác (ACL, SNMP, QoS, BGP…), xem tab Cấu hình")
    # đổi hàng loạt giống nhau (VLAN/VRF mới rải trên nhiều leaf) -> gộp
    rank = {'high': 0, 'warn': 1, 'info': 2, 'minor': 3}
    L = _collapse(sorted(out, key=lambda c: rank[c['sev']]), s)
    for c in L:     # thay đổi trên link: gắn cho cả hai đầu
        if c['kind'] in ('link_add', 'link_del', 'link_move', 'lldp_lost', 'lldp_back', 'port_change', 'state'):
            for P in (pa, pb):
                z = P.get((c['node'], c['port']))
                if z and z['nbr'] in B.nodes and z['nbr'] not in c['nodes']:
                    c['nodes'].append(z['nbr'])
    return L


def _collapse(L, short):
    G, order = {}, []
    for c in L:
        k = (c['kind'], c['sev'], c['old'], c['new'], c['port'], c['text'].replace(short(c['node']), '§')) if c['kind'] in ('vlan', 'vrf', 'intf', 'route', 'ip', 'config') else None
        if k is None:
            order.append(c)
        elif k in G:
            G[k]['nodes'].append(c['node'])
        else:
            G[k] = dict(c, nodes=[c['node']])
            order.append(G[k])
    for c in order:
        c.setdefault('nodes', [c['node']])
        if len(c['nodes']) > 1:
            t = c['text'].replace(short(c['node']), '', 1).lstrip(' :')
            c['text'] = f"{', '.join(short(n) for n in c['nodes'][:4])}" + (f" và {len(c['nodes']) - 4} thiết bị khác" if len(c['nodes']) > 4 else '') + f': {t}'
    return order


def cfgdiff(a, b):
    return [l for l in difflib.unified_diff((a or '').split('\n'), (b or '').split('\n'), 'cũ', 'mới', n=2, lineterm='')][2:3000]


def summary(L):
    r = dict(high=0, warn=0, info=0, minor=0)
    for c in L:
        r[c['sev']] += 1
    return r


def guard(A, B, L, pct=10):
    """Lý do phải chờ duyệt: mất quá nhiều link/thiết bị cùng lúc, thường do log thiếu."""
    lost = sum(c['kind'] in ('link_del', 'lldp_lost') or c['kind'] == 'state' and c['new'] == 'mất LLDP' for c in L)
    tot = max(len(A.links), 1)
    r = []
    if lost > max(5, tot * pct / 100):
        r.append(f'mất hoặc không thấy LLDP trên {lost} link (tổng {tot})')
    for n, d in A.D.items():
        x, y = len(d.get('lldp') or []), len((B.D.get(n) or {}).get('lldp') or []) if n in B.D else 0
        if n in B.D and x - y >= 4 and y < x * .6:
            r.append(f'{A.short(n)} chỉ còn {y}/{x} hàng xóm LLDP')
    gone = [n for n in A.D if n not in B.nodes]
    if gone:
        r.append(f"{len(gone)} thiết bị có log biến mất: {', '.join(A.short(n) for n in gone[:5])}")
    if A.spines and len(B.fabric) < len(A.fabric) * .95:
        r.append(f'số thiết bị fabric giảm từ {len(A.fabric)} xuống {len(B.fabric)}')
    return r
