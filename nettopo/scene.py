"""Trang vẽ trung gian: cùng một scene xuất ra drawio XML và JSON cho web."""
import html, math, re
esc = lambda s: html.escape(str(s), quote=True)
F = 'fontFamily=Helvetica;'
C = dict(spine='#0B3C5D', leaf='#1F6FB2', leaf2='#0E8A7D', leaf3='#7A5C00', bgw='#6A3FA0', lsv='#8A4B08', ext='#4A5560', router='#4A5560', switch='#4A5560', mgmt='#4A5560',
         firewall='#B3261E', ips='#B3261E', waf='#B3261E', lb='#A65E00', storage='#A65E00', server='#5B6770', ok='#0A7FD1', down='#D92D20', warn='#D9730D', peer='#7B1FA2', s2='#C0562B', none='#9AA3AB')
T = dict(spine='#E3EDF5', leaf='#EAF3FB', leaf2='#E6F5F3', leaf3='#FBF6E3', bgw='#F1EBF9', lsv='#FBF1E4', ext='#F1F3F5', router='#F1F3F5', switch='#F1F3F5', mgmt='#F1F3F5',
         firewall='#FDECEA', ips='#FDECEA', waf='#FDECEA', lb='#FFF4E0', storage='#FFF4E0', server='#F7F9FA', none='#F4F4F4')
SPC = [C['spine'], C['s2'], '#00695C', '#5D4037']     # viền Spine và link logic ở trang L3


def port(z):
    """Quy định màu cổng vật lý: xanh nước biển nét liền; shutdown hoặc down thì đỏ gạch đứt"""
    return dict(col=C['down'], dash=True) if z.get('down') else dict(col=C['ok'], dash=False)


LEG_UP, LEG_DOWN = (C['ok'], 0, 2, 'Cổng vật lý'), (C['down'], 1, 2, 'Cổng shutdown hoặc down')


class Page:
    def __init__(s, name, title='', sub='', kind=''):
        s.name, s.kind = name, kind
        s.cells, s.n, s.g, s.mx, s.my, s.own = [], 1, {}, 0, 0, {}     # own: node mà một khung chứa, để biết khung nào liên quan
        if title:
            s.text(40, 18, 1200, 34, f'<b>{title}</b>', 22, '#0B3C5D')
            s.text(40, 52, 1700, 34, sub, 12, '#4A5560')

    def v(s, x, y, w, h, val='', st='', parent=None, node=None):
        s.n += 1
        i = f'c{s.n}'
        ox, oy = s.g[parent][:2] if parent else (0, 0)
        s.g[i] = (x + ox, y + oy, w, h)
        if not parent:
            s.mx, s.my = max(s.mx, x + w), max(s.my, y + h)
        s.cells.append(dict(t='v', id=i, x=round(x, 1), y=round(y, 1), w=round(w, 1), h=round(h, 1), val=val, st=st, parent=parent, node=node))
        return i

    def box(s, x, y, w, h, val, col='#4A5560', fill='#FFFFFF', fs=10, extra='', parent=None, node=None):
        return s.v(x, y, w, h, val, f'rounded=1;arcSize=4;absoluteArcSize=1;whiteSpace=wrap;html=1;fillColor={fill};strokeColor={col};fontColor=#1B2430;fontSize={fs};{F}{extra}', parent, node)

    def text(s, x, y, w, h, val, fs=10, col='#1B2430', al='left', extra=''):
        return s.v(x, y, w, h, val, f'text;html=1;whiteSpace=wrap;align={al};verticalAlign=middle;fontSize={fs};fontColor={col};{F}{extra}')

    def icon(s, parent, x, y, sz, kind, dim=False):
        s.n += 1
        s.cells.append(dict(t='i', id=f'c{s.n}', x=round(x, 1), y=round(y, 1), sz=sz, k=kind, dim=dim, parent=parent))

    def e(s, a, b, ax, ay, bx, by, col='#333333', w=1, dash=False, labs=(), pts=(), fs=8, lst='', link=None):
        s.n += 1
        s.cells.append(dict(t='e', id=f'c{s.n}', a=a, b=b, ax=round(ax, 5), ay=round(ay, 5), bx=round(bx, 5), by=round(by, 5), col=col, w=w, dash=dash, fs=fs, lst=lst,
                            pts=[(round(x, 1), round(y, 1)) for x, y in pts], labs=[(t, round(p, 4)) for t, p in labs if t], link=link))

    def h(s, a, b, y, **k):
        ga, gb = s.g[a], s.g[b]
        s.e(a, b, 1, (y - ga[1]) / ga[3], 0, (y - gb[1]) / gb[3], **k)

    def vl(s, a, b, x, **k):
        ga, gb = s.g[a], s.g[b]
        s.e(a, b, (x - ga[0]) / ga[2], 1, (x - gb[0]) / gb[2], 0, **k)

    def legend(s, x, y, items):
        for col, dash, w, t in items:
            a = s.v(x, y + 6, 1, 1, '', 'fillColor=none;strokeColor=none;')
            b = s.v(x + 42, y + 6, 1, 1, '', 'fillColor=none;strokeColor=none;')
            s.e(a, b, 0, 0, 0, 0, col=col, w=w, dash=dash)
            tw = len(t) * 6.1 + 14
            s.text(x + 50, y - 4, tw, 20, t, 11)
            x += 60 + tw

    # ------- xuất
    def xml(s, icons, idx):
        o = []
        for c in s.cells:
            pa = c.get('parent') or '1'
            if c['t'] == 'v':
                o.append(f'<mxCell id="{c["id"]}" value="{esc(c["val"])}" style="{esc(c["st"])}" vertex="1" parent="{pa}"><mxGeometry x="{c["x"]:g}" y="{c["y"]:g}" width="{c["w"]:g}" height="{c["h"]:g}" as="geometry"/></mxCell>')
            elif c['t'] == 'i':
                k = icons.get(c['k'] + ('_s' if c['sz'] <= 26 else '')) or icons.get('server')
                if not k:
                    continue
                r, sz = k['r'], c['sz']
                w, h = (sz, sz / r) if r >= 1 else (sz * r, sz)
                st = f"shape=image;html=1;imageAspect=0;aspect=fixed;connectable=0;pointerEvents=0;{'opacity=40;' if c['dim'] else ''}image=data:image/png,{k['b']};"
                o.append(f'<mxCell id="{c["id"]}" style="{st}" vertex="1" parent="{pa}"><mxGeometry x="{c["x"] + (sz - w) / 2:g}" y="{c["y"] + (sz - h) / 2:g}" width="{w:g}" height="{h:g}" as="geometry"/></mxCell>')
            else:
                p = ''.join(f'<mxPoint x="{x:g}" y="{y:g}"/>' for x, y in c['pts'])
                p = f'<Array as="points">{p}</Array>' if p else ''
                st = f"endArrow=none;html=1;rounded=0;strokeColor={c['col']};strokeWidth={c['w']};exitX={c['ax']};exitY={c['ay']};exitDx=0;exitDy=0;entryX={c['bx']};entryY={c['by']};entryDx=0;entryDy=0;exitPerimeter=0;entryPerimeter=0;{'dashed=1;' if c['dash'] else ''}"
                o.append(f'<mxCell id="{c["id"]}" style="{st}" edge="1" parent="1" source="{c["a"]}" target="{c["b"]}"><mxGeometry relative="1" as="geometry">{p}</mxGeometry></mxCell>')
                for n, (t, pos) in enumerate(c['labs']):
                    o.append(f'<mxCell id="{c["id"]}l{n}" value="{esc(t)}" style="edgeLabel;html=1;align=center;verticalAlign=middle;resizable=0;fontSize={c["fs"]};fontColor=#1B2430;labelBackgroundColor=#FFFFFF;{F}{c["lst"]}" vertex="1" connectable="0" parent="{c["id"]}"><mxGeometry x="{pos}" relative="1" as="geometry"><mxPoint as="offset"/></mxGeometry></mxCell>')
        return f'<diagram id="p{idx}" name="{esc(s.name)}"><mxGraphModel dx="1400" dy="900" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="{math.ceil(s.mx + 40)}" pageHeight="{math.ceil(s.my + 40)}" background="#FFFFFF" math="0" shadow="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>{"".join(o)}</root></mxGraphModel></diagram>'

    def json(s):
        """toạ độ tuyệt đối, sẵn sàng vẽ trên web"""
        B, I, E = [], [], []
        nd = {c['id']: c['node'] or s.own.get(c['id']) for c in s.cells if c['t'] == 'v'}
        for c in s.cells:
            if c['t'] == 'v':
                x, y, w, h = s.g[c['id']]
                if 'strokeColor=none' in c['st'] and not c['val']:
                    continue
                B.append(dict(x=round(x, 1), y=round(y, 1), w=c['w'], h=c['h'], v=c['val'], s=c['st'], n=c['node'], **({'o_': s.own[c['id']]} if c['id'] in s.own else {})))
            elif c['t'] == 'i':
                g = s.g[c['parent']]
                I.append(dict(x=round(g[0] + c['x'], 1), y=round(g[1] + c['y'], 1), z=c['sz'], k=c['k'], d=c['dim'], n=nd.get(c['parent'])))
            else:
                ga, gb = s.g[c['a']], s.g[c['b']]
                P = [(ga[0] + c['ax'] * ga[2], ga[1] + c['ay'] * ga[3])] + list(c['pts']) + [(gb[0] + c['bx'] * gb[2], gb[1] + c['by'] * gb[3])]
                E.append(dict(p=[(round(x, 1), round(y, 1)) for x, y in P], c=c['col'], w=c['w'], d=c['dash'], f=c['fs'], l=c['labs'], r='horizontal=0' in c['lst'], al='left' if 'align=left' in c['lst'] else '', k=c['link'], a=nd.get(c['a']), b=nd.get(c['b'])))
        return dict(name=s.name, kind=s.kind, w=math.ceil(s.mx + 40), h=math.ceil(s.my + 40), b=B, i=I, e=E)


def drawio(pages, icons):
    return '<mxfile host="app.diagrams.net" type="device">' + ''.join(p.xml(icons, n + 1) for n, p in enumerate(pages)) + '</mxfile>'
