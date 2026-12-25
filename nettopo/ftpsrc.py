"""Đọc log từ FTP/FTPS. Chỉ liệt kê và tải về, không ghi hay xóa gì trên FTP."""
import ftplib, ssl, re, fnmatch, posixpath, calendar, time

MAXFILE = 50 * 1024 * 1024
MAXRUN = 200 * 1024 * 1024


class TLS(ftplib.FTP_TLS):
    """vsftpd mặc định đòi kênh dữ liệu dùng lại phiên TLS của kênh điều khiển"""
    def ntransfercmd(self, cmd, rest=None):
        conn, size = ftplib.FTP.ntransfercmd(self, cmd, rest)
        if self._prot_p:
            conn = self.context.wrap_socket(conn, server_hostname=self.host, session=self.sock.session)
        return conn, size


def explain(e):
    t = str(e)
    if isinstance(e, ssl.SSLCertVerificationError):
        return 'Chứng chỉ TLS của FTP server không được tin cậy. Nếu là chứng chỉ nội bộ, bỏ chọn "Kiểm tra chứng chỉ TLS"'
    if isinstance(e, ssl.SSLError):
        return f'Lỗi TLS: {t}'
    if isinstance(e, ftplib.error_perm) and t[:3] == '530':
        return 'FTP server từ chối đăng nhập, kiểm tra tài khoản và mật khẩu'
    if type(e).__name__ == 'gaierror':
        return 'Không phân giải được tên FTP server'
    if isinstance(e, ftplib.Error):
        return f'FTP server báo lỗi: {t[:200]}'
    if isinstance(e, TimeoutError):
        return 'Hết thời gian chờ, kiểm tra địa chỉ, cổng và firewall (cả dải cổng passive)'
    if isinstance(e, ConnectionRefusedError):
        return 'FTP server từ chối kết nối, kiểm tra địa chỉ và cổng'
    if isinstance(e, (EOFError, BrokenPipeError, ConnectionResetError)):
        return 'FTP server đóng kết nối giữa chừng, kiểm tra tài khoản, mật khẩu và giao thức FTP hay FTPS'
    return t[:200] or type(e).__name__


def connect(c, pw, enc='utf-8'):
    if c['proto'] == 'ftps':
        x = ssl.create_default_context()
        if not c.get('verify', True):
            x.check_hostname = False
            x.verify_mode = ssl.CERT_NONE
        f = TLS(context=x, timeout=30, encoding=enc)
    else:
        f = ftplib.FTP(timeout=30, encoding=enc)
    f.connect(c['host'], c['port'])
    f.login(c['user'] or 'anonymous', pw)
    if c['proto'] == 'ftps':
        f.prot_p()
    f.set_pasv(c.get('pasv', True))
    return f


def _list(line):
    """một dòng LIST kiểu Unix hoặc IIS -> (tên, là thư mục, size, chuỗi thời gian, epoch)"""
    m = re.match(r'^([dl-])\S{9}\S*\s+\d+\s+\S+\s+\S+\s+(\d+)\s+(\w{3}\s+\d+\s+[\d:]+)\s(.+)$', line)
    if m:
        if m[1] == 'l':
            return None
        s, t = re.sub(r'\s+', ' ', m[3]), 0
        try:
            if ':' in s:
                y = time.localtime().tm_year
                t = time.mktime(time.strptime(f'{y} {s}', '%Y %b %d %H:%M'))
                if t > time.time() + 86400:
                    t = time.mktime(time.strptime(f'{y - 1} {s}', '%Y %b %d %H:%M'))
            else:
                t = time.mktime(time.strptime(s, '%b %d %Y'))
        except ValueError:
            pass
        return m[4], m[1] == 'd', int(m[2]), t
    m = re.match(r'^(\d\d-\d\d-\d{2,4}\s+\d\d:\d\d[AP]M)\s+(<DIR>|\d+)\s+(.+)$', line)
    if m:
        s = re.sub(r'\s+', ' ', m[1])
        try:
            t = time.mktime(time.strptime(s, '%m-%d-%y %I:%M%p' if len(s.split()[0]) == 8 else '%m-%d-%Y %I:%M%p'))
        except ValueError:
            t = 0
        return m[3], m[2] == '<DIR>', 0 if m[2] == '<DIR>' else int(m[2]), t


def entries(f, d):
    try:
        for n, x in f.mlsd(d, ['type', 'size', 'modify']):
            if x.get('type') in ('dir', 'file'):
                t = x.get('modify', '')[:14]
                yield n, x['type'] == 'dir', int(x.get('size') or 0), calendar.timegm(time.strptime(t, '%Y%m%d%H%M%S')) if len(t) == 14 else 0
        return
    except ftplib.error_perm as e:
        if str(e)[:3] not in ('500', '501', '502', '504'):
            raise
    L = []
    f.cwd(d)
    f.dir(L.append)
    for x in map(_list, L):
        if x:
            yield x


def walk(f, c):
    """{đường dẫn: (size, mtime)} của các file khớp mẫu tên"""
    pats = [p.strip().lower() for p in re.split(r'[,;\s]+', c['pattern']) if p.strip()] or ['*']
    out, todo = {}, [(c['path'] or '/', 0)]
    while todo:
        d, k = todo.pop()
        for n, isdir, size, t in entries(f, d):
            n = posixpath.basename(n.rstrip('/'))
            if n in ('', '.', '..') or n.startswith('.'):
                continue
            p = posixpath.join(d, n)
            if isdir:
                if c['recursive'] and k < 6:
                    todo.append((p, k + 1))
            elif any(fnmatch.fnmatch(n.lower(), x) for x in pats) and not n.lower().endswith(('.part', '.tmp', '.filepart')):
                if c['max_days'] and t and t < time.time() - c['max_days'] * 86400:
                    continue
                out[p] = (size, t)
                if len(out) > 20000:
                    raise ValueError('Quá 20.000 file, hãy thu hẹp thư mục, mẫu tên hoặc số ngày')
    return out


class Big(Exception):
    pass


def fetch(f, p):
    buf, n = [], 0

    def add(b):
        nonlocal n
        n += len(b)
        if n > MAXFILE:
            raise Big()
        buf.append(b)
    f.retrbinary('RETR ' + p, add, 65536)
    return b''.join(buf)


def session(c, pw, work, again=False):
    """mở kết nối rồi chạy work(f); tên file không phải UTF-8 thì thử lại bằng latin-1"""
    for enc in ('utf-8', 'latin-1'):
        f = None
        try:
            f = connect(c, pw, enc)
            r = work(f)
            try:
                f.quit()
            except Exception:
                pass
            return r
        except UnicodeDecodeError:
            if enc == 'latin-1':
                raise
        except (EOFError, BrokenPipeError, ConnectionResetError):      # rớt kết nối giữa chừng: thử lại một lần
            if again:
                raise
            time.sleep(2)
            return session(c, pw, work, True)
        finally:
            if f:
                f.close()


def check(c, pw, known, everything=False):
    """known {path:(size,mtime)} -> dict(all, new, chg, gone, got[(path,bytes,mtime)], wait, skip, left)"""
    def work(f):
        A = walk(f, c)
        new = [p for p in A if p not in known]
        chg = [p for p in A if p in known and tuple(known[p]) != A[p]]
        want = sorted(A if everything else new + chg, key=lambda p: (-A[p][1], p))   # mới nhất trước
        r = dict(all=A, new=new, chg=chg, gone=[p for p in known if p not in A], got=[], wait=[], skip=[], left=0)
        tot = 0
        for k, p in enumerate(want):
            if A[p][0] > MAXFILE:
                r['skip'].append(p)
                continue
            if tot + A[p][0] > MAXRUN and r['got']:
                r['left'] = len(want) - k
                break
            try:
                b = fetch(f, p)
            except Big:
                raise ConnectionError(f'{p} lớn hơn 50 MB, hãy loại file này khỏi mẫu tên')
            tot += len(b)
            r['got'].append((p, b, A[p][1]))
        if r['got']:            # file còn đang được ghi thì để lượt sau
            B = walk(f, c)
            r['wait'] = [p for p, b, t in r['got'] if B.get(p) != A[p] or len(b) != A[p][0]]
            r['got'] = [x for x in r['got'] if x[0] not in set(r['wait'])]
        return r
    return session(c, pw, work)
