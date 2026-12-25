"""python3 -m nettopo.cli LOG_DIR -o out.drawio [--icons bo_icon.docx] [--config rules.json] [--name TEN] [--compare LOG_DIR_CU]"""
import argparse, os, sys, json
from . import parser, icons, diff as df
from .analyze import Topo
from .pages import Builder
from .scene import drawio


def merge(old, new):
    """log chỉ có show run hoặc chỉ có show lldp -> giữ phần còn lại của bản cũ"""
    if not old:
        return new
    d = dict(old, **new)
    # cổng vừa mất LLDP: nhớ hàng xóm cuối cùng để vẫn vẽ được link đang down
    now = {z[1] for z in d.get('lldp') or []}
    last = {**(old.get('last') or {}), **{z[1]: z for z in old.get('lldp') or []}}
    last = {p: z for p, z in last.items() if p not in now and not p.startswith(('mgmt', 'Mg')) and p in (d.get('intf') or {})}
    d.pop('last', None)
    if last:
        d['last'] = last
    d['hash'] = parser.devhash(d)
    return d


def loaddir(p):
    D, err = {}, []
    for r, _, fs in os.walk(p):
        for f in sorted(fs):
            if f.startswith('.') or not f.lower().endswith(('.txt', '.log', '.cfg', '.conf')):
                continue
            try:
                d = parser.parse(open(os.path.join(r, f), errors='replace').read(), f)
                D[d['host']] = merge(D.get(d['host']), d)
            except ValueError as e:
                err.append((f, str(e)))
    return D, err


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument('logs')
    a.add_argument('-o', '--out', default='topology.drawio')
    a.add_argument('--icons')
    a.add_argument('--config')
    a.add_argument('--name', default='')
    a.add_argument('--compare')
    a.add_argument('--pdf', help='xuất thêm PDF, mỗi sơ đồ một trang')
    a.add_argument('--pdf-size', default='', choices=['', 'A0', 'A1', 'A3', 'A4'])
    a.add_argument('--json', action='store_true', help='in kết quả kiểm tra và so sánh dạng JSON')
    a = a.parse_args()
    cfg = json.load(open(a.config)) if a.config else None
    D, err = loaddir(a.logs)
    if not D:
        sys.exit('Không đọc được log nào: ' + str(err[:5]))
    A = Topo(D, cfg)
    ic = icons.default()
    if a.icons:
        ic.update(icons.load(a.icons, open(a.icons, 'rb').read()))
    P = Builder(A, a.name).allpages()
    open(a.out, 'w').write(drawio(P, icons.flat(ic)))
    if a.pdf:
        from . import pdf as pdfout
        open(a.pdf, 'wb').write(pdfout.pdf(P, icons.flat(ic), a.pdf_size, a.name or 'Topology'))
    res = dict(devices=len(D), nodes=len(A.nodes), links=len(A.links), lldp=sum(x['src'] == 'lldp' for x in A.links), pages=[p.name for p in P], errors=err, warnings={h: d['warn'] for h, d in D.items() if d.get('warn')}, checks=A.checks())
    if a.compare:
        res['changes'] = df.diff(Topo(loaddir(a.compare)[0], cfg), A)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    print(f"{res['devices']} thiết bị có log, {res['nodes']} node, {res['links']} link ({res['lldp']} từ LLDP). {len(P)} trang -> {a.out}")
    for f, e in err:
        print('  BỎ QUA', f, '-', e)
    for h, w in res['warnings'].items():
        print('  CẢNH BÁO', h, '-', '; '.join(w))
    for c in res['checks']:
        print(f"  [{c['sev']}] {c['text']}")
    for c in res.get('changes', []):
        print(f"  THAY ĐỔI [{c['sev']}] {c['text']}")


if __name__ == '__main__':
    main()
