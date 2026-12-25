"""Net Topo: web tạo, cập nhật và lưu lịch sử topology mạng."""
import os, re, io, json, time, zlib, sqlite3, hashlib, hmac, secrets, threading, zipfile, functools, collections, base64, shutil, logging
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException, UploadFile, Form, Depends, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from cryptography.fernet import Fernet
from nettopo import parser, icons, diff as df, analyze, ftpsrc, inventory, flow, pdf as pdfout
from nettopo.flow import canon, score
from nettopo.analyze import Topo
from nettopo.pages import Builder
from nettopo.scene import drawio
from nettopo.cli import merge

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get('NETTOPO_DATA', BASE / 'data'))
POLL = int(os.environ.get('NETTOPO_POLL', '60'))
MAXUP = 200 * 1024 * 1024
log = logging.getLogger('nettopo')
os.umask(0o077)
for d in ('', 'inbox', 'done', 'icons'):
    (DATA / d).mkdir(parents=True, exist_ok=True)
LOCK = threading.RLock()
SCHEMA = '''
create table if not exists users(name text primary key, pw text, role text, created real);
create table if not exists sessions(tok text primary key, name text, exp real);
create table if not exists projects(id integer primary key, slug text unique, name text, cfg text, cur integer, token text, created real);
create table if not exists blobs(h text primary key, d blob);
create table if not exists versions(id integer primary key, pid integer, no integer, created real, user text, source text, note text, devs text, sum text, stat text);
create table if not exists changes(id integer primary key, vid integer, kind text, sev text, node text, nodes text, port text, text text, old text, new text);
create index if not exists ix_chg on changes(vid);
create table if not exists pending(id integer primary key, pid integer, created real, user text, source text, note text, mode text, devs text, reason text, sum text, changes text, msgs text);
create table if not exists checks(id integer primary key, pid integer, created real, user text, source text, result text, detail text, vid integer);
create table if not exists ftp(pid integer primary key, cfg text, pw text, nxt real, last real, ok real, err text, fails integer default 0, newest real);
create table if not exists ftpfiles(pid integer, path text, size integer, mtime real, got real, host text, state text, primary key(pid, path));
create table if not exists ftpruns(id integer primary key, pid integer, created real, user text, total integer, new integer, chg integer, gone integer, state text, text text, detail text);
create table if not exists flows(id integer primary key, pid integer, name text, color text, text text, created real, user text);
create table if not exists inv(pid integer, host text, data text, updated real, user text, primary key(pid, host));
create table if not exists seen(pid integer, host text, taken text, checked real, primary key(pid, host));
'''


def db():
    c = sqlite3.connect(DATA / 'app.db', timeout=30)
    c.row_factory = sqlite3.Row
    c.execute('pragma journal_mode=wal')
    return c


with db() as c:
    c.executescript(SCHEMA)


def q(sql, *a):
    c = db()
    try:
        return [dict(r) for r in c.execute(sql, a)]
    finally:
        c.close()


def one(sql, *a):
    r = q(sql, *a)
    return r[0] if r else None


def run(sql, *a):
    c = db()
    try:
        with c:
            return c.execute(sql, a).lastrowid
    finally:
        c.close()


# ------------------------------------------------ tài khoản
def hpw(p, salt=None):
    salt = salt or secrets.token_bytes(16)
    return base64.b64encode(salt).decode() + '$' + base64.b64encode(hashlib.scrypt(p.encode(), salt=salt, n=2 ** 14, r=8, p=1)).decode()


def okpw(p, h):
    return hmac.compare_digest(hpw(p, base64.b64decode(h.split('$')[0])), h)


sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
CODE = DATA / 'setup_code'
if not one('select 1 x from users') and not CODE.exists():
    CODE.write_text(secrets.token_hex(8) + '\n')
FAIL = collections.defaultdict(list)


def throttle(key, n=6, win=300):
    t = time.time()
    FAIL[key] = [x for x in FAIL[key] if x > t - win]
    if len(FAIL[key]) >= n:
        raise HTTPException(429, 'Sai quá nhiều lần, thử lại sau 5 phút')


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware('http')
async def sec(req: Request, call):
    if req.method != 'GET' and not req.url.path.startswith('/api/push/') and req.headers.get('x-nettopo') != '1':
        return JSONResponse({'detail': 'Yêu cầu không hợp lệ'}, 403)
    if int(req.headers.get('content-length') or 0) > MAXUP:
        return JSONResponse({'detail': 'Dữ liệu gửi lên quá 200 MB'}, 413)
    r = await call(req)
    r.headers['Content-Security-Policy'] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
    r.headers['X-Content-Type-Options'] = 'nosniff'
    r.headers['Referrer-Policy'] = 'same-origin'
    if not req.url.path.startswith('/api/p/') or 'cache-control' not in r.headers:
        r.headers['Cache-Control'] = 'no-cache'
    return r


def user(req: Request):
    t = req.cookies.get('nt')
    s = t and one('select s.name, u.role from sessions s join users u on u.name=s.name where tok=? and exp>?', sha(t), time.time())
    if not s:
        raise HTTPException(401, 'Chưa đăng nhập')
    return s


def editor(u=Depends(user)):
    if u['role'] not in ('admin', 'editor'):
        raise HTTPException(403, 'Tài khoản chỉ có quyền xem')
    return u


def admin(u=Depends(user)):
    if u['role'] != 'admin':
        raise HTTPException(403, 'Cần quyền quản trị')
    return u


def newsession(resp, name):
    t = secrets.token_urlsafe(32)
    run('delete from sessions where exp<?', time.time())
    run('insert into sessions values(?,?,?)', sha(t), name, time.time() + 12 * 3600)
    resp.set_cookie('nt', t, httponly=True, samesite='strict', max_age=12 * 3600, path='/')


def chkuser(n, p):
    if not re.match(r'^[A-Za-z0-9._\-]{2,40}$', n or ''):
        raise HTTPException(400, 'Tên đăng nhập gồm 2 đến 40 ký tự chữ, số, dấu . _ -')
    if len(p or '') < 8:
        raise HTTPException(400, 'Mật khẩu tối thiểu 8 ký tự')


@app.get('/api/me')
def me(req: Request):
    if not one('select 1 x from users'):
        return dict(setup=True)
    try:
        return dict(user(req))
    except HTTPException:
        return dict(login=True)


@app.post('/api/setup')
def setup(b: dict, req: Request, resp: Response):
    ip = 'setup' + (req.client.host if req.client else '')
    throttle(ip)
    with LOCK:
        if one('select 1 x from users'):
            raise HTTPException(400, 'Hệ thống đã được thiết lập')
        if not CODE.exists() or not hmac.compare_digest(CODE.read_text().strip(), str(b.get('code', '')).strip()):
            FAIL[ip].append(time.time())
            raise HTTPException(403, 'Mã thiết lập không đúng')
        chkuser(b.get('name'), b.get('pw'))
        run('insert into users values(?,?,?,?)', b['name'], hpw(b['pw']), 'admin', time.time())
        CODE.unlink()
    newsession(resp, b['name'])
    return dict(ok=1)


@app.post('/api/login')
def login(b: dict, req: Request, resp: Response):
    ip = 'login' + (req.client.host if req.client else '')
    throttle(ip)
    u = one('select * from users where name=?', str(b.get('name', '')))
    if not okpw(str(b.get('pw', '')), u['pw'] if u else hpw('x')) or not u:
        FAIL[ip].append(time.time())
        raise HTTPException(403, 'Sai tên đăng nhập hoặc mật khẩu')
    newsession(resp, u['name'])
    return dict(ok=1)


@app.post('/api/logout')
def logout(req: Request, resp: Response):
    if req.cookies.get('nt'):
        run('delete from sessions where tok=?', sha(req.cookies['nt']))
    resp.delete_cookie('nt', path='/')
    return dict(ok=1)


@app.post('/api/password')
def passwd(b: dict, u=Depends(user)):
    throttle('pw' + u['name'])
    if not okpw(str(b.get('old', '')), one('select pw from users where name=?', u['name'])['pw']):
        FAIL['pw' + u['name']].append(time.time())
        raise HTTPException(403, 'Mật khẩu hiện tại không đúng')
    chkuser(u['name'], b.get('pw'))
    run('update users set pw=? where name=?', hpw(b['pw']), u['name'])
    return dict(ok=1)


@app.get('/api/users')
def users(u=Depends(admin)):
    return q('select name, role, created from users order by name')


@app.post('/api/users')
def useradd(b: dict, u=Depends(admin)):
    chkuser(b.get('name'), b.get('pw'))
    if b.get('role') not in ('admin', 'editor', 'viewer'):
        raise HTTPException(400, 'Vai trò không hợp lệ')
    if one('select 1 x from users where name=?', b['name']):
        raise HTTPException(400, 'Tên này đã có')
    run('insert into users values(?,?,?,?)', b['name'], hpw(b['pw']), b['role'], time.time())
    return dict(ok=1)


@app.delete('/api/users/{name}')
def userdel(name: str, u=Depends(admin)):
    if name == u['name']:
        raise HTTPException(400, 'Không thể xóa tài khoản đang dùng')
    run('delete from sessions where name=?', name)
    run('delete from users where name=?', name)
    return dict(ok=1)


# ------------------------------------------------ project & phiên bản
CFG0 = dict(rename=[], role_rules=analyze.ROLE_RULES, stale_days=30, auto='auto', guard_pct=10, keep_days=0)


def proj(pid):
    p = one('select * from projects where id=?', pid)
    if not p:
        raise HTTPException(404, 'Không có hệ thống này')
    p['cfg'] = dict(CFG0, **json.loads(p['cfg'] or '{}'))
    return p


def ver(pid, vid=None):
    vid = vid or proj(pid)['cur']
    v = vid and one('select * from versions where id=? and pid=?', vid, pid)
    if not v:
        raise HTTPException(404, 'Chưa có dữ liệu topology')
    return v


@functools.lru_cache(maxsize=600)
def blob(h):
    r = one('select d from blobs where h=?', h)
    return json.loads(zlib.decompress(r['d'])) if r else {}


def devs(m):
    """map {host:{h,ts}} -> dữ liệu thiết bị"""
    return {k: dict(blob(e['h']), hash=e['h'], ts=e.get('ts', 0)) for k, e in m.items()}


def put(d):
    d = {k: v for k, v in d.items() if k not in ('ts', 'file')}
    raw = json.dumps(d, ensure_ascii=False, sort_keys=True).encode()
    h = hashlib.sha256(raw).hexdigest()[:24]
    run('insert or ignore into blobs values(?,?)', h, zlib.compress(raw, 6))
    return h


@functools.lru_cache(maxsize=8)
def _topo(devjson, cfgjson):
    return Topo(devs(json.loads(devjson)), json.loads(cfgjson))


def topo(m, cfg):
    with LOCK:
        return _topo(m if isinstance(m, str) else json.dumps(m, sort_keys=True), json.dumps(dict(rename=cfg['rename'], role_rules=cfg['role_rules']), sort_keys=True))


@functools.lru_cache(maxsize=4)
def _pages(devjson, cfgjson, name, stamp):
    return Builder(_topo(devjson, cfgjson), name, stamp).allpages()


def pages(p, v):
    with LOCK:
        return _pages(v['devs'], json.dumps(dict(rename=p['cfg']['rename'], role_rules=p['cfg']['role_rules']), sort_keys=True), p['name'], f"Phiên bản {v['no']}, {time.strftime('%d/%m/%Y %H:%M', time.localtime(v['created']))}.")


def stat(A):
    return dict(down=sum(bool(x['down']) for x in A.links), dev=len(A.D), nodes=len(A.nodes), links=len(A.links), lldp=sum(x['src'] == 'lldp' for x in A.links), spine=len(A.spines), fabric=len(A.fabric))


def unpack(files):
    """[(tên, bytes[, mtime])] -> [(tên, bytes, số thứ tự file gốc, mtime)], giải nén zip"""
    out, tot = [], 0
    for k, (n, b, *mt) in enumerate(files):
        mt = mt[0] if mt else 0
        n = os.path.basename(n.replace('\\', '/'))
        if n.lower().endswith('.zip'):
            try:
                z = zipfile.ZipFile(io.BytesIO(b))
            except zipfile.BadZipFile:
                out.append((n, None, k, mt))
                continue
            for i in z.infolist():
                if i.is_dir() or '__MACOSX' in i.filename or os.path.basename(i.filename).startswith('.'):
                    continue
                tot += i.file_size
                if tot > 1_000_000_000 or len(out) > 5000:
                    raise HTTPException(413, 'File nén quá lớn')
                out.append((os.path.basename(i.filename), z.read(i), k, mt))
        else:
            out.append((n, b, k, mt))
    return out


def ingest(pid, files, who, source, note='', mode='merge', policy=None, force=False):
    """Nhận log -> so sánh -> tạo phiên bản / chờ duyệt / ghi nhận không đổi."""
    with LOCK:
        p = proj(pid)
        cur = one('select * from versions where id=?', p['cur']) if p['cur'] else None
        base = json.loads(cur['devs']) if cur else {}
        msgs, new, D, per = [], {}, [], {}
        for n, b, k, mt in unpack(files):
            if b is None:
                msgs.append(f'{n}: file zip hỏng')
                continue
            if b'\x00' in b[:2000]:
                msgs.append(f'{n}: không phải file text, bỏ qua')
                continue
            try:
                d = parser.parse(b.decode('utf-8', 'replace'), n)
            except ValueError as e:
                msgs.append(f'{n}: {e}, bỏ qua')
                continue
            msgs += [f'{n}: {w}' for w in d['warn']]
            D.append((parser.when(d.get('taken')) or mt, d))
            per[k] = d['host']
        for _, d in sorted(D, key=lambda x: x[0]):      # nhiều log của một thiết bị: log lấy sau được ưu tiên
            new[d['host']] = merge(new.get(d['host']), d)
        if not new:
            r = 'Không đọc được log nào'
            run('insert into checks(pid,created,user,source,result,detail) values(?,?,?,?,?,?)', pid, time.time(), who, source, 'error', json.dumps(dict(msgs=msgs[:50]), ensure_ascii=False))
            return dict(result='error', text=r, msgs=msgs, per={})
        now = time.time()
        m = {} if mode == 'full' else dict(base)
        skipped = 0
        dst = {}
        for h, d in new.items():
            old = base.get(h)
            od = blob(old['h']) if old else {}
            t0, t1 = parser.when(od.get('taken')), parser.when(d.get('taken'))
            if t0 and t1 and t1 < t0 and not force and mode != 'full':
                msgs.append(f"{h}: log lấy lúc {d['taken']} cũ hơn bản đang dùng ({od['taken']}), bỏ qua")
                skipped += 1
                dst[h] = 'older'
                continue
            f = merge(od, d) if old else d
            f.pop('warn', None)
            if old and parser.devhash(f) == parser.devhash(od):
                m[h] = old
                dst[h] = 'same'
            else:
                dst[h] = 'changed' if old else 'new'
                m[h] = dict(h=put(f), ts=parser.when(d.get('taken')) or now)
            run('insert or replace into seen values(?,?,?,?)', pid, h, d.get('taken') or od.get('taken', ''), now)
        per = {k: (h, dst.get(h, 'same')) for k, h in per.items()}
        info = dict(files=len(files), devices=len(new), skipped=skipped, msgs=msgs[:80])
        if {k: e['h'] for k, e in m.items()} == {k: e['h'] for k, e in base.items()}:
            run('insert into checks(pid,created,user,source,result,detail,vid) values(?,?,?,?,?,?,?)', pid, now, who, source, 'same', json.dumps(info, ensure_ascii=False), p['cur'])
            return dict(result='same', text=f'Đã kiểm tra {len(new)} thiết bị, không có thay đổi', msgs=msgs, per=per)
        B = topo(m, p['cfg'])
        L, why = [], []
        if cur:
            A = topo(cur['devs'], p['cfg'])
            L = df.diff(A, B)
            why = df.guard(A, B, L, p['cfg']['guard_pct'])
        pol = policy or p['cfg']['auto']
        if cur and (pol == 'approve' or why):
            patch = {k: e for k, e in m.items() if base.get(k) != e}
            i = run('insert into pending(pid,created,user,source,note,mode,devs,reason,sum,changes,msgs) values(?,?,?,?,?,?,?,?,?,?,?)', pid, now, who, source, note, mode, json.dumps(m if mode == 'full' else patch), '; '.join(why), json.dumps(df.summary(L)), json.dumps(L, ensure_ascii=False), json.dumps(msgs[:80], ensure_ascii=False))
            run('insert into checks(pid,created,user,source,result,detail) values(?,?,?,?,?,?)', pid, now, who, source, 'pending', json.dumps(info, ensure_ascii=False))
            return dict(result='pending', id=i, text='Có thay đổi, đang chờ duyệt', reason=why, msgs=msgs, per=per, n=len(L))
        vid = commit(pid, m, B, L, who, source, note or ('Dữ liệu ban đầu' if not cur else ''))
        run('insert into checks(pid,created,user,source,result,detail,vid) values(?,?,?,?,?,?,?)', pid, now, who, source, 'new', json.dumps(info, ensure_ascii=False), vid)
        return dict(result='new', vid=vid, text=f'Đã tạo phiên bản mới, {len(L)} thay đổi', msgs=msgs, per=per, n=len(L))


def commit(pid, m, B, L, who, source, note):
    c = db()
    try:
        with c:
            no = (c.execute('select max(no) from versions where pid=?', (pid,)).fetchone()[0] or 0) + 1
            vid = c.execute('insert into versions(pid,no,created,user,source,note,devs,sum,stat) values(?,?,?,?,?,?,?,?,?)',
                            (pid, no, time.time(), who, source, note[:500], json.dumps(m, sort_keys=True), json.dumps(df.summary(L)), json.dumps(stat(B)))).lastrowid
            c.executemany('insert into changes(vid,kind,sev,node,nodes,port,text,old,new) values(?,?,?,?,?,?,?,?,?)',
                          [(vid, x['kind'], x['sev'], x['node'], json.dumps(x['nodes']), x['port'], x['text'], x['old'], x['new']) for x in L])
            c.execute('update projects set cur=? where id=?', (vid, pid))
            return vid
    finally:
        c.close()


@app.get('/api/projects')
def projects(u=Depends(user)):
    R = q('select p.id, p.slug, p.name, p.created, v.no, v.created upd, v.stat, (select count(*) from pending where pid=p.id) pend from projects p left join versions v on v.id=p.cur order by p.name')
    F = {f['pid']: f for f in q('select * from ftp')}
    return [dict(r, stat=json.loads(r['stat'] or '{}'), alert=ftpalert(F.get(r['id']))) for r in R]


def mkproj(name, cfg=None):
    name = parser.clean(name)[:80]
    slug = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')[:40] or 'he-thong'
    if not name:
        raise HTTPException(400, 'Cần đặt tên')
    if one('select 1 x from projects where slug=?', slug):
        raise HTTPException(400, 'Tên này đã có')
    i = run('insert into projects(slug,name,cfg,created) values(?,?,?,?)', slug, name, json.dumps(cfg or {}), time.time())
    (DATA / 'inbox' / slug).mkdir(exist_ok=True)
    return i


@app.post('/api/projects')
def projadd(b: dict, u=Depends(admin)):
    return dict(id=mkproj(str(b.get('name', ''))))


@app.get('/api/p/{pid}')
def projget(pid: int, u=Depends(user)):
    p = proj(pid)
    return dict(id=pid, name=p['name'], slug=p['slug'], cfg=p['cfg'], token=bool(p['token']), inbox=str(DATA / 'inbox' / p['slug']), poll=POLL, cur=p['cur'])


@app.put('/api/p/{pid}/cfg')
def projcfg(pid: int, b: dict, u=Depends(admin)):
    p = proj(pid)
    c = p['cfg']
    try:
        if 'rename' in b:
            c['rename'] = [[str(x[0])[:200], parser.clean(str(x[1]))[:80]] for x in b['rename'] if str(x[0]).strip()][:50]
            [re.compile(x[0]) for x in c['rename']]
        if 'role_rules' in b:
            c['role_rules'] = [[str(x[0]), str(x[1])[:300]] for x in b['role_rules'] if str(x[1]).strip()][:80]
            for x in c['role_rules']:
                re.compile(x[1])
                if x[0] not in icons.ROLES:
                    raise ValueError(f'vai trò {x[0]} không có')
        if 'auto' in b:
            c['auto'] = 'approve' if b['auto'] == 'approve' else 'auto'
        for k, lo, hi in (('stale_days', 1, 3650), ('guard_pct', 1, 100), ('keep_days', 0, 365)):
            if k in b:
                c[k] = max(lo, min(hi, int(b[k])))
    except (re.error, ValueError, TypeError, IndexError) as e:
        raise HTTPException(400, f'Cài đặt không hợp lệ: {e}')
    run('update projects set cfg=? where id=?', json.dumps(c, ensure_ascii=False), pid)
    return dict(ok=1)


@app.post('/api/p/{pid}/token')
def projtoken(pid: int, u=Depends(admin)):
    proj(pid)
    t = 'nt_' + secrets.token_urlsafe(30)
    run('update projects set token=? where id=?', sha(t), pid)
    return dict(token=t)


# ------------------------------------------------ xem
@app.get('/api/p/{pid}/pages')
def pagelist(pid: int, v: int = 0, u=Depends(user)):
    p, w = proj(pid), ver(pid, v)
    P = pages(p, w)
    chg = {}
    rank = dict(high=0, warn=1, info=2, minor=3)
    for c in q('select sev, nodes from changes where vid=?', w['id']):
        for n in json.loads(c['nodes']):
            if c['sev'] != 'minor' and rank[c['sev']] < rank.get(chg.get(n), 9):
                chg[n] = c['sev']
    return dict(v=dict(id=w['id'], no=w['no'], created=w['created'], user=w['user'], note=w['note'], sum=json.loads(w['sum']), stat=stat(topo(w['devs'], p['cfg'])), cur=w['id'] == p['cur']), pages=[dict(name=x.name, kind=x.kind) for x in P], chg=chg)


@app.get('/api/p/{pid}/page/{n}')
def page(pid: int, n: int, v: int = 0, u=Depends(user)):
    P = pages(proj(pid), ver(pid, v))
    if not 0 <= n < len(P):
        raise HTTPException(404, 'Không có trang này')
    return P[n].json()


@app.get('/api/p/{pid}/search')
def search(pid: int, s: str, v: int = 0, u=Depends(user)):
    w = ver(pid, v)
    A = topo(w['devs'], proj(pid)['cfg'])
    raw = s.strip().lower()[:100]
    qc = canon(raw)
    if len(raw) < 2 or not qc:
        return []
    toks = qc.split()
    dev, ip, vl, vr, ds = [], [], {}, {}, []
    for n, d in A.nodes.items():
        k = score((n, A.short(n)), raw, qc, toks)
        if k is not None:
            dev.append((k, not d['log'], parser.natkey(n), dict(k='dev', n=n, t=d['role'], log=d['log'])))
    if dev and min(x[0] for x in dev) < 3:      # đã có kết quả sát thì bỏ kết quả rời rạc
        dev = [x for x in dev if x[0] < 3]
    addr = re.match(r'^[0-9a-f.:/]+$', raw) and re.search(r'[.:]', raw)
    if addr:
        for h, d in A.D.items():
            for i, e in d['intf'].items():
                if any(raw in x for x in e.get('ip', []) + e.get('ip6', []) + e.get('vip', [])):
                    ip.append(dict(k='ip', n=h, t=f"{i} {', '.join(e.get('ip', []) + e.get('ip6', []))}", log=True))
        for x in A.links:
            if raw in x['bp'].lower() and re.match(r'^([0-9a-f]{4}\.){2}', x['bp']):
                ip.append(dict(k='mac', n=x['b'], t=f"MAC {x['bp']} tại {A.short(x['a'])} {x['ap']}", log=False))
    else:
        num = re.sub(r'^vlan ?', '', qc)
        for h, d in A.D.items():
            for i, e in d['vlan'].items():
                if str(i) == num or (e.get('name') and score((e['name'],), raw, qc, toks) in (0, 1, 2)):
                    vl.setdefault((str(i), e.get('name', '')), []).append(h)
            for x in d['vrf']:
                if score((x,), raw, qc, toks) is not None:
                    vr.setdefault(x, []).append(h)
            for i, e in d['intf'].items():
                if len(raw) > 2 and e.get('desc') and raw in e['desc'].lower():
                    ds.append(dict(k='desc', n=h, t=f"{i} {e['desc']}", log=True))
    key = lambda r: parser.natkey(r['n'])
    many = lambda kind, name, L: dict(k=kind, n=name, nodes=sorted(L, key=parser.natkey), t='', log=True)
    return ([x[3] for x in sorted(dev, key=lambda x: x[:3])][:40] + sorted(ip, key=key)[:40]
            + [many('vlan', f'VLAN {i} {n}'.strip(), L) for (i, n), L in sorted(vl.items(), key=lambda z: (z[0][0] != num, parser.natkey(z[0][0])))][:15]
            + [many('vrf', x, L) for x, L in sorted(vr.items())][:15] + sorted(ds, key=key)[:20])


@app.get('/api/p/{pid}/node')
def node(pid: int, name: str, v: int = 0, u=Depends(user)):
    p, w = proj(pid), ver(pid, v)
    A = topo(w['devs'], p['cfg'])
    if name not in A.nodes:
        raise HTTPException(404, 'Không thấy thiết bị này trong phiên bản đang xem')
    d = A.D.get(name)
    nd = A.nodes[name]
    r = dict(name=name, short=A.short(name), role=nd['role'], rolename=icons.ROLES.get(nd['role'], nd['role']), log=nd['log'], rack=nd['rack'], pair=A.pair.get(name), scene=Builder(A).node(name).json(),
             links=[dict(port=z['port'], nbr=z['nbr'], nport=z['nport'], src=z['src'], po=z['po'], vpc=z['vpc'], desc=z['desc'] if z['me'] == 'a' else '', ip=A.ip(name, z['port']), peer=z['peer'], down=z['down']) for z in A.adj[name]],
             issues=[c for c in A.checks() if c['node'] == name or A.short(name) + ' ' in c['text']])
    r['inv'] = inventory.row(A, name, invman(pid).get(name))
    r['parts'] = ((d or {}).get('hw') or {}).get('parts', [])
    i = A.pairinfo.get(frozenset((name, A.pair.get(name)))) if A.pair.get(name) else None
    r['vpc'] = i and dict(dom=i['dom'], virt=i['virt'], sure=i['sure'])
    if d:
        s = one('select taken, checked from seen where pid=? and host=?', pid, name) or {}
        r.update(ver=d.get('ver', ''), asn=d['asn'], taken=s.get('taken') or d['taken'], checked=s.get('checked'),
                 l3=[dict(i=k, ip=', '.join(e.get('ip', []) + e.get('ip6', [])), vip=', '.join(e.get('vip', [])), vrf=e.get('vrf', ''), desc=e.get('desc', ''), any=bool(e.get('any'))) for k, e in sorted(d['intf'].items(), key=lambda z: parser.natkey(z[0])) if e.get('ip') or e.get('ip6')],
                 vrf=[dict(v=k, vni=e['vni'], routes=e['routes']) for k, e in d['vrf'].items()], vlan=[dict(id=k, **e) for k, e in d['vlan'].items()], cfg=d['cfg'])
    r['hist'] = q("select c.kind,c.sev,c.text,c.old,c.new,v.no,v.id vid,v.created,v.user from changes c join versions v on v.id=c.vid where v.pid=? and exists(select 1 from json_each(c.nodes) where value=?) order by v.id desc, c.id limit 300", pid, name)
    return r


# ------------------------------------------------ flow traffic và sơ đồ riêng
def flowscene(pid, b):
    """{flows:[{text,color}], view:'over'|'sub', g, v} -> (project, version, scene, kết quả từng flow)"""
    p, w = proj(pid), ver(pid, int(b.get('v') or 0))
    A = topo(w['devs'], p['cfg'])
    F = [f for f in (b.get('flows') or [])[:6] if isinstance(f, dict) and str(f.get('text') or '').strip()]
    try:
        with LOCK:
            R = [(flow.resolve(A, str(f['text'])), f['color'] if re.match(r'^#[0-9A-Fa-f]{6}$', str(f.get('color'))) else flow.COLORS[k]) for k, f in enumerate(F)]
            for r, c in R:
                r['color'] = c
            if b.get('view') == 'sub':
                d = Builder(A, p['name'], f"Phiên bản {w['no']}.").sub([n for r, _ in R for s in r['stages'] for n in s['nodes']], 'Đường đi của flow').json()
            else:
                P = pages(p, w)
                d = P[max(0, min(int(b.get('g') or 0), len(P) - 1))].json()
            return p, w, flow.overlay(d, R, A) if R else d, [r for r, _ in R]
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post('/api/p/{pid}/flow')
def flowview(pid: int, b: dict, u=Depends(user)):
    p, w, d, R = flowscene(pid, b)
    return dict(scene=d, flows=R, no=w['no'])


@app.post('/api/p/{pid}/flow.pdf')
def flowpdf(pid: int, b: dict, u=Depends(user)):
    p, w, d, R = flowscene(pid, b)
    d = pdfout.hopnote(d, R)
    return Response(pdfout.pdf([d], icons.flat(getic(pid)), str(b.get('size') or ''), p['name']), media_type='application/pdf')


@app.get('/api/p/{pid}/flows')
def flowlist(pid: int, u=Depends(user)):
    return q('select id, name, color, text, created, user from flows where pid=? order by name', pid)


@app.post('/api/p/{pid}/flows')
def flowsave(pid: int, b: dict, u=Depends(editor)):
    p = proj(pid)
    n, t = parser.clean(str(b.get('name') or ''))[:100], str(b.get('text') or '')[:20000]
    if not n:
        raise HTTPException(400, 'Đặt tên cho flow')
    try:
        flow.resolve(topo(ver(pid)['devs'], p['cfg']), t)
    except ValueError as e:
        raise HTTPException(400, str(e))
    c = b['color'] if re.match(r'^#[0-9A-Fa-f]{6}$', str(b.get('color'))) else flow.COLORS[0]
    if b.get('id') and one('select 1 x from flows where id=? and pid=?', int(b['id']), pid):
        run('update flows set name=?, color=?, text=?, created=?, user=? where id=?', n, c, t, time.time(), u['name'], int(b['id']))
        return dict(id=int(b['id']))
    return dict(id=run('insert into flows(pid,name,color,text,created,user) values(?,?,?,?,?,?)', pid, n, c, t, time.time(), u['name']))


@app.delete('/api/p/{pid}/flows/{i}')
def flowdel(pid: int, i: int, u=Depends(editor)):
    run('delete from flows where id=? and pid=?', i, pid)
    return dict(ok=1)


def subpage(pid, b):
    p, w = proj(pid), ver(pid, int(b.get('v') or 0))
    try:
        with LOCK:
            return p, Builder(topo(w['devs'], p['cfg']), p['name'], f"Phiên bản {w['no']}.").sub([str(n) for n in (b.get('nodes') or [])[:300]], nb=bool(b.get('nb')))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post('/api/p/{pid}/sub')
def subview(pid: int, b: dict, u=Depends(user)):
    return subpage(pid, b)[1].json()


@app.post('/api/p/{pid}/sub.pdf')
def subpdf(pid: int, b: dict, u=Depends(user)):
    p, g = subpage(pid, b)
    return Response(pdfout.pdf([g], icons.flat(getic(pid)), '', p['name']), media_type='application/pdf')


@app.post('/api/p/{pid}/sub.drawio')
def subdrawio(pid: int, b: dict, u=Depends(user)):
    p, g = subpage(pid, b)
    return Response(drawio([g], icons.flat(getic(pid))), media_type='application/xml')


def invman(pid):
    return {r['host']: json.loads(r['data']) for r in q('select host, data from inv where pid=?', pid)}


def invrows(pid, v):
    p, w = proj(pid), ver(pid, v)
    A = topo(w['devs'], p['cfg'])
    return p, w, A, inventory.rows(A, invman(pid), {s['host']: s for s in q('select * from seen where pid=?', pid)})


@app.get('/api/p/{pid}/inventory')
def invlist(pid: int, v: int = 0, u=Depends(user)):
    p, w, A, R = invrows(pid, v)
    return dict(rows=R, fields=inventory.MANUAL, no=w['no'], stale=p['cfg']['stale_days'])


@app.put('/api/p/{pid}/inventory')
def invset(pid: int, b: dict, u=Depends(editor)):
    p = proj(pid)
    n = str(b.get('n', ''))
    if n not in topo(ver(pid)['devs'], p['cfg']).nodes:
        raise HTTPException(404, 'Không có thiết bị này')
    d = b.get('data') if isinstance(b.get('data'), dict) else {}
    d = {k: parser.clean(str(d.get(k) or ''))[:500] for k in inventory.MANUAL}
    d = {k: x for k, x in d.items() if x}
    if d.get('expire') and not re.match(r'^\d{4}-\d\d-\d\d$', d['expire']):
        raise HTTPException(400, 'Ngày hết hạn không hợp lệ')
    if d:
        run('insert or replace into inv values(?,?,?,?,?)', pid, n, json.dumps(d, ensure_ascii=False), time.time(), u['name'])
    else:
        run('delete from inv where pid=? and host=?', pid, n)
    return dict(ok=1)


@app.get('/api/p/{pid}/export.xlsx')
def invxlsx(pid: int, v: int = 0, u=Depends(user)):
    p, w, A, R = invrows(pid, v)
    parts = [(n, *x) for n in sorted(A.D, key=parser.natkey) for x in (A.D[n].get('hw') or {}).get('parts', [])]
    return Response(inventory.xlsx(R, parts, p['name']), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', headers={'Content-Disposition': f'attachment; filename="{p["slug"]}-inventory-v{w["no"]}.xlsx"'})


@app.get('/api/p/{pid}/status')
def status(pid: int, u=Depends(user)):
    p = proj(pid)
    out = dict(checks=[dict(c, detail=json.loads(c['detail'] or '{}')) for c in q('select c.*, v.no from checks c left join versions v on v.id=c.vid where c.pid=? order by c.id desc limit 60', pid)], devices=[], issues=[])
    if p['cur']:
        w = ver(pid)
        A = topo(w['devs'], p['cfg'])
        S = {s['host']: s for s in q('select * from seen where pid=?', pid)}
        now = time.time()
        for h, d in sorted(A.D.items(), key=lambda z: parser.natkey(z[0])):
            s = S.get(h, {})
            t = parser.when(s.get('taken') or d['taken']) or d.get('ts') or s.get('checked') or 0
            out['devices'].append(dict(n=h, role=A.nodes[h]['role'], t=t, checked=s.get('checked'), stale=now - t > p['cfg']['stale_days'] * 86400, lldp=len(d['lldp']), run=bool(d['cfg'])))
        out['nolog'] = sorted((n for n in A.fabric if not A.nodes[n]['log']), key=parser.natkey)
        out['issues'] = A.checks()
    return out


# ------------------------------------------------ cập nhật
@app.post('/api/p/{pid}/upload')
async def upload(pid: int, files: list[UploadFile], mode: str = Form('merge'), note: str = Form(''), preview: str = Form('1'), force: str = Form(''), u=Depends(editor)):
    fs = [(f.filename or 'log.txt', await f.read()) for f in files]
    return await run_in_threadpool(ingest, pid, fs, u['name'], 'Upload web', parser.clean(note), 'full' if mode == 'full' else 'merge', 'approve' if preview == '1' else 'auto', force == '1')


@app.post('/api/push/{pid}')
async def push(pid: int, req: Request, files: list[UploadFile]):
    ip = 'push' + (req.client.host if req.client else '')
    throttle(ip, 20)
    p = proj(pid)
    t = (req.headers.get('authorization') or '').removeprefix('Bearer ').strip()
    if not p['token'] or not hmac.compare_digest(sha(t), p['token']):
        FAIL[ip].append(time.time())
        raise HTTPException(403, 'Token không đúng')
    fs = [(f.filename or 'log.txt', await f.read()) for f in files]
    return await run_in_threadpool(ingest, pid, fs, 'api', 'API')


@app.get('/api/p/{pid}/pending')
def pend(pid: int, u=Depends(user)):
    return [dict(r, sum=json.loads(r['sum']), changes=json.loads(r['changes']), msgs=json.loads(r['msgs']), devs=len(json.loads(r['devs']))) for r in q('select * from pending where pid=? order by id desc', pid)]


@app.post('/api/p/{pid}/pending/{i}/{act}')
def pendact(pid: int, i: int, act: str, b: dict, u=Depends(editor)):
    with LOCK:
        r = one('select * from pending where id=? and pid=?', i, pid)
        if not r:
            raise HTTPException(404, 'Mục này đã được xử lý')
        if act == 'approve':
            p = proj(pid)
            cur = ver(pid)
            m = json.loads(r['devs']) if r['mode'] == 'full' else dict(json.loads(cur['devs']))
            if r['mode'] != 'full':
                for k, e in json.loads(r['devs']).items():
                    if k not in m or e.get('ts', 0) >= m[k].get('ts', 0):   # đã có log mới hơn thì giữ
                        m[k] = e
            B = topo(m, p['cfg'])
            L = df.diff(topo(cur['devs'], p['cfg']), B)
            vid = commit(pid, m, B, L, u['name'], r['source'], parser.clean(str(b.get('note') or r['note'] or '')))
            run('delete from pending where id=?', i)
            run('insert into checks(pid,created,user,source,result,detail,vid) values(?,?,?,?,?,?,?)', pid, time.time(), u['name'], r['source'], 'approved', '{}', vid)
            return dict(vid=vid)
        run('delete from pending where id=?', i)
        run('insert into checks(pid,created,user,source,result,detail) values(?,?,?,?,?,?)', pid, time.time(), u['name'], r['source'], 'rejected', '{}')
        return dict(ok=1)


@app.get('/api/p/{pid}/versions')
def versions(pid: int, u=Depends(user)):
    cur = proj(pid)['cur']
    return [dict(r, sum=json.loads(r['sum']), stat=json.loads(r['stat']), cur=r['id'] == cur) for r in q('select id,no,created,user,source,note,sum,stat from versions where pid=? order by id desc limit 500', pid)]


@app.get('/api/p/{pid}/versions/{vid}/changes')
def vchanges(pid: int, vid: int, u=Depends(user)):
    ver(pid, vid)
    return [dict(r, nodes=json.loads(r['nodes'])) for r in q('select * from changes where vid=? order by id', vid)]


@app.get('/api/p/{pid}/compare')
def compare(pid: int, a: int, b: int, u=Depends(user)):
    c = proj(pid)['cfg']
    return df.diff(topo(ver(pid, a)['devs'], c), topo(ver(pid, b)['devs'], c))


@app.get('/api/p/{pid}/cfgdiff')
def cfgd(pid: int, host: str, a: int, b: int, u=Depends(user)):
    A, B = json.loads(ver(pid, a)['devs']), json.loads(ver(pid, b)['devs'])
    g = lambda M: blob(M[host]['h']).get('cfg', '') if host in M else ''
    return df.cfgdiff(g(A), g(B))


@app.post('/api/p/{pid}/restore/{vid}')
def restore(pid: int, vid: int, u=Depends(editor)):
    with LOCK:
        p, cur, w = proj(pid), ver(pid), ver(pid, vid)
        if cur['id'] == vid or cur['devs'] == w['devs']:
            raise HTTPException(400, 'Đây đã là dữ liệu đang dùng')
        B = topo(w['devs'], p['cfg'])
        L = df.diff(topo(cur['devs'], p['cfg']), B)
        return dict(vid=commit(pid, json.loads(w['devs']), B, L, u['name'], 'Khôi phục', f"Khôi phục từ phiên bản {w['no']}"))


# ------------------------------------------------ icon, xuất file
ICACHE = {}


def getic(pid):
    f = DATA / 'icons' / f'{pid}.json'
    t = f.stat().st_mtime if f.exists() else 0
    if ICACHE.get(pid, (None,))[0] != t:
        R = icons.default()
        if t:
            R.update(json.loads(f.read_text()))
        ICACHE[pid] = (t, R)
    return ICACHE[pid][1]


def addicons(pid, files):
    f = DATA / 'icons' / f'{pid}.json'
    R = json.loads(f.read_text()) if f.exists() else {}
    got = {}
    for n, b in files:
        got.update(icons.load(n, b))
    R.update(got)
    f.write_text(json.dumps(R))
    return sorted(got)


@app.get('/api/p/{pid}/icons')
def iconlist(pid: int, u=Depends(user)):
    proj(pid)
    f = DATA / 'icons' / f'{pid}.json'
    have = json.loads(f.read_text()) if f.exists() else {}
    return dict(t=int(f.stat().st_mtime) if have else 0, roles=[dict(r=r, name=n, custom=r in have) for r, n in icons.ROLES.items()], ratio={r: x['r'] for r, x in icons.flat(getic(pid)).items() if not r.endswith('_s')})


@app.get('/api/p/{pid}/icon/{role}.png')
def iconpng(pid: int, role: str, u=Depends(user)):
    F = icons.flat(getic(pid))
    if role not in F:
        raise HTTPException(404)
    return Response(base64.b64decode(F[role]['b']), media_type='image/png', headers={'Cache-Control': 'private, max-age=86400'})


@app.post('/api/p/{pid}/icons')
async def iconup(pid: int, files: list[UploadFile], role: str = Form(''), u=Depends(editor)):
    proj(pid)
    fs = [(f.filename or '', await f.read()) for f in files]
    if role:
        if role not in icons.ROLES or len(fs) != 1:
            raise HTTPException(400, 'Vai trò không hợp lệ')
        fs = [(role + '.' + fs[0][0].rsplit('.', 1)[-1], fs[0][1])]
    try:
        return dict(roles=await run_in_threadpool(addicons, pid, fs))
    except Exception as e:
        raise HTTPException(400, f'Không đọc được icon: {e}')


@app.get('/api/p/{pid}/export.pdf')
def exportpdf(pid: int, v: int = 0, g: int = -1, size: str = '', u=Depends(user)):
    p, w = proj(pid), ver(pid, v)
    P = pages(p, w)
    if g >= len(P) or size not in ('', *pdfout.SIZES):
        raise HTTPException(400, 'Trang hoặc khổ giấy không hợp lệ')
    b = pdfout.pdf(P if g < 0 else [P[g]], icons.flat(getic(pid)), size, f"{p['name']} - phiên bản {w['no']}")
    n = f"{p['slug']}-v{w['no']}" + ('' if g < 0 else f'-trang{g + 1:02d}') + (f'-{size}' if size else '')
    return Response(b, media_type='application/pdf', headers={'Content-Disposition': f'attachment; filename="{n}.pdf"'})


@app.get('/api/p/{pid}/export.drawio')
def export(pid: int, v: int = 0, u=Depends(user)):
    p, w = proj(pid), ver(pid, v)
    return Response(drawio(pages(p, w), icons.flat(getic(pid))), media_type='application/xml', headers={'Content-Disposition': f'attachment; filename="{p["slug"]}-v{w["no"]}.drawio"'})


# ------------------------------------------------ nguồn FTP
FTP0 = dict(on=False, proto='ftp', host='', port=21, user='', path='/', pattern='*.txt *.log *.zip', recursive=True, verify=True, pasv=True,
            sched='every', every=60, times='02:00', max_days=0, silent_h=48)
BUSY = set()


def fernet():
    f = DATA / 'secret.key'
    if not f.exists():
        f.write_bytes(Fernet.generate_key())
    return Fernet(f.read_bytes())


def ftpget(pid):
    r = one('select * from ftp where pid=?', pid)
    return dict(r, cfg=dict(FTP0, **json.loads(r['cfg']))) if r else None


def ftppw(r):
    return fernet().decrypt(r['pw'].encode()).decode() if r and r['pw'] else ''


def ftpalert(r):
    """điều cần báo người dùng về nguồn FTP, rỗng nếu ổn"""
    if not r:
        return ''
    c = r['cfg'] if isinstance(r['cfg'], dict) else dict(FTP0, **json.loads(r['cfg']))
    if not c['on']:
        return ''
    if r['fails']:
        return f"Không lấy được log từ FTP ({r['fails']} lần liên tiếp): {r['err']}"
    if c['silent_h'] and r['newest'] and time.time() - r['newest'] > c['silent_h'] * 3600:
        return f"FTP không có file log mới trong {int((time.time() - r['newest']) / 3600)} giờ, kiểm tra tool lấy log"
    return ''


def nextrun(c, now):
    if c['sched'] == 'every':
        return now + c['every'] * 60
    L = []
    for t in c['times'].split(','):
        h, m = map(int, t.strip().split(':'))
        for d in (0, 1):
            x = time.localtime(now + d * 86400)
            e = time.mktime((x.tm_year, x.tm_mon, x.tm_mday, h, m, 0, 0, 0, -1))
            if e > now + 1:
                L.append(e)
    return min(L)


def ftpclean(b, old):
    c = dict(FTP0, **(old or {}))
    try:
        for k in ('on', 'recursive', 'verify', 'pasv'):
            c[k] = bool(b.get(k, c[k]))
        c['proto'] = 'ftps' if b.get('proto', c['proto']) == 'ftps' else 'ftp'
        c['sched'] = 'daily' if b.get('sched', c['sched']) == 'daily' else 'every'
        for k, lo, hi in (('port', 1, 65535), ('every', 5, 10080), ('max_days', 0, 3650), ('silent_h', 0, 8760)):
            c[k] = max(lo, min(hi, int(b.get(k, c[k]))))
        for k in ('host', 'user', 'path', 'pattern', 'times'):
            c[k] = str(b.get(k, c[k])).strip()[:300]
            if re.search(r'[\x00-\x1f]', c[k]):
                raise ValueError('có ký tự không hợp lệ')
        if not re.match(r'^[A-Za-z0-9.\-:]+$', c['host']):
            raise ValueError('địa chỉ FTP server chưa đúng')
        c['path'] = '/' + c['path'].strip('/')
        T = [t.strip() for t in c['times'].split(',') if t.strip()]
        if not T or not all(re.match(r'^([01]?\d|2[0-3]):[0-5]\d$', t) for t in T):
            raise ValueError('giờ quét viết dạng 02:00, 14:30')
        c['times'] = ', '.join(sorted(t.zfill(5) for t in T))
    except (ValueError, TypeError) as e:
        raise HTTPException(400, f'Cấu hình FTP không hợp lệ: {e}')
    return c


def ftpcreds(pid, b):
    """cấu hình + mật khẩu từ form; đổi server hay tài khoản thì phải nhập lại mật khẩu"""
    r = ftpget(pid)
    c = ftpclean(b, r and r['cfg'])
    if b.get('pw'):
        return c, str(b['pw'])[:500]
    if r and all(c[k] == r['cfg'][k] for k in ('host', 'port', 'user')) and not (r['cfg']['proto'] == 'ftps' and (c['proto'] == 'ftp' or r['cfg']['verify'] and not c['verify'])):
        return c, ftppw(r)
    if r and r['pw']:
        raise HTTPException(400, 'Đã đổi server, tài khoản hoặc mức bảo mật, hãy nhập lại mật khẩu FTP')
    return c, ''


def ftprun(pid, who='Lịch quét', everything=False):
    """một lượt kiểm tra: liệt kê -> tải file mới hoặc đổi -> so nội dung -> ghi kết quả"""
    r = ftpget(pid)
    t0 = time.time()
    row = dict(total=0, new=0, chg=0, gone=0, state='same', text='', detail={})
    try:
        c = r['cfg']
        known = {x['path']: (x['size'], x['mtime']) for x in q('select path,size,mtime from ftpfiles where pid=?', pid)}
        R = ftpsrc.check(c, ftppw(r), known, everything)
        row.update(total=len(R['all']), new=len(R['new']), chg=len(R['chg']), gone=len(R['gone']))
        res = ingest(pid, R['got'], 'ftp', 'FTP') if R['got'] else None
        d = db()
        try:
            with d:
                for k, (p, b, t) in enumerate(R['got']):
                    h, st = res['per'].get(k, ('', 'unread'))
                    d.execute('insert or replace into ftpfiles values(?,?,?,?,?,?,?)', (pid, p, len(b), t, t0, h, st))
                for p in R['skip']:
                    d.execute('insert or replace into ftpfiles values(?,?,?,?,?,?,?)', (pid, p, *R['all'][p], t0, '', 'big'))
                d.executemany('delete from ftpfiles where pid=? and path=?', [(pid, p) for p in R['gone']])
        finally:
            d.close()
        n = len(R['got'])
        if not R['all']:
            row.update(state='warn', text='Không thấy file log nào khớp mẫu tên trong thư mục')
        elif not res:
            row['text'] = 'Không có file mới'
        else:
            row.update(state=dict(new='new', pending='pending', error='error').get(res['result'], 'same'),
                       text=f"Đọc {n} file. {res['text']}")
        ext = []
        if R['wait']:
            ext.append(f"{len(R['wait'])} file đang được ghi, để lượt sau")
        if R['skip']:
            ext.append(f"{len(R['skip'])} file quá 50 MB bị bỏ qua")
        if R['left']:
            ext.append(f"còn {R['left']} file, đọc tiếp ở lượt sau")
        if ext:
            row['text'] += '. ' + ', '.join(ext)[:1].upper() + ', '.join(ext)[1:]
        row['detail'] = dict(files=(R['new'] + R['chg'])[:30], msgs=res['msgs'][:30] if res else [], vid=res.get('vid') if res else None, sec=round(time.time() - t0, 1))
        newest = min(time.time(), max([x[1] for x in R['all'].values()] or [0]))
        nx = time.time() + 5 if R['left'] else nextrun(c, time.time())
        run('update ftp set last=?, ok=?, err=\'\', fails=0, newest=?, nxt=? where pid=?', t0, t0, newest, nx, pid)
    except Exception as e:
        if not isinstance(e, (OSError, EOFError, ftpsrc.ftplib.Error, ValueError)):
            log.exception('lỗi quét FTP')
        x = ftpsrc.explain(e)
        row.update(state='error', text=x)
        f = (r['fails'] or 0) + 1
        nx = nextrun(r['cfg'], time.time())
        run('update ftp set last=?, err=?, fails=?, nxt=? where pid=?', t0, x, f, min(nx, time.time() + 300) if f <= 3 else nx, pid)     # thử lại sớm 3 lần đầu
    finally:
        run('insert into ftpruns(pid,created,user,total,new,chg,gone,state,text,detail) values(?,?,?,?,?,?,?,?,?,?)', pid, t0, who, row['total'], row['new'], row['chg'], row['gone'], row['state'], row['text'], json.dumps(row['detail'], ensure_ascii=False))
        run('delete from ftpruns where pid=? and id not in (select id from ftpruns where pid=? order by id desc limit 1000)', pid, pid)
        BUSY.discard(pid)


def ftpstart(pid, who='Lịch quét', everything=False):
    with LOCK:
        if pid in BUSY:
            return False
        BUSY.add(pid)
    threading.Thread(target=ftprun, args=(pid, who, everything), daemon=True).start()
    return True


def ftploop():
    while True:
        time.sleep(min(POLL, 10))
        try:
            for r in q('select pid, cfg, nxt from ftp'):
                if json.loads(r['cfg']).get('on') and (r['nxt'] or 0) <= time.time():
                    ftpstart(r['pid'])
        except Exception:
            log.exception('lỗi lịch FTP')


@app.get('/api/p/{pid}/ftp')
def ftpstat(pid: int, u=Depends(user)):
    proj(pid)
    r = ftpget(pid)
    L = q('select r.* from ftpruns r where pid=? order by id desc limit 100', pid)
    F = q('select path,size,mtime,got,host,state from ftpfiles where pid=? order by mtime desc, path limit 500', pid)
    return dict(cfg=r['cfg'] if r else FTP0, saved=bool(r), haspw=bool(r and r['pw']), nxt=r and r['nxt'], last=r and r['last'], ok=r and r['ok'], newest=r and r['newest'], alert=ftpalert(r),
                nfiles=one('select count(*) n from ftpfiles where pid=?', pid)['n'], running=pid in BUSY, runs=[dict(x, detail=json.loads(x['detail'])) for x in L], files=F)


@app.put('/api/p/{pid}/ftp')
def ftpset(pid: int, b: dict, u=Depends(admin)):
    proj(pid)
    c, pw = ftpcreds(pid, b)
    r = ftpget(pid)
    enc = fernet().encrypt(pw.encode()).decode() if pw else ''
    run('insert into ftp(pid,cfg,pw,nxt,fails,err) values(?,?,?,?,0,\'\') on conflict(pid) do update set cfg=excluded.cfg, pw=excluded.pw, nxt=excluded.nxt, fails=0, err=\'\'', pid, json.dumps(c, ensure_ascii=False), enc, time.time() if not r or not r['ok'] or not r['cfg']['on'] else nextrun(c, time.time()))
    if r and any(c[k] != r['cfg'][k] for k in ('host', 'port', 'path')):    # nguồn khác: coi như chưa đọc gì
        run('delete from ftpfiles where pid=?', pid)
        run('update ftp set nxt=?, newest=null where pid=?', time.time(), pid)
    return dict(ok=1)


@app.post('/api/p/{pid}/ftp/test')
def ftptest(pid: int, b: dict, u=Depends(admin)):
    proj(pid)
    c, pw = ftpcreds(pid, b)
    try:
        A = ftpsrc.session(c, pw, lambda f: ftpsrc.walk(f, c))
    except Exception as e:
        raise HTTPException(400, ftpsrc.explain(e))
    L = sorted(A.items(), key=lambda x: -x[1][1])
    return dict(n=len(A), files=[dict(path=p, size=s, mtime=t) for p, (s, t) in L[:8]])


@app.post('/api/p/{pid}/ftp/run')
def ftpnow(pid: int, b: dict, u=Depends(editor)):
    if not ftpget(pid):
        raise HTTPException(400, 'Chưa cấu hình FTP')
    if not ftpstart(pid, u['name'], bool(b.get('all'))):
        raise HTTPException(400, 'Đang có một lượt kiểm tra chạy')
    return dict(ok=1)


# ------------------------------------------------ quét inbox
SIZES = {}


def scan():
    for p in q('select id, slug, cfg from projects'):
        d = DATA / 'inbox' / p['slug']
        d.mkdir(exist_ok=True)
        fs = [f for f in sorted(d.rglob('*')) if f.is_file() and not f.is_symlink() and not any(x.startswith('.') for x in f.relative_to(d).parts) and not f.name.endswith(('.part', '.tmp', '.filepart'))]
        if not fs:
            continue
        sig = {str(f): (f.stat().st_size, f.stat().st_mtime) for f in fs}
        if SIZES.get(p['id']) != sig:   # còn đang chép, đợi lần quét sau
            SIZES[p['id']] = sig
            continue
        SIZES.pop(p['id'], None)
        r = ingest(p['id'], [(f.name, f.read_bytes()) for f in fs if f.stat().st_size < MAXUP], 'inbox', 'Inbox')
        log.warning('inbox %s: %s', p['slug'], r['text'])
        dst = DATA / 'done' / p['slug'] / time.strftime('%Y%m%d-%H%M%S')
        dst.mkdir(parents=True, exist_ok=True)
        for n, f in enumerate(fs):
            shutil.move(str(f), dst / f'{n:04d}_{f.name}')
        keep = dict(CFG0, **json.loads(p['cfg'] or '{}'))['keep_days']
        for x in (DATA / 'done' / p['slug']).iterdir():
            if x.is_dir() and x.stat().st_mtime < time.time() - keep * 86400:
                shutil.rmtree(x, ignore_errors=True)


def loop():
    while True:
        time.sleep(POLL)
        try:
            scan()
        except Exception:
            log.exception('lỗi quét inbox')


@app.on_event('startup')
def start():
    threading.Thread(target=loop, daemon=True).start()
    threading.Thread(target=ftploop, daemon=True).start()


@app.get('/')
def index():
    return FileResponse(BASE / 'static' / 'index.html')


app.mount('/static', StaticFiles(directory=BASE / 'static'), name='static')
