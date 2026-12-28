"""Dựng đồ thị kết nối từ dữ liệu thiết bị. LLDP được ưu tiên; description/port-channel chỉ dùng khi cổng không có LLDP."""
import re, ipaddress, collections
from .parser import natkey, ifname, when

ROLE_RULES = [
    ['spine', r'SPINE'], ['bgw', r'BGW|BORDER'], ['mgmt', r'[._-]MGT|[._-]MGMT|OOB'],
    ['leaf', r'LEAF[._-]?BYPASS'], ['lsv', r'SERVICE[._-]?\d|LSV|LEAF[._-]?SERVICE'], ['leaf', r'LEAF'],
    ['lb', r'(^|[._-])LB([._-]|\d|$)|BIGIP|^F5'], ['firewall', r'(^|[._-])FW|SRX\d|FIREWALL|FG\d+[A-Z]|PALO|ASA\d'],
    ['ips', r'(^|[._-])IPS([._-]|$)'], ['waf', r'(^|[._-])WAF'], ['router', r'(^|[._-])(MX\d+|ASR\d*|NCS\d*|PE\d+|ROUTER)'],
    ['storage', r'nas\d|[._-]osd|ceph|backup|[._-]sm-\d|storage'], ['switch', r'N\dK|N9\d|NX\d|CISCO|CATALYST|(^|[._-])SW\d*'],
]
DEFAULTS = dict(role_rules=ROLE_RULES, rename=[], stale_days=30)
NET = ('spine', 'bgw', 'lsv', 'leaf', 'switch', 'mgmt', 'router', 'firewall', 'lb', 'ips', 'waf')
CNET = ('spine', 'bgw', 'lsv', 'leaf')
canon = lambda n: re.sub(r'[^A-Z0-9]', '', n.upper())
ANON = re.compile(r'Adapter|fw_version|^[0-9A-Fa-f]{8}-|^([0-9a-f]{4}\.){2}|^localhost|^\?$|Ethernet Controller', re.I)
RP = r'(?:Eth(?:ernet)?|Gi\w*|Te\w*|Hu\w*|Fo\w*)\d[\d/.]*|(?:et|xe|ge)-\d[\d/]*|x\d+|port\d+|\d\.\d'


def split_desc(d):
    """description -> (tên thiết bị, cổng đầu xa, rack)"""
    d = re.sub(r'^(?:connected[-_ ]to[-_ ]|connect[-_ ]to[-_ ]|link[-_ ]to[-_ ]|to[-_ ])', '', d.strip(), flags=re.I)
    port = ''
    m = re.search(r'(?:[-_ ]+(?:RE\d[-_])?(?:Port[-_ ]?)?|_)(' + RP + r')$', d, re.I)
    if m:
        port = m.group(1)
        d = d[:m.start()]
    sv = re.search(r'[._]NTH\d+\.([A-Z]\d\d)\.\w+\.(SV\d+)', d)
    rk = re.search(r'(?:^|[._-])([A-Da-d]\d\d)(?=[._-]|$)', d)
    rack = (sv.group(1) + ' ' + sv.group(2)) if sv else (rk.group(1).upper() if rk else '')
    key = (sv.group(1) + sv.group(2)) if sv else ''
    site = re.match(r'^([A-Z]{3}\d{4})[._-]', d)
    if site:
        d = re.sub(r'_[A-Z]{3}\d{4}_.*$', '', d)
    else:
        d = re.sub(r'[._][A-Z]{3}\d{4}[-_.].*$', '', d)
    for _ in range(3):
        d = re.sub(r'(?:[-_. ]+(?:bond\d.*|10G[eE].*|Bundle\d.*|LACP\w*|Reth\d+|ae\d[\d.]*|Po\d+|DATA|EXT-?\d*|Nic\d.*|RE\d|port[\d_.]+.*|10GEP\d|trunk|INT-?\d*)|_)$', '', d, flags=re.I)
    d = re.sub(r'[_ ]\d+\.\d+\.\d+\.\d+$', '', d)
    return d.strip(' ._-'), ifname(port) if port else '', rack, key


def exv(s):
    r = set()
    for q in (s or '').split(','):
        if re.match(r'^\d+(-\d+)?$', q.strip()):
            z = q.strip().split('-')
            r |= set(range(int(z[0]), min(int(z[-1]), 4095) + 1))
    return r


class Topo:
    def __init__(self, devs, cfg=None):
        self.D = {h: self._fill(d) for h, d in devs.items()}
        self.cfg = dict(DEFAULTS, **(cfg or {}))
        self.rules = [(r, re.compile(p, re.I)) for r, p in self.cfg['role_rules']]
        self.ren = [(re.compile(a, re.I), b) for a, b in self.cfg.get('rename', [])]
        self.known = {canon(h): h for h in self.D}
        self.LL = {h: {l: (n, p, c) for n, l, c, p in d['lldp']} for h, d in self.D.items()}
        self.notes = []
        self._links()
        self._fabric()

    @staticmethod
    def _fill(d):
        d = dict(d)
        for k, v in (('lldp', []), ('intf', {}), ('vrf', {}), ('vlan', {}), ('vpc', None), ('asn', ''), ('cfg', ''), ('taken', ''), ('ospf', False), ('oper', {}), ('last', {}), ('hw', {})):
            if d.get(k) is None:
                d[k] = v
        return d

    def role(self, n):
        for r, p in self.rules:
            if p.search(n):
                return r
        return 'server'

    def ip(self, h, i):
        return (self.D[h]['intf'].get(i, {}).get('ip') or [''])[0] if h in self.D else ''

    def host_of(self, name):
        """khớp tên LLDP/description với thiết bị đã có log"""
        c = canon(name)
        if c in self.known:
            return self.known[c]
        c1 = canon(name.split('.')[0])
        return self.known.get(c1) if len(c1) > 5 else None

    def desc(self, h, i):
        I = self.D[h]['intf']
        e = I.get(i, {})
        return e.get('desc') or (I.get('Po' + e['cg'], {}).get('desc', '') if e.get('cg') else '')

    # ---------- trạng thái cổng
    def state(self, h, p):
        """'' là up hoặc không rõ, còn lại là lý do down"""
        d = self.D.get(h)
        if not d or not p:
            return ''
        e = d['intf'].get(p, {})
        if e.get('shut') or e.get('cg') and d['intf'].get('Po' + e['cg'], {}).get('shut'):
            return 'shutdown'
        if p in self.LL[h]:
            return ''
        o = d['oper'].get(p)
        if o:
            return '' if o == 'up' else 'shutdown' if o in ('disabled', 'shutdown') else o
        return 'mất LLDP' if p in d['last'] else ''

    # ---------- link
    def _links(self):
        self.nodes = {}
        self.links = []      # a, ap, b, bp, src(lldp|desc), po, vpc, desc, rack, lldp_name
        for h in self.D:
            self.nodes[h] = dict(name=h, role=self.role(h), log=True, rack='')
        seen = set()
        for h, d in self.D.items():
            I = d['intf']
            # tên LLDP trùng nhau trên nhiều port-channel (cluster firewall) -> phải dựa vào description
            pos = collections.defaultdict(set)
            for l, (n, p, c) in self.LL[h].items():
                pos[n].add(I.get(l, {}).get('cg') or l)
            was = {i: z for i, z in d['last'].items() if self.state(h, i) not in ('', 'mất LLDP')}
            ports = set(self.LL[h]) | set(was) | {i for i, e in I.items() if re.match(r'^(Eth|Gi|Te|Hu|Fo|Twe|Fa|mgmt|Mg)', i) and '.' not in i and (e.get('desc') or e.get('cg'))}
            for i in sorted(ports, key=natkey):
                e = I.get(i, {})
                po = e.get('cg', '')
                de = self.desc(h, i)
                dn, dp, rk, dk = split_desc(de) if de else ('', '', '', '')
                if not de and po and not I.get('Po' + po, {}).get('peerlink'):
                    dn = f"Po{po} chưa rõ" + (f" (vPC domain {d['vpc']['id']})" if d['vpc'] and I.get('Po' + po, {}).get('vpc') else f' ({self.short(h)})')
                old = i not in self.LL[h] and i in was
                ll = (was[i][0], was[i][3], was[i][2]) if old else self.LL[h].get(i)
                own = e.get('desc', '')
                one = False
                if ll and not old:
                    k = self.host_of(ll[0])
                    if k and k != h and self.LL[k] and not i.startswith('mgmt'):
                        q = self.LL[k].get(ll[1])
                        if not q or self.host_of(q[0]) != h:
                            # chỉ một phía thấy LLDP: log mới hơn được ưu tiên
                            ta, tb = when(d['taken']) or d.get('ts', 0), when(self.D[k]['taken']) or self.D[k].get('ts', 0)
                            if tb > ta + 600:
                                ll = None
                            else:
                                one = True
                if ll:
                    n, p, cap = ll
                    k = self.host_of(n)
                    if k:
                        name = k
                    else:
                        n2 = re.sub(r'(_RE\d)$', '', re.sub(r'\.[a-z]+\.(vn|com|net|local|lan)$', '', n))
                        dr = self.role(dn) if dn else None
                        toks = lambda s: {t for t in re.split(r'[._\- ]+', s.upper()) if len(t) > 2 and not re.match(r'^[A-Z]{3}\d{4}$', t)}
                        if ANON.search(n):
                            name = dn or f'(chưa rõ) {p}'
                        elif dn and dr in ('server', 'storage') and self.role(n2) in ('server', 'storage'):
                            name = dn
                        elif dn and len(pos[n]) > 1 and self.role(n2) in ('firewall', 'lb') and not n2.upper().startswith(dn.upper()):
                            name = dn
                        elif dn and not (toks(n2) & toks(dn)) and dr == 'lb' and self.role(n2) == 'lb':
                            name = dn
                        elif dn and self.role(n2) == 'server' and dr != 'server':
                            name = dn
                        elif dn and not (toks(n2) & toks(dn)) and self.role(n2) == 'server':
                            name = dn
                        else:
                            name = n2
                    src, rp = 'desc' if old else 'lldp', p
                else:
                    if not dn or re.search(r'peer-?link', de, re.I) or i.startswith('mgmt'):
                        continue
                    k = self.host_of(dn)
                    name, src, rp, cap = k or dn, 'desc', dp, ''
                if name == h:
                    continue
                if k:
                    key = frozenset([(h, i), (k, rp)])
                    if src == 'desc' and k and any((k, rp) == (x['a'], x['ap']) or (k, rp) == (x['b'], x['bp']) for x in self.links if rp):
                        continue
                    if rp and key in seen:
                        continue
                    seen.add(key)
                pc = I.get('Po' + po, {}) if po else {}
                self.links.append(dict(a=h, ap=i, b=name, bp=rp, src=src, po=po, vpc=pc.get('vpc', ''), rack=rk, desc=de, lldp=ll[0] if ll else '', key=dk,
                                       peer=bool(pc.get('peerlink')), l3=bool(e.get('ip') or pc.get('ip')), dport=dp, one=one))
        self._merge_names()
        for x in self.links:
            x['down'] = (self.state(x['a'], x['ap']) or self.state(x['b'], x['bp'])) if x['src'] != 'lldp' or x['one'] else next((t for t in (self.state(x['a'], x['ap']), self.state(x['b'], x['bp'])) if t == 'shutdown'), '')
            for s in ('a', 'b'):
                n = x[s]
                if n not in self.nodes:
                    self.nodes[n] = dict(name=n, role=self.role(n), log=False, rack=x['rack'])
                elif x['rack'] and not self.nodes[n]['rack'] and s == 'b':
                    self.nodes[n]['rack'] = x['rack']
        # link 2 chiều: cùng 1 cặp cổng đã được loại bằng 'seen'
        self.adj = collections.defaultdict(list)
        for n, x in enumerate(self.links):
            x['id'] = n
            self.adj[x['a']].append(dict(x, me='a', port=x['ap'], nbr=x['b'], nport=x['bp']))
            self.adj[x['b']].append(dict(x, me='b', port=x['bp'], nbr=x['a'], nport=x['ap'], po='', vpc=''))
        for n in self.adj:
            self.adj[n].sort(key=lambda z: (natkey(z['port'] or '~'), z['nbr']))

    def _merge_names(self):
        """gộp tên khác dấu ngăn cách (FWVDI.01 / FW_VDI_01) và server cùng vị trí rack.SV"""
        cnt = collections.Counter()
        disp = {}
        ck = lambda x: 'K' + x['key'] if x['key'] else canon(re.sub(r'(?<=[._-])[A-D]\d\d[._-]', '', x['b'])) if self.role(x['b']) in ('firewall', 'lb', 'router', 'switch', 'ips') else canon(x['b'])
        for x in self.links:
            if x['b'] in self.D:
                continue
            c = ck(x)
            cnt[(c, x['b'])] += 1 + (x['src'] == 'lldp')
        for (c, n), k in sorted(cnt.items(), key=lambda z: (-z[1], z[0][1])):
            disp.setdefault(c, n)
        for x in self.links:
            if x['b'] not in self.D:
                c = ck(x)
                x['b'] = disp[c]

    # ---------- fabric
    def short(self, n):
        s = re.sub(r'^[A-Z]{3}\d{4}[._-]', '', n)
        s = re.sub(r'(?:^|(?<=[._-]))NX?\d{3,5}[A-Z\-]*[._-]', '', s)
        s = re.sub(r'^[A-D]\d\d[._-]', '', s)
        for a, b in self.ren:
            s = a.sub(b, s)
        return s or n

    def famno(self, n):
        s = self.short(n)
        m = re.match(r'^(.*?)[._-]?(\d+)$', s)
        return (m.group(1), int(m.group(2))) if m else (s, 0)

    def _fabric(self):
        self.spines = sorted((n for n, d in self.nodes.items() if d['role'] == 'spine'), key=natkey)
        fab = set()
        for s in self.spines:
            fab |= {z['nbr'] for z in self.adj[s] if self.nodes[z['nbr']]['role'] in ('leaf', 'lsv', 'bgw', 'switch') and not z['port'].startswith('mgmt') and not z['nport'].startswith('mgmt')}
        self.fabric = fab
        lo = {self.ip(h, i).split('/')[0]: h for h in self.D for i in self.D[h]['intf'] if i.startswith('Lo') and self.ip(h, i)}
        cand = set(fab) | {h for h in self.D if self.nodes[h]['role'] in ('leaf', 'lsv', 'bgw')}
        pair, info = {}, {}
        for h in sorted(cand & set(self.D), key=natkey):
            d = self.D[h]
            if not d['vpc']:
                continue
            pl = [z for z in self.adj[h] if z['peer'] or (z['nbr'] in self.D and self.D[z['nbr']]['intf'].get('Po' + self.D[z['nbr']]['intf'].get(z['nport'], {}).get('cg', '-'), {}).get('peerlink'))]
            peer = pl[0]['nbr'] if pl else lo.get(d['vpc']['ka'])
            if peer and peer not in pair and h not in pair and peer != h:
                pair[h], pair[peer] = peer, h
                info[frozenset((h, peer))] = dict(dom=d['vpc']['id'], virt=d['vpc']['virt'], links=[(z['port'], z['nport'], z['down']) for z in pl], sure=True)
        fams = collections.defaultdict(dict)
        for n in cand:
            f, k = self.famno(n)
            fams[f][k] = n
        for f, g in fams.items():
            for k in sorted(g):
                a, b = g[k], g.get(k + 1)
                if k % 2 and b and a not in pair and b not in pair:
                    pair[a], pair[b] = b, a
                    src = a if a in self.D and self.D[a]['vpc'] else b if b in self.D and self.D[b]['vpc'] else None
                    v = self.D[src]['vpc'] if src else None
                    info[frozenset((a, b))] = dict(dom=v['id'], virt=v['virt'], links=[], sure=True, ka=v['ka']) if v else dict(dom='', virt=False, links=[], sure=False)
        self.pair, self.pairinfo = pair, info
        self.families = collections.OrderedDict()
        order = {'lsv': 0, 'bgw': 1, 'leaf': 2, 'switch': 3}
        for f in sorted(fams, key=lambda f: (order.get(self.nodes[next(iter(fams[f].values()))]['role'], 9), natkey(f))):
            P, done = [], set()
            for k in sorted(fams[f]):
                n = fams[f][k]
                if n in done:
                    continue
                q = pair.get(n)
                t = tuple(sorted((n, q), key=lambda z: self.famno(z)[1])) if q and q in fams[f].values() else (n,)
                done |= set(t)
                P.append(t)
            self.families[f] = dict(name=f, role=self.nodes[P[0][0]]['role'], pairs=P)

    def info(self, t):
        return self.pairinfo.get(frozenset(t)) if len(t) == 2 else None

    def uplinks(self, n):
        return [z for z in self.adj[n] if z['nbr'] in self.spines]

    def access(self, n):
        """link không phải spine, peer-link, mgmt"""
        p = self.pair.get(n)
        return [z for z in self.adj[n] if z['nbr'] not in self.spines and not (z['nbr'] == p and (z['peer'] or (self.D.get(p) and self._ispl(p, z['nport'])))) and not z['port'].startswith(('mgmt', 'Mg')) and not z['nport'].startswith(('mgmt', 'Mg'))]

    def _ispl(self, h, port):
        I = self.D[h]['intf']
        return I.get('Po' + I.get(port, {}).get('cg', '-'), {}).get('peerlink', False)

    def mgmt(self, n):
        return [z for z in self.adj[n] if z['port'].startswith(('mgmt', 'Mg'))]

    def groupname(self, n):
        return re.sub(r'[\s._-]*\d+$', '', self.short(n)) or n

    # ---------- kiểm tra bất thường
    def idle(A):
        """các cặp leaf trong fabric mà cả hai con chưa có log: không vẽ, không liệt kê. Chưa leaf nào có log thì giữ hết"""
        P = [t for g in A.families.values() if g['role'] == 'leaf' and any(n in A.fabric for t in g['pairs'] for n in t) for t in g['pairs']]
        log = lambda t: any(A.nodes[n]['log'] for n in t)
        return {n for t in P if not log(t) for n in t} if any(map(log, P)) else set()

    def checks(self):
        out = []
        add = lambda sev, node, t: out.append(dict(sev=sev, node=node, text=t))
        D = self.D
        s = self.short
        # LLDP lệch description
        for x in self.links:
            if x['src'] != 'lldp' or not x['desc'] or x['peer']:
                continue
            dn, dp, _, _ = split_desc(x['desc'])
            rb = self.nodes[x['b']]['role']
            ln = re.sub(r'(_RE\d)$', '', x['lldp'])
            if rb in ('server', 'storage'):
                if not ANON.search(ln) and re.search(r'\d{6,}', ln) and re.search(r'\d{6,}', dn) and canon(ln) != canon(dn):
                    add('warn', x['a'], f"{s(x['a'])} {x['ap']}: description ghi {dn}, LLDP báo {ln}")
            elif x['b'] in D or rb in ('router', 'switch', 'leaf', 'spine', 'bgw', 'lsv'):
                nd, nl = re.findall(r'\d+', dn)[-1:], re.findall(r'\d+', ln)[-1:]
                if dn and canon(dn) != canon(ln) and nd != nl:
                    add('warn', x['a'], f"{s(x['a'])} {x['ap']}: description ghi {dn}, LLDP báo {ln}")
                elif dp and x['bp'] and re.match(r'^Eth\d', dp) and dp != x['bp']:
                    add('warn', x['a'], f"{s(x['a'])} {x['ap']}: description ghi cổng {dp}, LLDP báo {x['bp']}")
        # vPC hai chân đi tới hai server khác nhau (dựa vào serial/hostname LLDP)
        for x in self.links:
            if x.get('one') and not x['down']:
                add('high', x['b'], f"{s(x['a'])} {x['ap']} thấy LLDP của {s(x['b'])} {x['bp']} nhưng phía {s(x['b'])} không thấy lại")
        for x in self.links:
            if x['down']:
                core = self.nodes[x['a']]['role'] in CNET and self.nodes[x['b']]['role'] in CNET
                add('info' if x['down'] == 'shutdown' else 'high' if core else 'warn', x['a'], f"{s(x['a'])} {x['ap']} ↔ {s(x['b'])} {x['bp']}: đang down ({x['down']})".replace(' :', ':'))
        done = set()
        for a, b in self.pair.items():
            if a not in D or b not in D or (b, a) in done:
                continue
            done.add((a, b))
            sid = lambda h: {e.get('cg'): self.LL[h][i][0] for i, e in D[h]['intf'].items() if e.get('cg') and i in self.LL[h] and re.match(r'^[0-9A-F]{8}-', self.LL[h][i][0])}
            A, B = sid(a), sid(b)
            for po in sorted(set(A) & set(B), key=natkey):
                if A[po] != B[po]:
                    ea = D[a]['intf'].get('Po' + po, {}).get('desc', '')
                    add('high', b, f"vPC Po{po} của {s(a)}/{s(b)} đi tới hai server có serial khác nhau, khả năng cắm chéo ({split_desc(ea)[0] or ea})")
        # SVI anycast lệch IP / VRF
        fam = collections.defaultdict(lambda: collections.defaultdict(list))
        for h, d in D.items():
            for i, e in d['intf'].items():
                if i.startswith('Vlan') and e.get('any'):
                    vni = d['vlan'].get(i[4:], {}).get('vni', '')
                    if vni:
                        fam[(i, vni)][(e.get('vrf', ''), (e.get('ip') or [''])[0])].append(h)
        for (i, vni), g in sorted(fam.items(), key=lambda z: natkey(z[0][0])):
            ips = {k[1] for k in g if k[1]}
            vr = {k[0] for k in g}
            if len(ips) > 1:
                add('high', '', f"{i} (VNI {vni}) có gateway khác nhau: " + '; '.join(f"{ip} trên {self._few([h for k, hs in g.items() if k[1] == ip for h in hs])}" for ip in sorted(ips)))
            if len(vr) > 1:
                add('high', '', f"{i} (VNI {vni}) nằm ở nhiều VRF: " + '; '.join(f"{v} trên {self._few([h for k, hs in g.items() if k[0] == v for h in hs])}" for v in sorted(vr)))
        vv = collections.defaultdict(lambda: collections.defaultdict(list))
        for h, d in D.items():
            for v, e in d['vrf'].items():
                if e['vni']:
                    vv[e['vni']][v].append(h)
        for vni, g in vv.items():
            if len(g) > 1:
                add('high', '', f"L3VNI {vni} gán cho nhiều VRF: " + '; '.join(f"{v} trên {self._few(hs)}" for v, hs in g.items()))
        nc = collections.defaultdict(list)
        for h, d in D.items():
            for v in sorted({e['vrf'] for e in d['intf'].values() if e.get('vrf')} - set(d['vrf'])):
                nc[v].append(h)
        for v, hs in nc.items():
            add('warn', hs[0], f"VRF {v} được gán cho interface nhưng không có vrf context trên {self._few(hs)}")
        # SVI có VRRP nhưng không trunk
        for h, d in D.items():
            tr = set()
            full = False
            for i, e in d['intf'].items():
                if i.startswith('Po') and not e.get('peerlink'):
                    tr |= exv(e.get('vlans', ''))
            for i, e in d['intf'].items():
                if i.startswith('Vlan') and e.get('vip') and not e.get('any') and tr and int(i[4:]) not in tr:
                    add('warn', h, f"{s(h)} {i} có IP và VRRP nhưng không nằm trên trunk nào")
        # trùng IP, lệch subnet link L3
        own = collections.defaultdict(set)
        for h, d in D.items():
            for i, e in d['intf'].items():
                if not e.get('any') and not e.get('vrf'):
                    for a in e.get('ip', [])[:1]:
                        own[a.split('/')[0]].add((h, i))
        for a, g in own.items():
            if len(g) > 1:
                add('high', '', f"IP {a} bị trùng: " + ', '.join(f'{s(h)} {i}' for h, i in sorted(g)))
        for x in self.links:
            if x['b'] in D:
                p, q = self.ip(x['a'], x['ap']), self.ip(x['b'], x['bp'])
                if p and q and not x['ap'].startswith('mgmt') and ipaddress.ip_interface(p).network != ipaddress.ip_interface(q).network:
                    add('high', x['a'], f"Link {s(x['a'])} {x['ap']} ({p}) và {s(x['b'])} {x['bp']} ({q}) khác subnet")
        dom = collections.defaultdict(set)
        for t, v in self.pairinfo.items():
            if v['sure'] and v['dom']:
                dom[v['dom']].add(tuple(sorted(t)))
        for k, g in dom.items():
            if len(g) > 1:
                add('info', '', f"vPC domain {k} dùng cho nhiều cặp: " + '; '.join('/'.join(s(z) for z in t) for t in sorted(g)))
        rank = {'high': 0, 'warn': 1, 'info': 2}
        return sorted(out, key=lambda z: rank[z['sev']])

    def _few(self, hs):
        hs = sorted(set(hs), key=natkey)
        return ', '.join(self.short(h) for h in hs[:4]) + (f' và {len(hs) - 4} thiết bị khác' if len(hs) > 4 else '')
