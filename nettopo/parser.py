"""Đọc 'show running-config' và 'show lldp neighbors' từ file log.
Thử nghiệm đầy đủ với NX-OS; IOS/IOS-XE/IOS-XR hỗ trợ cú pháp cơ bản.
Mọi chuỗi đọc được đều bị loại ký tự HTML và che thông tin bí mật."""
import re, ipaddress, hashlib

MAX_LINE = 2000
_ANSI = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]|\x08')
_IFMAP = [('TwentyFiveGigE', 'Twe'), ('TwentyFiveGigabitEthernet', 'Twe'), ('HundredGigabitEthernet', 'Hu'), ('HundredGigE', 'Hu'),
          ('FortyGigabitEthernet', 'Fo'), ('FortyGigE', 'Fo'), ('TenGigabitEthernet', 'Te'), ('TenGigE', 'Te'), ('GigabitEthernet', 'Gi'),
          ('FastEthernet', 'Fa'), ('Bundle-Ether', 'BE'), ('port-channel', 'Po'), ('Port-channel', 'Po'), ('loopback', 'Lo'), ('Loopback', 'Lo'),
          ('MgmtEth', 'Mg'), ('Ethernet', 'Eth')]


def clean(s):
    return re.sub(r'[<>"&\'`\x00-\x1f]', '', s).strip()


def ifname(s):
    s = clean(s)
    for a, b in _IFMAP:
        if s.startswith(a):
            return b + s[len(a):].strip()
    return s


# ---------- che bí mật
_MASK = [
    (re.compile(r'(message-digest-key \d+ md5 (?:\d+ )?)\S+', re.I), r'\1***'),
    (re.compile(r'((?:password|secret|passphrase|key-string|pre-shared-key|authentication-key)(?: +\d+)? +)\S.*', re.I), r'\1***'),
    (re.compile(r'^(\s*(?:tacacs-server|radius-server) .*?key(?: +\d+)? +)\S+', re.I), r'\1***'),
    (re.compile(r'^(\s*key(?: +\d+)? +)(?!chain)(\S{6,}).*', re.I), r'\1***'),
    (re.compile(r'(snmp-server community +)\S+', re.I), r'\1***'),
    (re.compile(r'(snmp-server host \S+ .*?version +(?:1|2c) +)\S+', re.I), r'\1***'),
    (re.compile(r'(snmp-server user \S+).*', re.I), r'\1 ***'),
    (re.compile(r'(rmon event .*? trap +)\S+', re.I), r'\1***'),
    (re.compile(r'(\bauth(?:entication)? (?:md5|sha\S*) +)\S+( priv.*)?', re.I), r'\1***'),
    (re.compile(r'(ssh-(?:rsa|dss|ed25519) +)\S+', re.I), r'\1***'),
    (re.compile(r'(ospf authentication-key(?: +\d+)? +)\S+', re.I), r'\1***'),
    (re.compile(r'(crypto isakmp key +(?:\d+ +(?=\S+ +(?:address|hostname)))?)\S+', re.I), r'\1***'),
]


def mask(line):
    for r, t in _MASK:
        line = r.sub(t, line)
    return line


def _all(b, p):
    return [m.group(1) for x in b for m in [re.match(p, x)] if m]


def _one(b, p):
    r = _all(b, p)
    return r[0] if r else ''


def _ip(b):
    out = _all(b, r'ip(?:v4)? address (\d+\.\d+\.\d+\.\d+/\d+)')
    for x in b:
        m = re.match(r'ip(?:v4)? address (\d+\.\d+\.\d+\.\d+) (\d+\.\d+\.\d+\.\d+)', x)
        if m:
            try:
                out.append(f'{m.group(1)}/{ipaddress.ip_network("0.0.0.0/" + m.group(2)).prefixlen}')
            except ValueError:
                pass
    return out


_PROMPT = re.compile(r'^(?:RP/\S+?:)?([A-Za-z][\w.\-]{2,80})(?:\([\w\-]+\))?[#>]')


def _lldp_brief(L, start):
    out, pend = [], None
    for x in L[start + 1:]:
        if re.match(r'Total entries', x):
            return out, int(re.search(r'(\d+)', x).group(1))
        if _PROMPT.match(x):
            break
        m = re.match(r'^(.*?)\s+((?:mgmt|Mgmt|Eth|Gi|Te|Hu|Fo|Twe|Fa|Mg|BE|Po)\S*\d\S*|\S*Ethernet\S+|\S*GigE\S+)\s+(\d+)\s+([A-Z,]*)\s+(\S.*?)\s*$', ' ' + x if x[:1] == ' ' else x)
        if m:
            n = clean(m.group(1)) or pend or '?'
            out.append([n, ifname(m.group(2)), m.group(4), ifname(m.group(5))])
            pend = None
        elif x.strip():
            pend = clean((pend + ' ' if pend else '') + x.strip())
    return out, None


def _lldp_detail(L):
    out, cur = [], {}

    def flush():
        if cur.get('l') and (cur.get('n') or cur.get('c')):
            out.append([clean(cur.get('n') or cur['c']), ifname(cur['l']), clean(cur.get('cap', '')), ifname(cur.get('p', ''))])
        cur.clear()
    for x in L:
        m = re.match(r'^\s*(Chassis id|Port id|Local (?:Port id|Intf|Interface)|System Name|Enabled Capabilities)\s*:\s*(.*)$', x, re.I)
        if not m:
            continue
        k, v = m.group(1).lower(), m.group(2).strip()
        if k == 'chassis id':
            if cur.get('c') or cur.get('p'):
                loc = cur.pop('nextl', None)
                flush()
                if loc:
                    cur['l'] = loc
            cur['c'] = v
        elif k == 'port id':
            cur['p'] = v
        elif k.startswith('local'):
            if cur.get('l') and cur.get('c'):
                flush()
            cur['l'] = v
        elif k == 'system name':
            cur['n'] = '' if v.lower() in ('null', 'not advertised', '- not advertised') else v
        else:
            cur['cap'] = v
    flush()
    return out


_PORT = r'(?:Eth|mgmt|Po|Gi|Te|Hu|Fo|Twe|Fa|BE)\S*\d'
_STOP = re.compile(r'^(Device ID\s+Local|Capability codes|!Command|Building config|Current config|version \d|hostname )')


def _status(L):
    """'show interface status' và 'show interface brief' -> ({cổng: 'up' | lý do down}, các dòng đã dùng)"""
    out, used = {}, set()
    for k, x in enumerate(L):
        m = re.match(r'^Port\s+Name\s+Status\s+Vlan', x)
        brief = not m and re.match(r'^(Ethernet|Port|Port-channel|Interface)\s+(VLAN|VRF|Vlan)\b.*Status', x)
        if not m and not brief:
            continue
        a, b = (x.index('Status'), x.index('Vlan', x.index('Status'))) if m else (0, 0)
        if k and re.match(r'^-{8,}$', L[k - 1].strip()):
            used.add(k - 1)
        for j in range(k, len(L)):
            y = L[j]
            if j > k and (_PROMPT.match(y) or _STOP.match(y) or (j > k + 4 and re.match(r'^Port\s+Name|^(Ethernet|Port-channel|Port|Interface)\s+(VLAN|VRF|Vlan)', y))):
                break
            used.add(j)
            q = re.match(r'^(' + _PORT + r'[\d/.]*)\s', y)
            if not q:
                continue
            p = ifname(q[1])
            if m:
                t = clean(y[a:b]).lower()
                if t:
                    out[p] = 'up' if t in ('connected', 'up', 'monitoring') else {'notconnec': 'notconnect', 'xcvrabsen': 'sfpAbsent', 'sfpabsent': 'sfpAbsent', 'errdisabl': 'err-disabled'}.get(t.split()[0], t.split()[0])
            elif p not in out:
                t = re.search(r'\s(up|down)(?:\s+(\S.*?))?(?:\s{2,}|\s+(?:auto|\d+)\S*\(|$)', y)
                if t:
                    out[p] = 'up' if t[1] == 'up' else 'shutdown' if re.search('admin', t[2] or '', re.I) else 'down'
    return out, used


def _hw(L):
    """'show inventory' và 'show version' -> (dict(pid, sn, desc, ver, parts), các dòng đã dùng)"""
    h, used, parts = {}, set(), []
    for k, x in enumerate(L):
        m = re.match(r'^\s*NAME:\s*"([^"]*)"\s*,\s*DESCR:\s*"([^"]*)"', x)
        if m:
            used.add(k)
            for j in range(k + 1, min(k + 3, len(L))):
                q = re.match(r'^\s*PID:\s*(\S*)\s*,\s*VID:\s*([^,]*),\s*SN:\s*(\S*)', L[j])
                if q:
                    used.add(j)
                    p, sn = clean(q[1])[:60], clean(q[3])[:60]
                    sn = '' if sn.upper() == 'N/A' else sn
                    parts.append([clean(m[1])[:60], p, sn])
                    if 'pid' not in h and (re.search(r'chassis', m[1] + m[2], re.I) or not h and re.match(r'^(1|Switch 1)$', m[1])):
                        h.update(pid=p, sn=sn, desc=re.sub(r'(?i)[\s,]*chassis.*$', '', clean(m[2]))[:60])
                    break
        elif re.match(r'^(Cisco Nexus Operating System|Cisco IOS( XE| XR)? Software)', x) or (_PROMPT.match(x) and re.search(r'[#>]\s*sh\w* ver', x)):
            for j in range(k, min(k + 120, len(L))):
                y = L[j]
                if j > k and (_PROMPT.match(y) or re.match(r'^(!Command|Building config|Current config|version \d|\s*NAME:|\s*Device ID\s|hostname )', y)):
                    break
                used.add(j)
                for key, p in (('desc', r'^\s*cisco (Nexus\S*\s.*?|\S+)\s+(?:\(.*?\) )?(?:Chassis|processor)'), ('sn', r'^\s*Processor [Bb]oard ID (\S+)'), ('ver', r'^\s*(?:NXOS|system):\s+version (\S+)')):
                    q = re.match(p, y, re.I)
                    if q:
                        h.setdefault('v_' + key, clean(q[1])[:60])
    for key in ('desc', 'sn', 'ver'):
        v = h.pop('v_' + key, '')
        if v and not h.get(key):
            h[key] = v
    if h.get('desc') and not re.match(r'(?i)cisco', h['desc']):
        h['desc'] = 'Cisco ' + re.sub(r'^Nexus(\d+)\s+', r'Nexus \1 ', h['desc'])
    if parts:
        h['parts'] = parts[:400]
    return h, used


def parse(text, fname=''):
    """Trả về dict thiết bị, hoặc raise ValueError nếu không nhận ra log."""
    text = _ANSI.sub('', text).replace('\r\n', '\n').replace('\r', '\n').replace('\x00', '')
    L = [x[:MAX_LINE] for x in text.split('\n')]
    host = None
    for x in L:
        m = re.match(r'^(?:hostname|switchname)\s+(\S+)', x)
        if m:
            host = clean(m.group(1))
            break
    if not host:
        c = {}
        for x in L:
            m = _PROMPT.match(x)
            if m:
                c[m.group(1)] = c.get(m.group(1), 0) + 1
        if c:
            host = clean(max(c, key=c.get))
    if not host:
        raise ValueError('không tìm thấy hostname trong file')
    warn = []
    oper, used = _status(L)
    if used:
        L = [x for k, x in enumerate(L) if k not in used]
    hw, used = _hw(L)
    if used:
        L = [x for k, x in enumerate(L) if k not in used]
    # --- LLDP
    lldp = None
    hdr = [k for k, x in enumerate(L) if re.match(r'^\s*Device ID\s+Local Intf', x)]
    end = len(L)
    if hdr:
        lldp, tot = _lldp_brief(L, hdr[-1])
        end = hdr[0]
        end = next((k for k in range(max(0, end - 4), end) if L[k].startswith('Capability codes')), end)
        if tot is not None and tot != len(lldp):
            warn.append(f'LLDP ghi {tot} neighbor nhưng đọc được {len(lldp)}')
        if tot is None:
            warn.append('Bảng LLDP không có dòng Total entries, có thể bị cắt giữa chừng')
    elif any(re.match(r'^\s*Chassis id\s*:', x, re.I) for x in L):
        lldp = _lldp_detail(L)
        end = next(k for k, x in enumerate(L) if re.match(r'^\s*(Chassis id|Local Intf|Local Interface)\s*:', x, re.I))
    if hdr and any(re.match(r'^interface \S', x) for x in L[hdr[-1]:]) and not any(re.match(r'^interface \S', x) for x in L[:end]):
        L = L[next((k for k in range(hdr[-1], len(L)) if re.match(r'^Total entries', L[k])), hdr[-1]) + 1:]     # show lldp đứng trước show run
        end = len(L)
    # --- running-config
    S, order, cur = {}, [], None
    start = next((k for k, x in enumerate(L[:end]) if re.search(r'^!Command: show running|^Building configuration|^Current configuration|^version \d', x)), None)
    if start is None:
        start = next((k for k, x in enumerate(L[:end]) if re.match(r'^(hostname|switchname) ', x)), None)
    has_run = start is not None and any(re.match(r'^interface \S', x) for x in L[start:end])
    cfg, taken = [], ''
    if has_run:
        for x in L[start:end]:
            if _PROMPT.match(x) and not x.startswith('interface'):
                continue
            m = re.match(r'^!Time: (.*)$', x)
            if m:
                taken = clean(m.group(1))
            if x.startswith('!') or not x.strip():
                if x.startswith('!'):
                    cur = None if len(x.strip()) == 1 else cur
                continue
            x = mask(x.rstrip())
            cfg.append(x)
            if x[0] not in ' \t':
                cur = clean(x)
                if cur not in S:
                    S[cur] = []
                    order.append(cur)
            elif cur is not None:
                S[cur].append(clean(x))
    I, V, VL, vpc = {}, {}, {}, None
    for k in order:
        b = S[k]
        m = re.match(r'^interface (?:preconfigure )?(\S+(?: \d\S*)?)(?: l2transport| point-to-point)?$', k)
        if m:
            e = dict(desc=_one(b, r'description (.*)'), ip=_ip(b), ip6=_all(b, r'ipv6 address ([0-9a-fA-F:]+\S*)'),
                     vrf=_one(b, r'(?:vrf member|vrf forwarding|ip vrf forwarding|vrf) (\S+)'),
                     cg=_one(b, r'channel-group (\d+)') or _one(b, r'bundle id (\d+)'), vpc=_one(b, r'vpc (\d+)$'),
                     vip=_all(b, r'(?:address|ip|\d+ ip) (\d+\.\d+\.\d+\.\d+)(?: primary)?$'), any='fabric forwarding mode anycast-gateway' in b,
                     vlans=','.join(re.sub(r'^add +', '', v) for v in _all(b, r'switchport trunk allowed vlan (.*)')), acc=_one(b, r'switchport access vlan (\d+)'),
                     dot1q=_one(b, r'encapsulation dot1q (\d+)'), fwd='ip forward' in b, peerlink='vpc peer-link' in b,
                     shut='shutdown' in b, mtu=_one(b, r'mtu (\d+)'))
            I[ifname(m.group(1))] = {q: w for q, w in e.items() if w}
        elif re.match(r'^vrf (context|definition) \S+$', k) or re.match(r'^vrf \S+$', k):
            V[k.split()[-1]] = dict(vni=_one(b, r'vni (\d+)'), routes=sorted(x for x in b if re.match(r'ip(v6)? route ', x)))
        elif re.match(r'^vlan \d+$', k):
            VL[k[5:]] = dict(name=_one(b, r'name (.*)'), vni=_one(b, r'vn-segment (\d+)'))
        elif k.startswith('vpc domain'):
            vpc = dict(id=k.split()[-1], ka=_one(b, r'peer-keepalive destination (\S+)'), virt=any(x.startswith('virtual peer-link') for x in b))
    bgp = next((k.split()[-1] for k in order if re.match(r'^router bgp \S+$', k)), '')
    if not has_run and lldp is None and not oper and not hw:
        raise ValueError('không thấy show running-config, show lldp neighbors, show interface status hay show inventory')
    d = dict(host=host, file=clean(fname)[:200], warn=warn)
    if lldp is not None:
        d['lldp'] = sorted(lldp, key=lambda z: natkey(z[1]))
    if has_run:
        ver = next((clean(k)[8:60] for k in order if k.startswith('version ')), '')
        d.update(intf=I, vrf=V, vlan=VL, vpc=vpc, asn=bgp, ospf=any(k.startswith('router ospf') for k in order), ver=re.sub(r'\s*Bios:.*', '', ver), cfg='\n'.join(cfg), taken=taken)
        if not any(re.match(r'(end$|line |router |boot )', x) for x in cfg):
            warn.append('running-config có thể bị cắt giữa chừng')
    if oper:
        d['oper'] = oper
    if hw:
        d['hw'] = hw
    d['hash'] = devhash(d)
    return d


def devhash(d):
    import json
    core = {k: d.get(k) for k in ('lldp', 'cfg')}
    if d.get('oper'):
        core['oper'] = d['oper']
    if d.get('hw'):
        core['hw'] = d['hw']
    return hashlib.sha256(json.dumps(core, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def when(taken):
    """'Wed Dec 23 13:56:27 2026' -> epoch (0 nếu không đọc được)"""
    import datetime
    for x in (re.sub(r'\s+', ' ', taken or ''),):
        try:
            return datetime.datetime.strptime(x, '%a %b %d %H:%M:%S %Y').timestamp()
        except ValueError:
            return 0


def natkey(s):
    return [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', s)]
