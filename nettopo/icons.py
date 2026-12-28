"""Bộ icon: nhận .docx (bảng Icon | Loại thiết bị), .zip hoặc ảnh lẻ (tên file = vai trò)."""
import io, re, base64, zipfile, json, unicodedata
from pathlib import Path
from PIL import Image, ImageDraw
Image.MAX_IMAGE_PIXELS = 40_000_000
ROLES = dict(spine='Spine', leaf='Leaf', lsv='Leaf Service', bgw='Border Gateway', switch='Switch', mgmt='Switch quản trị', router='Router', firewall='Firewall', lb='Load Balancer', ips='IPS', waf='WAF', server='Server', storage='Storage')
KEY = [('spine', r'\bspine'), ('bgw', r'bgw|border'), ('lsv', r'leaf.?service|\blsv\b'), ('leaf', r'^leaf|\bleaf$'), ('waf', r'\bwaf'), ('firewall', r'firewall|\bfw\b'), ('lb', r'load.?balancer|\blb\b'), ('ips', r'\bips\b'),
       ('storage', r'storage|luu tru|\bnas\b'), ('server', r'^server|\bserver \(rack|^may chu'), ('mgmt', r'switch.?(mgmt|mgt|quan tri)|^mgmt|^mgt'), ('switch', r'switch'), ('router', r'router|\bbb\b')]


def role_of(t):
    t = unicodedata.normalize('NFD', t.lower().replace('đ', 'd'))
    t = ''.join(c for c in t if not unicodedata.combining(c)).strip()
    return next((r for r, p in KEY if re.search(p, t)), None)


def make(data):
    im = Image.open(io.BytesIO(data))
    if im.format not in ('PNG', 'JPEG', 'GIF', 'WEBP', 'BMP'):
        raise ValueError('định dạng ảnh không hỗ trợ')
    im = im.convert('RGBA')
    im.thumbnail((1200, 1200))
    if im.getpixel((0, 0))[3] == 255 and min(im.getpixel((0, 0))[:3]) > 235:
        q = Image.new('RGBA', (im.width + 2, im.height + 2), (255, 255, 255, 255))
        q.paste(im, (1, 1))
        ImageDraw.floodfill(q, (0, 0), (255, 255, 255, 0), thresh=40)
        im = q
    im = im.crop(im.getchannel('A').getbbox() or (0, 0, im.width, im.height))
    out = {}
    for sfx, w in (('', 132), ('_s', 60)):
        t = im.copy()
        t.thumbnail((w, w), Image.LANCZOS)
        b = io.BytesIO()
        t.quantize(96 if not sfx else 48, method=Image.Quantize.FASTOCTREE).save(b, 'PNG')
        out[sfx] = dict(b=base64.b64encode(b.getvalue()).decode(), r=round(im.width / im.height, 4))
    return out


def _zip(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    if sum(i.file_size for i in z.infolist()) > 80_000_000 or len(z.infolist()) > 2000:
        raise ValueError('file nén quá lớn')
    return z


def load(name, data):
    """-> {role: {'':..., '_s':...}}"""
    n = name.lower()
    R = {}
    if n.endswith('.docx'):
        z = _zip(data)
        rel = {}
        for x in re.findall(r'<Relationship [^>]+>', z.read('word/_rels/document.xml.rels').decode('utf8', 'replace')):
            i, t = re.search(r'\bId="([^"]+)"', x), re.search(r'Target="([^"]+)"', x)
            if i and t:
                rel[i.group(1)] = t.group(1)
        doc = z.read('word/document.xml').decode('utf8', 'replace')
        for row in re.findall(r'<w:tr[ >].*?</w:tr>', doc, re.S):
            cells = re.findall(r'<w:tc>.*?</w:tc>', row, re.S)
            img = next((rel.get(m) for c in cells for m in re.findall(r'r:embed="([^"]+)"', c) if rel.get(m)), None)
            tx = [''.join(re.findall(r'<w:t[^>]*>([^<]*)', c)).strip() for c in cells]
            t = next((q for q in tx if q and not q.isdigit()), '')
            r = role_of(t)
            if img and r and r not in R and ('word/' + img) in z.namelist():
                R[r] = make(z.read('word/' + img))
    elif n.endswith('.zip'):
        z = _zip(data)
        for i in z.namelist():
            if re.search(r'\.(png|jpe?g|gif|webp|bmp)$', i.lower()) and '__MACOSX' not in i:
                r = role_of(re.sub(r'[_\-]+', ' ', i.split('/')[-1].rsplit('.', 1)[0]))
                if r and r not in R:
                    R[r] = make(z.read(i))
    else:
        r = role_of(re.sub(r'[_\-]+', ' ', name.rsplit('.', 1)[0]))
        if not r:
            raise ValueError('không đoán được vai trò từ tên file')
        R[r] = make(data)
    if not R:
        raise ValueError('không tìm thấy icon nào khớp vai trò')
    return R


FALL = dict(mgmt='switch', ips='firewall', waf='firewall', lsv='leaf', bgw='leaf', storage='server')


def flat(R):
    """dạng phẳng cho drawio: {role, role_s}"""
    o = {}
    for r in ROLES:
        q = R.get(r) or R.get(FALL.get(r, ''))
        if q:
            o[r], o[r + '_s'] = q[''], q['_s']
    return o


def default():
    """bộ icon mặc định trong thư mục icon/; thiếu file nào thì dùng hình vẽ bằng code"""
    D = Path(__file__).resolve().parent / 'icon'
    try:
        ratio = json.loads((D / 'ratio.json').read_text())
    except (OSError, ValueError):
        return drawn()
    R = {}
    for r in ROLES:
        try:
            R[r] = {s: dict(b=base64.b64encode((D / f'{r}{s}.png').read_bytes()).decode(), r=ratio[r]) for s in ('', '_s')}
        except (OSError, KeyError):
            pass
    return R if len(R) == len(ROLES) else {**drawn(), **R}


def drawn():
    """icon vẽ bằng code, dự phòng khi thiếu file"""
    col = dict(spine='#0B3C5D', leaf='#1F6FB2', lsv='#8A4B08', bgw='#6A3FA0', switch='#4A5560', mgmt='#4A5560', router='#0E8A7D', firewall='#B3261E', lb='#3E8E41', ips='#B3261E', waf='#D9730D', server='#5B6770', storage='#A65E00')
    R = {}
    for r, c in col.items():
        im = Image.new('RGBA', (264, 264), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((8, 8, 256, 256), 36, fill=c)
        w = 'white'
        if r in ('server', 'storage'):
            for k in range(3):
                d.rounded_rectangle((44, 50 + k * 60, 220, 98 + k * 60), 8, outline=w, width=10)
                d.ellipse((186, 66 + k * 60, 202, 82 + k * 60), fill=w)
        elif r in ('firewall', 'ips', 'waf'):
            for k in range(4):
                d.line((40, 60 + k * 48, 224, 60 + k * 48), fill=w, width=9)
                for x in ((100, 180) if k % 2 else (72, 140, 208)):
                    if k < 3:
                        d.line((x, 60 + k * 48, x, 108 + k * 48), fill=w, width=9)
        else:
            for y, s in ((96, 1), (168, -1)):
                d.line((56, y, 208, y), fill=w, width=16)
                x = 208 if s > 0 else 56
                d.polygon([(x + 16 * s, y), (x - 26 * s, y - 28), (x - 26 * s, y + 28)], fill=w)
        b = io.BytesIO()
        im.save(b, 'PNG')
        R[r] = make(b.getvalue())
    return R
