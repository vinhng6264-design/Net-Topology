"""Danh mục thiết bị: gộp dữ liệu từ log, từ tên thiết bị và phần người dùng nhập tay."""
import io, re, time
from .parser import natkey, when
from .icons import ROLES

NET = ('spine', 'leaf', 'lsv', 'bgw', 'switch', 'mgmt', 'router', 'firewall', 'lb', 'ips', 'waf')
MANUAL = dict(model='Model', serial='Serial', loc='Vị trí', owner='Đơn vị quản lý', expire='Hết hạn bảo hành', note='Ghi chú')
_MODEL = [(r'NX(\d{4,5}[A-Z]*)', 'Cisco Nexus {}'), (r'N([35679])K', 'Cisco Nexus {}000'), (r'FG(\d+[A-Z]*)', 'Fortinet FortiGate {}'), (r'SRX(\d+)', 'Juniper SRX{}'),
          (r'MX(\d+)', 'Juniper MX{}'), (r'QFX(\d+)', 'Juniper QFX{}'), (r'I(\d{4,5})(?=[._-]*LB)', 'F5 BIG-IP i{}'), (r'BIGIP', 'F5 BIG-IP'), (r'ASR(\d+)', 'Cisco ASR {}'), (r'NCS(\d+)', 'Cisco NCS {}')]


def guess(name):
    for p, t in _MODEL:
        m = re.search(r'(?:^|[._-])' + p + r'(?=[._-]|$)', name, re.I)
        if m:
            return t.format(*(x.upper() if x else '' for x in m.groups()))
    return ''


def ipname(name):
    """'server-...-10000002015' -> 10.0.2.15"""
    m = re.search(r'(?:^|\D)(10|172|192)(\d{3})(\d{3})(\d{3})$', name)
    v = [int(x) for x in m.groups()] if m else []
    return '.'.join(map(str, v)) if v and max(v) < 256 else ''


def row(A, n, man=None, seen=None):
    nd, d, man = A.nodes[n], A.D.get(n), man or {}
    hw = (d or {}).get('hw') or {}
    m = re.match(r'^([A-Z]{3}\d{4}[A-Z]*)[._-]', n)
    r = dict(n=n, role=nd['role'], rolename=ROLES.get(nd['role'], nd['role']), net=nd['role'] in NET, log=bool(d), site=m[1] if m else '', auto={})
    model = hw.get('desc') or hw.get('pid') or ''
    r['model'], r['msrc'] = (man['model'], 'tay') if man.get('model') else (model, 'log') if model else (guess(n), 'tên')
    r['pid'] = hw.get('pid', '')
    r['serial'], r['ssrc'] = (hw['sn'], 'log') if hw.get('sn') else (man.get('serial', ''), 'tay')
    r['loc'] = man.get('loc') or nd['rack']
    r['ver'] = (d or {}).get('ver', '') or hw.get('ver', '')
    ip = A.ip(n, 'mgmt0').split('/')[0] if d else ''
    r['mgmt'], r['isrc'] = (ip, 'log') if ip else (ipname(n), 'tên')
    r['lo'] = A.ip(n, 'Lo0').split('/')[0] if d else ''
    r['asn'] = (d or {}).get('asn', '')
    r['pair'] = A.pair.get(n, '')
    r['pairs'] = A.short(r['pair']) if r['pair'] else ''
    L = [z for z in A.adj[n]]
    r['used'] = len({z['port'] or z['id'] for z in L if not z['down']})
    r['down'] = len({z['port'] or z['id'] for z in L if z['down']})
    r['total'] = sum(bool(re.match(r'^(Eth|Gi|Te|Twe|Hu|Fo|Fa)[\d/]+$', i)) for i in d['intf']) if d else 0
    r['taken'] = (when((seen or {}).get('taken') or d['taken']) or d.get('ts') or 0) if d else 0
    for k in ('owner', 'expire', 'note'):
        r[k] = man.get(k, '')
    r['man'] = {k: man.get(k, '') for k in MANUAL}
    return r


def rows(A, man, seen):
    # bỏ các leaf mà sơ đồ cũng không vẽ, trừ thiết bị đã được nhập tay thông tin
    skip = {n for n in A.idle() if not man.get(n)}
    return sorted((row(A, n, man.get(n), seen.get(n)) for n in A.nodes if n not in skip), key=lambda r: (not r['net'], list(ROLES).index(r['role']) if r['role'] in ROLES else 99, not r['log'], natkey(r['n'])))


def xlsx(R, parts, title):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    wb.properties.title = title

    def sheet(ws, head, data):
        ws.append([h for h, _ in head])
        for x in data:
            ws.append(list(x))
        for r in ws.iter_rows(min_row=2):
            for c in r:
                if isinstance(c.value, str):
                    c.data_type = 's'       # không để Excel hiểu dữ liệu là công thức
        for k, (h, w) in enumerate(head):
            c = ws.cell(1, k + 1)
            c.font, c.fill, c.alignment = Font(bold=True, color='FFFFFF'), PatternFill('solid', fgColor='003B5C'), Alignment(vertical='center')
            ws.column_dimensions[get_column_letter(k + 1)].width = w
        ws.freeze_panes = 'B2'
        ws.auto_filter.ref = ws.dimensions
    H = [('Thiết bị', 44), ('Vai trò', 16), ('Site', 11), ('Vị trí', 14), ('Model', 32), ('Nguồn model', 13), ('Serial', 18), ('Phiên bản OS', 14), ('IP quản lý', 16), ('Loopback0', 16), ('AS', 9), ('Cặp vPC', 40),
         ('Cổng trong cấu hình', 20), ('Cổng đang nối', 15), ('Cổng down', 12), ('Log lấy lúc', 18), ('Đơn vị quản lý', 20), ('Hết hạn bảo hành', 18), ('Ghi chú', 40)]
    f = lambda r: (r['n'], r['rolename'], r['site'], r['loc'], r['model'], dict(log='log', tay='nhập tay').get(r['msrc'], 'theo tên') if r['model'] else '', r['serial'], r['ver'], r['mgmt'], r['lo'], r['asn'], r['pair'],
                   r['total'] or None, r['used'], r['down'], time.strftime('%d/%m/%Y %H:%M', time.localtime(r['taken'])) if r['taken'] else 'Chưa có log', r['owner'], r['expire'], r['note'])
    ws = wb.active
    ws.title = 'Thiết bị mạng'
    sheet(ws, H, [f(r) for r in R if r['net']])
    sheet(wb.create_sheet('Server, storage'), H, [f(r) for r in R if not r['net']])
    if parts:
        sheet(wb.create_sheet('Linh kiện'), [('Thiết bị', 44), ('Thành phần', 32), ('PID', 24), ('Serial', 20)], parts)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()
