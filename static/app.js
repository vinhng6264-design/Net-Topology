'use strict';
const $ = (s, e = document) => e.querySelector(s), $$ = (s, e = document) => [...e.querySelectorAll(s)];
const E = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const S = { sel: {}, me: null, projs: [], pid: 0, v: 0, page: 0, meta: null, ic: null, view: null };
const KN = { node_add: 'Thêm thiết bị', node_del: 'Mất thiết bị', link_add: 'Thêm link', link_del: 'Mất link', link_move: 'Đổi đấu nối', port_change: 'Đổi cổng đầu xa', lldp_lost: 'Mất LLDP', lldp_back: 'Có LLDP lại', ip: 'IP', vrf: 'VRF', vlan: 'VLAN', po: 'Port-channel/vPC', desc: 'Description', route: 'Static route', intf: 'Interface', config: 'Cấu hình khác', shut: 'Shutdown', state: 'Cổng up/down', hw: 'Phần cứng' };
const SV = { high: 'Quan trọng', warn: 'Đáng chú ý', info: 'Thông tin', minor: 'Nhỏ' };
const dt = t => t ? new Date(t * 1000).toLocaleString('vi-VN', { dateStyle: 'short', timeStyle: 'short' }) : '';
const ago = t => { const d = (Date.now() / 1000 - t) / 86400; return !t ? '?' : d < 1 ? 'hôm nay' : Math.floor(d) + ' ngày'; };
const can = () => S.me && S.me.role !== 'viewer', adm = () => S.me && S.me.role === 'admin';
let tt; function toast(m) { const t = $('#toast'); t.textContent = m; t.classList.add('on'); clearTimeout(tt); tt = setTimeout(() => t.classList.remove('on'), 4200); }
async function api(u, o = {}) {
  o.headers = { 'x-nettopo': '1', ...(o.headers || {}) };
  if (o.json) { o.method = o.method || 'POST'; o.body = JSON.stringify(o.json); o.headers['content-type'] = 'application/json'; }
  const r = await fetch(u, o), j = await r.json().catch(() => ({}));
  if (r.status === 401) { S.me = null; boot(); throw Error('Phiên đăng nhập đã hết hạn'); }
  if (!r.ok) throw Error(typeof j.detail === 'string' ? j.detail : 'Lỗi ' + r.status);
  return j;
}
const guard = f => async (...a) => { try { return await f(...a); } catch (e) { toast(e.message); } };
const P = p => `/api/p/${S.pid}/${p}`;

/* ---------- icon giao diện, hộp thoại */
const IC = {
  topo: '<circle cx="9" cy="3.5" r="1.8"/><circle cx="3.5" cy="14" r="1.8"/><circle cx="14.5" cy="14" r="1.8"/><path d="M8.2 5.2 4.4 12.4M9.8 5.2l3.8 7.2M5.3 14h7.4"/>',
  update: '<path d="M9 12V3M5.5 6.2 9 2.8l3.5 3.4M3 11.5v2.7c0 .6.4 1 1 1h10c.6 0 1-.4 1-1v-2.7"/>',
  flow: '<circle cx="3.5" cy="14" r="1.8"/><circle cx="14.5" cy="4" r="1.8"/><path d="M5.3 14h5.2a2.5 2.5 0 0 0 0-5H7.6a2.5 2.5 0 0 1 0-5h5"/>', pickn: '<path d="M3 6V3h3M12 3h3v3M3 12v3h3"/><path d="m8.5 8.5 6.5 2.4-2.8 1.3-1.3 2.8z"/>',
  inv: '<path d="M6.5 4.5h9M6.5 9h9M6.5 13.5h9"/><path d="M2.6 4.5h.8M2.6 9h.8M2.6 13.5h.8"/>', pen: '<path d="m3 15 .8-3.3L12 3.5a1.2 1.2 0 0 1 1.7 0l.8.8a1.2 1.2 0 0 1 0 1.7l-8.2 8.2z"/>',
  src: '<rect x="2.5" y="3" width="13" height="5" rx="1.3"/><rect x="2.5" y="10" width="13" height="5" rx="1.3"/><path d="M5.3 5.5h.1M5.3 12.5h.1M9.5 5.5h3.2M9.5 12.5h3.2"/>',
  hist: '<circle cx="9" cy="9" r="6.5"/><path d="M9 5.3V9l2.5 1.6"/>',
  check: '<path d="M9 2.2 15 4.4v4.1c0 3.6-2.4 6-6 7.3-3.6-1.3-6-3.7-6-7.3V4.4z"/><path d="m6.4 8.9 1.9 1.9 3.4-3.7"/>',
  set: '<path d="M2.5 5h6M12.5 5h3M2.5 13h3M9.5 13h6"/><circle cx="10.5" cy="5" r="2"/><circle cx="7.5" cy="13" r="2"/>',
  wide: '<path d="M6.5 5.5 3 9l3.5 3.5M11.5 5.5 15 9l-3.5 3.5M3 9h12"/>', side: '<rect x="2.5" y="3" width="13" height="12" rx="2"/><path d="M7 3v12"/>', key: '<circle cx="6" cy="12" r="3"/><path d="m8.2 9.8 6-6M11.8 6.2l2 2"/>', out: '<path d="M7 3H4c-.6 0-1 .4-1 1v10c0 .6.4 1 1 1h3M11.5 12.2 14.8 9l-3.3-3.2M14.5 9H7"/>',
  find: '<circle cx="8" cy="8" r="4.7"/><path d="m11.5 11.5 3.5 3.5"/>', dl: '<path d="M9 2.8v8.7M5.5 8.2 9 11.6l3.5-3.4M3 15h12"/>', print: '<path d="M5 6.5V2.8h8v3.7M5 12.5H3.5a1 1 0 0 1-1-1v-4a1 1 0 0 1 1-1h11a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1H13"/><path d="M5 10.5h8v4.7H5z"/>',
  l: '<path d="M11 4 6 9l5 5"/>', r: '<path d="m7 4 5 5-5 5"/>', x: '<path d="m4.5 4.5 9 9M13.5 4.5l-9 9"/>', plus: '<path d="M9 4v10M4 9h10"/>', minus: '<path d="M4 9h10"/>', fit: '<path d="M3 6.5V3h3.5M11.5 3H15v3.5M15 11.5V15h-3.5M6.5 15H3v-3.5"/>',
  copy: '<rect x="6" y="6" width="9" height="9" rx="1.5"/><path d="M12 6V4.5A1.5 1.5 0 0 0 10.5 3h-6A1.5 1.5 0 0 0 3 4.5v6A1.5 1.5 0 0 0 4.5 12H6"/>', warn: '<path d="M9 3 16 15H2z"/><path d="M9 7.5v3.2M9 12.9v.1"/>'
};
const ico = k => `<svg class="i" viewBox="0 0 18 18" aria-hidden="true">${IC[k]}</svg>`;
const LOGO = '<img class="lgo" src="/static/logo.png" alt="">';
/* trả về giá trị nút được bấm, chuỗi nhập vào nếu có ô nhập, hoặc null khi đóng */
function ask(title, text, btns, input) {
  return new Promise(res => {
    const d = document.createElement('dialog'); d.innerHTML = `<form method="dialog"><h3>${E(title)}</h3>${text ? `<p>${E(text)}</p>` : ''}${input ? `<input aria-label="${E(title)}" placeholder="${E(input)}" required>` : ''}<div class="row"><button class="btn" value="" formnovalidate>Hủy</button>${btns.map(([v, n, c]) => `<button class="btn ${c || 'p'}" value="${v}">${E(n)}</button>`).join('')}</div></form>`;
    document.body.append(d); d.onclose = () => { const v = d.returnValue; d.remove(); res(v ? (input ? $('input', d).value.trim() : v) : null); };
    if (input) $('input', d).onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); $('button.p', d).click(); } };
    d.showModal(); ($('input', d) || $('.row .btn:last-child', d)).focus();
  });
}
const code = t => `<div class="cd"><code>${E(t)}</code><button type="button" class="ib cp" aria-label="Sao chép" title="Sao chép">${ico('copy')}</button></div>`;
document.addEventListener('click', e => {
  const b = e.target.closest('.cp'); if (!b) return; const t = b.previousElementSibling.textContent;
  const ok = () => toast('Đã sao chép');
  if (navigator.clipboard && isSecureContext) return navigator.clipboard.writeText(t).then(ok);
  const a = document.createElement('textarea'); a.value = t; a.style.position = 'fixed'; a.style.opacity = 0; document.body.append(a); a.select(); document.execCommand('copy'); a.remove(); ok();
});
document.addEventListener('keydown', e => {
  if (e.target.closest('input,select,textarea,dialog')) return;
  if (e.key.toLowerCase() === 'f' && !e.ctrlKey && !e.metaKey && !e.altKey && $('.wd')) wide(); else if (e.key === '/' && $('#q')) { e.preventDefault(); $('#q').focus(); } else if (e.key === 'Escape') $('#cl')?.click();
});

/* ---------- đăng nhập */
async function boot() {
  const m = await api('/api/me');
  if (m.setup || m.login) return login(m.setup);
  S.me = m; S.projs = await api('/api/projects');
  let h = new URLSearchParams(location.hash.slice(1));
  S.pid = +h.get('p') || +localPid() || (S.projs[0] || {}).id || 0;
  if (!S.projs.some(p => p.id === S.pid)) S.pid = (S.projs[0] || {}).id || 0;
  route();
}
const localPid = () => { try { return localStorage.ntp; } catch { return 0; } };
function login(setup) {
  $('#app').innerHTML = `<div class="lgp"><form class="card lg"><div class="brand">${LOGO}<span>Net Topo</span></div><h2>${setup ? 'Thiết lập lần đầu' : 'Đăng nhập'}</h2>
  ${setup ? '<p class="mut">Tạo tài khoản quản trị. Mã thiết lập nằm trong file <span class="mono">data/setup_code</span> trên server.</p><label for="c">Mã thiết lập</label><input id="c" autocomplete="off" required>' : ''}
  <label for="u">Tên đăng nhập</label><input id="u" autocomplete="username" required><label for="p">Mật khẩu</label><input id="p" type="password" autocomplete="${setup ? 'new' : 'current'}-password" required>
  <div class="err" role="alert"></div><button class="btn p">${setup ? 'Tạo tài khoản' : 'Đăng nhập'}</button></form></div>`; $('input').focus();
  $('form').onsubmit = async e => { e.preventDefault(); try { await api(setup ? '/api/setup' : '/api/login', { json: { code: $('#c')?.value, name: $('#u').value, pw: $('#p').value } }); boot(); } catch (x) { $('.err').textContent = x.message; } };
}

/* ---------- khung */
async function addProj() { const n = await ask('Thêm hệ thống mạng', 'Mỗi hệ thống có log, icon và lịch sử riêng.', [['1', 'Thêm']], 'Ví dụ: DC Hòa Lạc'); if (!n) return; const q = await api('/api/projects', { json: { name: n } }); S.projs = await api('/api/projects'); location.hash = `p=${q.id}&t=update`; }
const TABS = [['topo', 'Topology'], ['flow', 'Flow traffic'], ['inv', 'Inventory'], ['update', 'Cập nhật'], ['src', 'Nguồn log'], ['hist', 'Lịch sử'], ['check', 'Kiểm tra'], ['set', 'Cài đặt']];
function go(o) { const h = new URLSearchParams(location.hash.slice(1)); for (const k in o) o[k] ? h.set(k, o[k]) : h.delete(k); location.hash = h; }
window.onhashchange = () => S.me && route();
const ROLE = { admin: 'Quản trị', editor: 'Cập nhật', viewer: 'Chỉ xem' };
const isMin = () => { try { return localStorage.ntm === '1'; } catch { return false; } };
function shell(t) {
  const key = JSON.stringify([S.pid, S.me, S.projs.map(p => [p.id, p.name])]);
  if (!$('.shell') || S.key !== key) {
    S.key = key; S.meta = null; document.body.classList.toggle('min', isMin());
    $('#app').innerHTML = `<div class="shell"><nav><div class="brand">${LOGO}<span>Net Topo</span><button class="ib" id="sd" aria-label="Thu gọn hoặc mở thanh bên" title="Thu gọn hoặc mở thanh bên">${ico('side')}</button></div>
    <div class="pj"><select aria-label="Hệ thống mạng">${S.projs.length ? '' : '<option value="" selected disabled>Chưa có hệ thống</option>'}${S.projs.map(p => `<option value="${p.id}" ${p.id === S.pid ? 'selected' : ''}>${E(p.name)}</option>`).join('')}${adm() ? '<option value="new">Thêm hệ thống mạng…</option>' : ''}</select></div>
    <div class="mn">${TABS.map(([k, n]) => `<a href="#" data-t="${k}" title="${n}">${ico(k)}<span>${n}</span></a>`).join('')}</div><div class="pgs" hidden></div>
    <div class="me"><div class="av" style="flex:none">${E(S.me.name[0].toUpperCase())}</div><div><b>${E(S.me.name)}</b><small>${ROLE[S.me.role]}</small></div><button class="ib" id="pw" aria-label="Đổi mật khẩu" title="Đổi mật khẩu">${ico('key')}</button><button class="ib" id="out" aria-label="Đăng xuất" title="Đăng xuất">${ico('out')}</button></div></nav><main></main>${hdl('nonav')}</div>`;
    $('#sd').onclick = () => { const m = document.body.classList.toggle('min'); try { localStorage.ntm = m ? '1' : ''; } catch { } S.fit?.(); };
    $('nav select').onchange = guard(async e => {
      if (e.target.value === 'new') { e.target.value = S.pid || ''; return addProj(); }
      else location.hash = `p=${e.target.value}&t=${new URLSearchParams(location.hash.slice(1)).get('t') || 'topo'}`;
    });
    $$('.mn a').forEach(a => a.onclick = e => { e.preventDefault(); location.hash = new URLSearchParams({ p: S.pid, t: a.dataset.t }); });
    $('#out').onclick = guard(async () => { await api('/api/logout', { method: 'POST' }); S.key = 0; boot(); }); $('#pw').onclick = pwForm;
  }
  $$('.mn a').forEach(a => a.classList.toggle('on', a.dataset.t === t)); $('.pgs').hidden = t !== 'topo'; badge(); setBars({});
}
/* ẩn hiện hai thanh dọc: nonav là menu, nofp là khung nhập flow; nhớ theo trình duyệt */
const bars = () => { try { return JSON.parse(localStorage.ntb || '{}'); } catch { return {}; } };
function setBars(o) {
  const b = { ...bars(), ...o }; try { localStorage.ntb = JSON.stringify(b); } catch { } S.bars = b; const c = document.body.classList; c.toggle('nonav', !!b.nonav); c.toggle('nofp', !!b.nofp);
  $$('.hdl').forEach(h => { const off = !!b[h.dataset.b], t = (off ? 'Hiện ' : 'Ẩn ') + (h.dataset.b === 'nonav' ? 'menu' : 'khung nhập flow'); h.innerHTML = ico(off ? 'r' : 'l'); h.title = t; h.setAttribute('aria-label', t); });
  $$('.wd').forEach(w => { const f = isWide(b); w.innerHTML = `${ico('wide')}<span>${f ? 'Thu lại' : 'Mở rộng'}</span>`; w.title = (f ? 'Hiện lại các thanh bên' : 'Ẩn các thanh bên để sơ đồ to hơn') + ' (phím F)'; }); S.fit?.();
}
const isWide = b => !!b.nonav && (!$('.fw') || !!b.nofp), wide = () => { const f = !isWide(S.bars || bars()); setBars({ nonav: f, nofp: f }); };
const hdl = b => `<button class="hdl" data-b="${b}"></button>`, WD = '<button class="btn wd"></button>';
document.addEventListener('click', e => { const h = e.target.closest('.hdl'); if (h) setBars({ [h.dataset.b]: !(S.bars || bars())[h.dataset.b] }); else if (e.target.closest('.wd')) wide(); });
function badge() {
  const p = S.projs.find(p => p.id === S.pid), n = p?.pend, a = $('.mn [data-t=update]'), b = $('.mn [data-t=src]'); $$('.mn .n').forEach(x => x.remove());
  if (n) a.insertAdjacentHTML('beforeend', `<span class="n" title="Đang chờ duyệt">${n}</span>`); if (p?.alert) b.insertAdjacentHTML('beforeend', `<span class="n" title="${E(p.alert)}">!</span>`);
}
/* mỗi 30 giây xem server có phiên bản mới, mục chờ duyệt hay cảnh báo nguồn log không */
setInterval(async () => {
  if (!S.me || document.hidden || !$('.shell')) return;
  try { S.projs = await api('/api/projects'); } catch { return; }
  badge(); const p = S.projs.find(p => p.id === S.pid), B = $('.tp .bar');
  if (B && !S.v && S.meta?.v.cur && p?.no > S.meta.v.no && !$('#nw')) { B.insertAdjacentHTML('beforebegin', `<div class="old" id="nw"><span>Topology vừa được cập nhật lên phiên bản ${p.no}.</span><button class="lnk">Xem bản mới</button></div>`); $('#nw button').onclick = () => route(); }
}, 30000);
async function route() {
  const h = new URLSearchParams(location.hash.slice(1)), t = h.get('t') || 'topo', q = S.seq = (S.seq || 0) + 1;
  if (+h.get('p')) S.pid = +h.get('p');
  try { localStorage.ntp = S.pid; } catch { }
  S.v = +h.get('v') || 0; S.fit = null; const pr = S.projs.find(p => p.id === S.pid); shell(t);
  let M = $('main');
  if (!S.pid) { M.innerHTML = `<div class="empty">${ico('topo')}<h2>Chưa có hệ thống mạng</h2><p>${adm() ? 'Tạo hệ thống đầu tiên rồi nạp log của thiết bị.' : 'Nhờ quản trị viên tạo hệ thống mạng.'}</p>${adm() ? '<button class="btn p" id="addp">Thêm hệ thống mạng</button>' : ''}</div>`; if (adm()) M.querySelector('#addp').onclick = guard(addProj); return; }
  try { await ({ topo: vTopo, flow: vFlow, inv: vInv, update: vUpdate, src: vSrc, hist: vHist, check: vCheck, set: vSet }[t] || vTopo)(M, h, () => q !== S.seq); if (t !== 'topo') M.scrollTop = 0; } catch (e) {
    if (q !== S.seq || !$('main')) return; $('.pgs').innerHTML = '';
    M.innerHTML = `<div class="empty">${ico('topo')}<h2>${E(pr?.name)}</h2><p>${E(e.message)}</p>${can() ? '<button class="btn p">Nạp log</button>' : ''}</div>`; const b = $('.btn', M); if (b) b.onclick = () => location.hash = new URLSearchParams({ p: S.pid, t: 'update' });
  }
}
function pwForm() {
  $('main').innerHTML = `<div class="pad"><div class="hd2"><h2>Đổi mật khẩu</h2></div><form class="card f" style="max-width:400px"><label for="a">Mật khẩu hiện tại</label><input id="a" style="width:100%" type="password" autocomplete="current-password"><label for="b">Mật khẩu mới</label><input id="b" style="width:100%" type="password" autocomplete="new-password"><p style="margin:20px 0 0"><button class="btn p">Đổi mật khẩu</button></p></form></div>`;
  $('main form').onsubmit = guard(async e => { e.preventDefault(); await api('/api/password', { json: { old: $('#a').value, pw: $('#b').value } }); toast('Đã đổi mật khẩu'); route(); });
}

/* ---------- vẽ scene */
const css = s => Object.fromEntries(s.split(';').filter(Boolean).map(x => { const i = x.indexOf('='); return i < 0 ? [x, 1] : [x.slice(0, i), x.slice(i + 1)]; }));
function scene(d, chg = {}) {
  const o = [], R = (S.ic || {}).ratio || {};
  for (const b of d.b) {
    const s = css(b.s), al = s.align || 'center', va = s.verticalAlign || 'middle', none = v => !v || v === 'none';
    let st = `left:${b.x}px;top:${b.y}px;width:${b.w}px;height:${b.h}px;font-size:${s.fontSize || 12}px;color:${s.fontColor || '#1b2430'};text-align:${al};justify-content:${{ top: 'flex-start', bottom: 'flex-end' }[va] || 'center'};`;
    const sw = !s.text && !none(s.strokeColor);
    if (s.swimlane) { o.push(`<div class="b${b.o ? ' o' : ''}" style="${st}justify-content:flex-start;border:1px solid ${s.strokeColor};background:#fff"><div style="background:${s.fillColor};height:22px;line-height:22px;font-weight:600;padding:0 6px;overflow:hidden;white-space:nowrap">${b.v}</div></div>`); continue; }
    if (sw) st += `border:${s.strokeWidth || 1}px ${+s.dashed ? 'dashed' : 'solid'} ${s.strokeColor};border-radius:4px;`;
    if (!none(s.fillColor)) st += `background:${s.fillColor};`;
    st += `padding:${+(s.spacingTop || 0) + +(s.spacing || 2)}px ${+(s.spacingRight || 0) + 3}px ${+(s.spacingBottom || 0) + 2}px ${Math.max(0, +(s.spacingLeft || 0) + +(s.spacing || 3))}px;`;
    let c = b.o ? ' o' : '', sev = '';
    if (b.n) { c += ' n'; for (const n of b.n.split('|')) if (chg[n]) sev = !sev || chg[n] === 'high' ? chg[n] : sev; if (sev) c += ' c-' + sev; }
    o.push(`<div class="b${c}" ${b.n ? `data-n="${E(b.n)}" tabindex="-1"` : ''} style="${st}"><div>${b.v}</div></div>`);
  }
  const sv = [], lb = [], ha = [], hv = [];      // viền trắng của mọi flow nằm dưới, mũi tên nằm trên
  for (const [ei, e] of d.e.entries()) {
    const pts = (e.rv ? e.p.slice().reverse() : e.p).map(p => p.join(',')).join(' ');
    if (e.fl) { ha.push(`<polyline class="fh${e.bi ? ' bi' : ''}" points="${pts}" fill="none" stroke="#fff" stroke-linejoin="round"/>`); hv.push(`<path class="fl" data-f="${ei}" fill="none" stroke="${e.c}"/>`); }
    else sv.push(`<polyline class="e${e.o ? ' o' : ''}" points="${e.p.map(p => p.join(',')).join(' ')}" fill="none" stroke="${e.c}" stroke-width="${e.w}" ${e.d ? 'stroke-dasharray="6 5"' : ''}/>`);
    if (!e.l.length) continue;
    const sg = []; let T = 0; for (let i = 1; i < e.p.length; i++) { const l = Math.hypot(e.p[i][0] - e.p[i - 1][0], e.p[i][1] - e.p[i - 1][1]); sg.push(l); T += l; }
    for (const [t, r] of e.l) {
      let k = (r + 1) / 2 * T, i = 0; while (i < sg.length - 1 && k > sg[i]) k -= sg[i++];
      const f = sg[i] ? k / sg[i] : 0, a = e.p[i], b = e.p[i + 1], x = a[0] + (b[0] - a[0]) * f, y = a[1] + (b[1] - a[1]) * f;
      lb.push(`<div class="el${e.o ? ' o' : ''}" data-e="${ei}" style="left:${x}px;top:${y}px;font-size:${e.f}px;${e.r ? 'transform:translate(-50%,-50%) rotate(-90deg);' : e.al ? 'transform:translate(2px,-50%);text-align:left;' : ''}">${t}</div>`);
    }
  }
  const im = d.i.map(i => { const r = R[i.k] || 1, w = r >= 1 ? i.z : i.z * r, h = r >= 1 ? i.z / r : i.z; return `<img class="ic${i.o ? ' o' : ''}" alt="" src="${P('icon/' + i.k + '.png?t=' + (S.ic?.t || 0))}" style="left:${i.x + (i.z - w) / 2}px;top:${i.y + (i.z - h) / 2}px;width:${w}px;height:${h}px;${i.d ? 'opacity:.4' : ''}">`; });
  return `<svg width="${d.w}" height="${d.h}">${sv.join('')}${ha.join('')}${hv.join('')}</svg>${o.join('')}${im.join('')}${lb.join('')}${(d.g || []).map(g => `<div class="stp" style="left:${g.x}px;top:${g.y}px;background:${g.c}">${E(g.t)}</div>`).join('')}`;
}

const ZM = `<div class="zm"><button class="ib" data-z="out" aria-label="Thu nhỏ">${ico('minus')}</button><button class="z" data-z="1" title="Về 100%">100%</button><button class="ib" data-z="in" aria-label="Phóng to">${ico('plus')}</button><button class="ib" data-z="fit" aria-label="Vừa màn hình" title="Vừa màn hình">${ico('fit')}</button></div>`;
/* chuỗi mũi tên >>>> dọc theo đường đi của flow; bi: link đi cả hai chiều thì lệch sang phải theo chiều đi */
function chevrons(P, fw, bi, step, ph) {
  let o = '', left = ph * step * fw; const n1 = v => v.toFixed(1);
  for (let i = 1; i < P.length; i++) {
    const [x, y] = P[i - 1], dx = P[i][0] - x, dy = P[i][1] - y, n = Math.hypot(dx, dy); if (!n) continue; const a = dx / n, b = dy / n, k = bi ? 2.4 * fw : 0;
    for (; left < n; left += step * fw) { const cx = x + a * left - b * k, cy = y + b * left + a * k, f = (s, t) => n1(cx + (a * s - b * t) * fw) + ' ' + n1(cy + (b * s + a * t) * fw); o += `M${f(-.75, -1.45)}L${f(.75, 0)}L${f(-.75, 1.45)}`; }
    left -= n;
  }
  return o;
}
/* khung vẽ: kéo, zoom, bấm node, làm nổi một nhóm node */
function canvas(cv, d, o = {}) {
  let st = $('.st', cv); if (!st) { st = document.createElement('div'); st.className = 'st'; cv.prepend(st); }
  let z = 1, x = 0, y = 0, FL = [], raf = 0, last = 0; const slow = matchMedia('(prefers-reduced-motion:reduce)').matches;
  const flow = t => { if (!st.isConnected || !FL.length) { raf = 0; return; } if (t - last > 40 || slow) { last = t; const fw = Math.max(2.4, 1.7 / z), ph = slow ? .5 : t / 900 % 1; for (const [el, e, P] of FL) el.setAttribute('d', chevrons(P, fw, e.bi, e.fl === 2 ? 6 : 3.6, ph)); } raf = slow ? 0 : requestAnimationFrame(flow); };
  const Z = o.bar && $('.z', o.bar), ap = () => { st.style.transform = `translate(${x}px,${y}px) scale(${z})`; st.style.setProperty('--fw', Math.max(2.4, 1.7 / z) + 'px'); st.style.setProperty('--k', Math.min(3.2, Math.max(1, .5 / z))); if (slow && FL.length) flow(1e9); if (Z) Z.textContent = Math.round(z * 100) + '%'; };
  const set = D => { d = D; st.style.width = d.w + 'px'; st.style.height = d.h + 'px'; st.innerHTML = scene(d, o.chg || {}); FL = $$('.fl', st).map(el => { const e = d.e[el.dataset.f]; return [el, e, e.rv ? e.p.slice().reverse() : e.p]; }); if (FL.length && !raf) raf = requestAnimationFrame(flow); }; set(d);
  const note = () => { const n = $('.hn', cv); return n ? n.offsetHeight + 14 : 0; };      // chừa chỗ cho bảng ghi các hop ở đáy khung
  const fit = () => { const r = cv.getBoundingClientRect(), H = r.height - note(); z = Math.min((r.width - 32) / d.w, (H - 32) / d.h, 1.2); x = (r.width - d.w * z) / 2; y = Math.max(16, (H - d.h * z) / 2); ap(); };
  const zoom = (f, cx, cy) => { const r = cv.getBoundingClientRect(); cx = cx ?? r.width / 2; cy = cy ?? r.height / 2; const k = Math.max(.05, Math.min(5, z * f)); x = cx - (cx - x) * k / z; y = cy - (cy - y) * k / z; z = k; ap(); };
  cv.onscroll = () => { cv.scrollLeft = cv.scrollTop = 0; };      // khung vẽ chỉ di chuyển bằng transform
  fit(); if (o.bar) $$('[data-z]', o.bar).forEach(b => b.onclick = () => ({ fit, in: () => zoom(1.4), out: () => zoom(1 / 1.4), 1: () => zoom(1 / z) })[b.dataset.z]());
  const off = e => e.target.closest('.dw,.slp,.hn');
  cv.onwheel = e => { if (off(e)) return; e.preventDefault(); const r = cv.getBoundingClientRect(); zoom(Math.exp(-e.deltaY * (e.ctrlKey ? .01 : .0016)), e.clientX - r.left, e.clientY - r.top); };
  const pt = new Map(); let mv = 0, pd = 0;
  cv.onpointerdown = e => { if (off(e)) return; pt.set(e.pointerId, [e.clientX, e.clientY]); mv = 0; };
  cv.onpointermove = e => {
    if (!pt.has(e.pointerId)) return; const a = pt.get(e.pointerId), dx = e.clientX - a[0], dy = e.clientY - a[1]; pt.set(e.pointerId, [e.clientX, e.clientY]);
    if (pt.size === 2) { const [p, q] = [...pt.values()], D = Math.hypot(p[0] - q[0], p[1] - q[1]), r = cv.getBoundingClientRect(); if (pd) zoom(D / pd, (p[0] + q[0]) / 2 - r.left, (p[1] + q[1]) / 2 - r.top); pd = D; mv = 9; return; }
    mv += Math.abs(dx) + Math.abs(dy); if (mv > 4) { cv.classList.add('g'); if (!cv.hasPointerCapture(e.pointerId)) cv.setPointerCapture(e.pointerId); x += dx; y += dy; ap(); }
  };
  const end = e => { pt.delete(e.pointerId); pd = 0; cv.classList.remove('g'); }; cv.onpointercancel = end;
  cv.onpointerup = e => { const c = mv <= 4 && pt.size === 1; end(e); if (!c || e.button) return; const b = e.target.closest('.b.n'); if (b && o.pick) o.pick(b.dataset.n, e); };
  const own = b => (b.n || b.o_ || '').split('|').filter(Boolean), hit = (s, A) => (s || '').split('|').some(n => A.has(n));
  const box = L => { if (!L.length) return false; const a = Math.min(...L.map(b => b.x)), b = Math.min(...L.map(b => b.y)), c = Math.max(...L.map(b => b.x + b.w)), e = Math.max(...L.map(b => b.y + b.h)), r = cv.getBoundingClientRect(), l = $('.slp', cv) ? 330 : 0, H = r.height - note(); z = Math.max(.05, Math.min((r.width - l - 90) / (c - a), (H - 90) / (e - b), 2)); x = l + (r.width - l) / 2 - (a + c) / 2 * z; y = H / 2 - (b + e) / 2 * z; ap(); return true; };
  return {
    st, fit, set,
    show(b, cover = 0) { const r = cv.getBoundingClientRect(), w = Math.max(320, r.width - cover); z = Math.max(z, .7); x = w / 2 - (b.offsetLeft + b.offsetWidth / 2) * z; y = r.height / 2 - (b.offsetTop + b.offsetHeight / 2) * z; ap(); },
    zoomto: A => box(d.b.filter(b => b.n && own(b).some(n => A.has(n)))), zoomlive: () => box(d.b.filter(b => b.n && !b.o)),
    /* A: tập node được chọn, null là bỏ; nb: kèm node nối trực tiếp */
    spot(A, nb) {
      const B = $$(':scope > .b', st), I = $$('.ic', st), P = $$('polyline.e', st), T = $$('.el', st);
      if (!A) { [...B, ...I, ...P, ...T].forEach(e => e.classList.remove('o', 'pkd')); return; }
      const K = new Set(A), live = d.e.map(e => { const a = hit(e.a, A), b = hit(e.b, A), ok = nb ? a || b : a && b; if (ok && nb) `${e.a}|${e.b}`.split('|').forEach(n => K.add(n)); return ok; });
      B.forEach((e, i) => { const w = own(d.b[i]); e.classList.toggle('o', !w.some(n => K.has(n)) && !(d.b[i].y < 60 && d.b[i].s.startsWith('text'))); e.classList.toggle('pkd', !!d.b[i].n && w.some(n => A.has(n))); });
      I.forEach((e, i) => e.classList.toggle('o', !hit(d.i[i].n, K))); P.forEach((e, i) => e.classList.toggle('o', !live[i])); T.forEach(e => e.classList.toggle('o', !live[e.dataset.e]));
    }
  };
}
/* gửi POST rồi lưu file trả về */
async function dl(u, body, name) {
  const r = await fetch(u, { method: 'POST', headers: { 'x-nettopo': '1', 'content-type': 'application/json' }, body: JSON.stringify(body) }); if (!r.ok) throw Error((await r.json().catch(() => ({}))).detail || 'Lỗi ' + r.status);
  const a = document.createElement('a'), x = URL.createObjectURL(await r.blob()); a.href = x; a.download = name; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(x), 20000);
}
/* sơ đồ riêng, chữ to, chỉ gồm các node được chọn */
async function bigView(q) {
  const s = await api(P('sub'), { json: q }), D = document.createElement('dialog'); D.className = 'full';
  D.innerHTML = `<div class="tp"><div class="bar"><h2>Sơ đồ các node được chọn</h2><span class="sp"></span><button class="btn" data-d="drawio">${ico('dl')}Drawio</button><button class="btn" data-d="pdf">${ico('dl')}PDF</button><button class="btn" id="bx_">${ico('x')}Đóng</button></div><div class="cv"></div><div class="ft"><span>Kéo để di chuyển, cuộn để phóng to</span><span class="sp"></span>${ZM}</div></div>`;
  document.body.append(D); D.onclose = () => D.remove(); D.showModal(); canvas($('.cv', D), s, { bar: $('.zm', D) }); $('#bx_', D).onclick = () => D.close();
  $$('[data-d]', D).forEach(b => b.onclick = guard(() => dl(P('sub.' + b.dataset.d), q, 'topology-chon-node.' + b.dataset.d)));
}

/* ---------- Flow traffic */
/* bảng ghi các hop trên khung vẽ: mỗi flow một dòng A → B → C. Bản PDF: hopnote trong pdf.py */
function hopnote(cv, L, st) {
  let N = $('.hn', cv); if (!L.length) { N?.remove(); return; } if (!N) { N = document.createElement('div'); N.className = 'hn'; cv.append(N); }
  N.innerHTML = `<button class="hnb" aria-expanded="${!st.hide}">Traffic chiều đi<span>${st.hide ? 'Hiện' : 'Ẩn'}</span></button>${st.hide ? '' : L.map(f => `<div class="hnr" style="--c:${E(f.color)}"><p>${f.stages.map(s => `<span${s.auto ? ' class="au" title="Tự thêm: thiết bị nằm giữa hai chặng"' : ''}>${E(s.names.length ? s.names.map(x => x.s).join(' / ') : s.text)}</span>`).join('<i> → </i>')}</p></div>`).join('')}`;
  $('.hnb', N).onclick = () => { st.hide = !st.hide; hopnote(cv, L, st); };
}
const FC = ['#16953F', '#E30613', '#7B2CBF', '#E8720C', '#8A6D00', '#C2185B'];
async function vFlow(M, h, gone) {
  const [ic, L0] = await Promise.all([api(P('icons')), api(P('flows'))]); if (gone()) return; S.ic = ic; let saved = L0;
  if (S.flow?.pid !== S.pid) S.flow = { pid: S.pid, text: '', color: FC[0], view: 'over', on: new Set(), id: 0, name: '' }; const F = S.flow;
  M.innerHTML = `<div class="fw">${hdl('nofp')}<aside class="fp"><h2>Flow traffic</h2><label for="ft_">Traffic đi qua các node hoặc IP</label><textarea id="ft_" rows="9" spellcheck="false" placeholder="Mỗi dòng một chặng, theo thứ tự. Ví dụ:&#10;10.0.2.15&#10;LEAF_03&#10;SPINE_01&#10;SERVICE_01&#10;FW.PRI.01"></textarea>
  <p class="mut" style="margin:6px 0 12px">Bấm node trên sơ đồ để thêm vào cuối. Dán được cả kết quả traceroute.</p>
  <div class="row"><button class="btn" id="frv" title="Đảo thứ tự các chặng">Đảo chiều</button><button class="btn" id="fcl">Xóa hết</button><span class="sp"></span><div class="cls" role="radiogroup" aria-label="Màu flow">${FC.map(c => `<button role="radio" data-c="${c}" style="background:${c}" aria-label="Màu ${c}"></button>`).join('')}</div></div>
  <div id="fo_" aria-live="polite"></div>${can() ? '<form id="fs_" class="row" style="flex-wrap:nowrap;margin-top:14px"><input id="fn_" placeholder="Tên flow để lưu" aria-label="Tên flow" maxlength="100" style="flex:1;min-width:0"><button class="btn">Lưu</button></form>' : ''}
  <h3 style="margin-top:22px">Flow đã lưu</h3><div id="fl_"></div></aside>
  <div class="tp"><div class="bar"><div class="sg"><button data-w="over">Trên topo tổng thể</button><button data-w="sub">Chỉ đường đi</button></div><span class="sp"></span><button class="btn" id="fz">${ico('fit')}<span>Zoom tới flow</span></button>${WD}<button class="btn" id="fpdf">${ico('dl')}<span>PDF</span></button></div><div class="cv pk"></div><div class="ft"><span id="fi_"></span><span class="sp"></span>${ZM}</div></div></div>`;
  setBars({}); const T = $('#ft_'), cv = $('.cv', M); let C, tm, n = 0; T.value = F.text; if ($('#fn_')) $('#fn_').value = F.name;
  const body = () => ({ v: S.v, view: F.view, flows: [...(F.text.trim() ? [{ text: F.text, color: F.color }] : []), ...saved.filter(f => F.on.has(f.id) && f.id !== F.id).map(f => ({ text: f.text, color: f.color }))] });
  const add = nm => { const g = nm.split('|'); F.text = (F.text.trimEnd() ? F.text.trimEnd() + '\n' : '') + g.join(' / '); T.value = F.text; T.scrollTop = 1e6; draw(); };
  async function draw(first) {
    const q = ++n, b = body(), O = $('#fo_'), has = b.flows.length; if (!has && b.view === 'sub') b.view = 'over';
    $$('.sg [data-w]', M).forEach(x => { x.classList.toggle('on', x.dataset.w === b.view); x.disabled = x.dataset.w === 'sub' && !has; }); $$('.cls button').forEach(x => x.setAttribute('aria-checked', x.dataset.c === F.color)); $('#fz').disabled = $('#fpdf').disabled = !has;
    let r; try { r = await api(P('flow'), { json: b }); } catch (e) { if (q === n && !gone()) O.innerHTML = `<div class="note">${ico('warn')}<div>${E(e.message)}</div></div>`; if (!C && !gone()) { r = await api(P('flow'), { json: { v: S.v, flows: [] } }); C = canvas(cv, r.scene, { bar: $('.zm', M), pick: add }); } return; }
    if (q !== n || gone()) return; const vw = b.view + has;
    if (!C) C = canvas(cv, r.scene, { bar: $('.zm', M), pick: add }); else C.set(r.scene);
    hopnote(cv, r.flows.map((f, i) => ({ ...b.flows[i], stages: f.stages })), F);
    S.fit = C.fit; if (b.view === 'sub' || C.vw !== vw) C.fit(); C.vw = vw; if (first && has) C.zoomlive();
    $('#fi_').textContent = has ? `${has} flow trên phiên bản ${r.no}` : `Phiên bản ${r.no}`;
    const f = F.text.trim() ? r.flows[0] : null;
    O.innerHTML = f ? `<ol class="hop" style="--c:${F.color}">${f.stages.map((s, i) => `<li class="${s.auto ? 'au' : ''}"><i>${i + 1}</i><div><b>${s.names.length ? s.names.map(x => E(x.s)).join(', ') : E(s.text)}</b>${s.det.map(x => `<small>${E(x)}</small>`).join('')}${f.segs[i]?.length ? `<small>${[...new Set(f.segs[i].slice(0, 4).map(z => [z.ap, z.bp].filter(x => x && !/^([0-9a-f]{4}\.){2}/.test(x)).map(E).join(' → ')).filter(Boolean))].join('; ')}${f.segs[i].length > 4 ? ` và ${f.segs[i].length - 4} link nữa` : ''}</small>` : ''}</div></li>`).join('')}</ol>${f.warn.map(w => `<div class="note">${ico('warn')}<div>${E(w)}</div></div>`).join('')}` : '';
  }
  const list = () => { $('#fl_').innerHTML = saved.map(f => `<div class="fr"><label class="ck"><input type="checkbox" data-on="${f.id}" ${F.on.has(f.id) ? 'checked' : ''}><span class="dot" style="background:${E(f.color)}"></span><span>${E(f.name)}</span></label>${can() ? `<button class="ib" data-ed="${f.id}" title="Sửa" aria-label="Sửa ${E(f.name)}">${ico('pen')}</button><button class="ib" data-rm="${f.id}" title="Xóa" aria-label="Xóa ${E(f.name)}">${ico('x')}</button>` : ''}</div>`).join('') || '<p class="mut" style="margin:0">Chưa có flow nào. Đặt tên rồi bấm Lưu để dùng lại hoặc xem nhiều flow cùng lúc.</p>'; };
  T.oninput = () => { F.text = T.value; clearTimeout(tm); tm = setTimeout(draw, 500); };
  $('#frv').onclick = () => { F.text = F.text.split('\n').filter(x => x.trim()).reverse().map(x => x.split(/\s*(?:->|=>|→|>)\s*/).reverse().join(' -> ')).join('\n'); T.value = F.text; draw(); };
  $('#fcl').onclick = () => { Object.assign(F, { text: '', id: 0, name: '' }); T.value = ''; if ($('#fn_')) $('#fn_').value = ''; draw(); T.focus(); };
  $$('.cls button').forEach(b => b.onclick = () => { F.color = b.dataset.c; draw(); }); $$('.sg [data-w]', M).forEach(b => b.onclick = () => { F.view = b.dataset.w; draw(); });
  $('#fz').onclick = () => C?.zoomlive(); $('#fpdf').onclick = guard(async () => { toast('Đang tạo PDF, file sẽ tự tải về'); await dl(P('flow.pdf'), body(), (F.name || 'flow-traffic').replace(/[^\p{L}\d ._-]+/gu, '-') + '.pdf'); });
  if ($('#fs_')) $('#fs_').onsubmit = guard(async e => { e.preventDefault(); F.name = $('#fn_').value.trim(); const r = await api(P('flows'), { json: { id: F.id, name: F.name, color: F.color, text: F.text } }); F.id = r.id; F.on.add(r.id); saved = await api(P('flows')); toast('Đã lưu flow'); list(); });
  $('#fl_').onclick = guard(async e => {
    const on = e.target.closest('[data-on]'), ed = e.target.closest('[data-ed]'), rm = e.target.closest('[data-rm]');
    if (on) { on.checked ? F.on.add(+on.dataset.on) : F.on.delete(+on.dataset.on); if (!on.checked && F.id === +on.dataset.on) { Object.assign(F, { id: 0, name: '', text: '' }); T.value = ''; $('#fn_') && ($('#fn_').value = ''); } draw(); }
    if (ed) { const f = saved.find(f => f.id === +ed.dataset.ed); Object.assign(F, { id: f.id, name: f.name, text: f.text, color: f.color }); F.on.add(f.id); T.value = f.text; $('#fn_').value = f.name; list(); draw(); }
    if (rm) { const f = saved.find(f => f.id === +rm.dataset.rm); if (!await ask(`Xóa flow "${f.name}"?`, '', [['1', 'Xóa flow']])) return; await api(P('flows/' + f.id), { method: 'DELETE' }); F.on.delete(f.id); if (F.id === f.id) F.id = 0; saved = await api(P('flows')); list(); draw(); }
  });
  list(); await draw(true);
}

/* ---------- Topology */
const pname = n => n.replace(/^\d+ (VL |L3 )?/, '');
async function vTopo(M, h, gone) {
  const q = S.v ? '?v=' + S.v : '';
  const [L, ic] = await Promise.all([api(P('pages' + q)), api(P('icons'))]); if (gone()) return; S.ic = ic; S.meta = L;
  const n = Math.min(+h.get('g') || 0, L.pages.length - 1), showChg = h.get('c') !== '0' && L.v.no > 1;
  const d = await api(P(`page/${n}${q}`)); if (gone()) return;
  const G = [['Vật lý', /^\d+ VL/], ['Layer 3', /^\d+ L3/], ['Khác', /^\d+ (?!VL|L3)/]], gn = G.find(g => g[1].test(L.pages[n].name))?.[0];
  const old = $('.pgs').scrollTop; $('.pgs').innerHTML = G.map(([t, re]) => { const x = L.pages.map((p, i) => [p, i]).filter(([p]) => re.test(p.name)); return x.length ? `<h4>${t}<span>${x.length} trang</span></h4>${x.map(([p, i]) => `<a href="#" data-g="${i}" class="${i === n ? 'on' : ''}" ${i === n ? 'aria-current="page"' : ''}>${E(pname(p.name))}</a>`).join('')}` : ''; }).join('');
  $('.pgs').scrollTop = old; $$('.pgs a').forEach(a => a.onclick = e => { e.preventDefault(); go({ g: a.dataset.g, n: '' }); }); $('.pgs .on')?.scrollIntoView({ block: 'nearest' });
  const st0 = L.v.stat, f = x => x.toLocaleString('vi-VN');
  M.innerHTML = `<div class="tp"><div>${L.v.cur ? '' : `<div class="old"><span>Đang xem phiên bản ${L.v.no}, tạo lúc ${dt(L.v.created)}. Đây không phải bản mới nhất.</span><button class="lnk" id="cur">Về bản mới nhất</button></div>`}
  <div class="bar"><button class="ib" id="pv_" aria-label="Trang trước" title="Trang trước" ${n ? '' : 'disabled'}>${ico('l')}</button><button class="ib" id="nx_" aria-label="Trang sau" title="Trang sau" ${n < L.pages.length - 1 ? '' : 'disabled'}>${ico('r')}</button><h2>${gn === 'Khác' ? '' : gn + ': '}${E(pname(L.pages[n].name))}</h2><span class="sp"></span>
  ${L.v.no > 1 ? `<label class="ck"><input type="checkbox" id="hl" ${showChg ? 'checked' : ''}> Đánh dấu thay đổi</label><span class="dv"></span>` : ''}
  <button class="btn" id="sl" title="Chọn một số node để xem rõ, các node khác mờ đi. Có thể giữ Shift rồi bấm node.">${ico('pickn')}<span>Chọn node</span></button>
  <div class="sr">${ico('find')}<input id="q" type="search" placeholder="Tìm tên, IP, MAC, VLAN, VRF" title="Phím tắt: /" aria-label="Tìm theo tên thiết bị, IP, MAC, VLAN, VRF hoặc description"><div class="res" hidden></div></div>
  <a class="btn" href="${P('export.drawio' + q)}" download title="Tải file drawio">${ico('dl')}<span>Drawio</span></a><button class="btn" id="pdf" title="Tải file PDF">${ico('dl')}<span>PDF</span></button>${WD}</div></div>
  <div class="cv"><div class="st"></div></div>
  <div class="ft num"><span><b>Phiên bản ${L.v.no}</b> ${dt(L.v.created)}</span><span class="x"><b>${f(st0.nodes)}</b> node</span><span class="x"><b>${f(st0.links)}</b> link, ${Math.round(st0.lldp / Math.max(1, st0.links) * 100)}% từ LLDP</span><span class="x"><b>${st0.dev}</b> thiết bị có log</span>${st0.down ? `<span class="sv high">${st0.down} link down</span>` : ''}${showChg && Object.keys(L.chg).length ? '<span class="x" title="Màu viền của node có thay đổi">Thay đổi:</span><span class="sv high">Quan trọng</span><span class="sv warn">Đáng chú ý</span><span class="sv info">Thông tin</span>' : ''}<span class="sp"></span>
  ${ZM}</div></div>`;
  setBars({}); $('#cur')?.addEventListener('click', () => go({ v: 0 }));
  $('#pv_').onclick = () => go({ g: n - 1, n: '' }); $('#nx_').onclick = () => go({ g: n + 1, n: '' }); if ($('#hl')) $('#hl').onchange = e => go({ c: e.target.checked ? '' : '0' });
  $('#pdf').onclick = () => savePdf(L);
  const cv = $('.cv'), C = canvas(cv, d, { chg: showChg ? L.chg : {}, bar: $('.zm'), pick: (n, e) => S.sel.on || e.shiftKey || e.metaKey || e.ctrlKey ? toggle(n.split('|')) : pick(n) }); S.fit = C.fit;
  function pick(n, t) { const L = n.split('|'); if (L.length === 1) return open(L[0]); drawer(`<h2 style="font-size:17px;padding-bottom:14px">${E(t || 'Chọn thiết bị')}</h2>`, L.map(q => `<p><button class="lnk" data-n="${E(q)}">${E(q)}</button></p>`).join('')); }
  const focus = nm => { $$('.b.hit').forEach(b => b.classList.remove('hit')); const b = $$('.b.n', C.st).filter(b => b.dataset.n.split('|').includes(nm)); b.forEach(q => q.classList.add('hit')); if (b[0]) C.show(b[0], Math.min(860, cv.clientWidth * .92)); return b.length; };
  const open = guard(async (nm, tab) => { await nodePanel(nm, tab); focus(nm); });
  S.open = open; if (h.get('n')) open(h.get('n'));
  /* chọn node: làm nổi vùng chọn, phần còn lại mờ đi */
  if (S.sel.pid !== S.pid) S.sel = { pid: S.pid, on: false, nb: true, set: new Set() };
  const toggle = L => { const all = L.every(n => S.sel.set.has(n)); L.forEach(n => all ? S.sel.set.delete(n) : S.sel.set.add(n)); S.sel.on = true; mark(); };
  function mark() {
    const Z = S.sel, A = Z.set, on = Z.on && A.size; $('#sl').classList.toggle('p', Z.on); cv.classList.toggle('pk', Z.on); $('.slp', cv)?.remove(); C.spot(on ? A : null, Z.nb); if (!Z.on) return;
    const w = document.createElement('div'); w.className = 'slp'; w.innerHTML = `<div class="row" style="justify-content:space-between;flex-wrap:nowrap"><b>${A.size ? `Đã chọn ${A.size} node` : 'Bấm vào các node cần xem'}</b><button class="ib" id="sx" aria-label="Thoát chọn node" title="Thoát chọn node">${ico('x')}</button></div>
    ${A.size ? `<div class="chs">${[...A].map(n => `<span class="ch">${E(n.replace(/^[A-Z]{3}\d{4}[A-Z]*[._]/, ''))}<button data-x="${E(n)}" aria-label="Bỏ ${E(n)}">×</button></span>`).join('')}</div>` : '<p class="mut" style="margin:4px 0 0">Có thể thêm node bằng ô tìm kiếm, kể cả server không có trên trang này.</p>'}
    <label class="ck" style="margin:10px 0"><input type="checkbox" id="snb" ${Z.nb ? 'checked' : ''}> Kèm node kết nối trực tiếp</label>${A.size ? '<div class="row" style="flex-wrap:nowrap"><button class="btn p" id="sbig">Xem to</button><button class="btn" id="szm">Zoom tới</button><button class="btn" id="scl">Bỏ chọn</button></div>' : ''}`;
    cv.append(w); $('#sx').onclick = () => { Z.on = false; mark(); }; $('#snb').onchange = e => { Z.nb = e.target.checked; mark(); };
    $$('[data-x]', w).forEach(b => b.onclick = () => { A.delete(b.dataset.x); mark(); }); if (!A.size) return;
    $('#scl').onclick = () => { A.clear(); mark(); }; $('#szm').onclick = () => C.zoomto(A) || toast('Các node này không có trên trang đang xem, bấm "Xem to"');
    $('#sbig').onclick = guard(() => bigView({ nodes: [...A], nb: Z.nb, v: S.v }));
  }
  $('#sl').onclick = () => { S.sel.on = !S.sel.on; mark(); }; mark();
  /* tìm */
  const q_ = $('#q'), rs = $('.res'); let tm;
  q_.oninput = () => { clearTimeout(tm); tm = setTimeout(guard(async () => { if (q_.value.trim().length < 2) return rs.hidden = true; const r = await api(P(`search?s=${encodeURIComponent(q_.value)}&v=${S.v}`)); if (gone()) return; const KT = { dev: 'Thiết bị', ip: 'Địa chỉ IP', mac: 'Địa chỉ MAC', vlan: 'VLAN', vrf: 'VRF', desc: 'Description trên cổng' }; let last; rs.R = r;
    rs.innerHTML = r.map((o, i) => { const h = o.k !== last ? `<h5>${KT[last = o.k]}</h5>` : ''; return `${h}<button data-i="${i}">${E(o.n)}<br><span class="mut">${o.nodes ? `có trên ${o.nodes.length} thiết bị` : E(ic.roles.find(k => k.r === o.t)?.name || o.t)}</span></button>`; }).join('') || '<p class="mut" style="padding:0 12px">Không tìm thấy. Thử một phần tên, ví dụ leaf 03.</p>'; rs.hidden = false; }), 200); };
  rs.onclick = e => { const b = e.target.closest('button'); if (!b) return; const o = rs.R[b.dataset.i]; rs.hidden = true; if (S.sel.on) { toggle(o.nodes || [o.n]); q_.value = ''; rs.innerHTML = ''; } else o.nodes ? pick(o.nodes.join('|'), o.n) : open(o.n); };
  q_.onkeydown = e => { const L = $$('button', rs); if (e.key === 'Enter') { e.preventDefault(); L[0]?.click(); } else if (e.key === 'ArrowDown') { e.preventDefault(); L[0]?.focus(); } else if (e.key === 'Escape') { rs.hidden = true; q_.blur(); } };
  rs.onkeydown = e => { const L = $$('button', rs), i = L.indexOf(document.activeElement); if (e.key === 'ArrowDown') { e.preventDefault(); L[i + 1]?.focus(); } else if (e.key === 'ArrowUp') { e.preventDefault(); (L[i - 1] || q_).focus(); } else if (e.key === 'Escape') { rs.hidden = true; } };
  $('.sr').addEventListener('focusout', () => setTimeout(() => { if (!$('.sr')?.contains(document.activeElement)) rs.hidden = true; }, 200)); q_.onfocus = () => { if (rs.innerHTML && q_.value) rs.hidden = false; };
}
function drawer(head, body) {
  $('.dw')?.remove(); const w = document.createElement('aside'); w.className = 'dw'; w.innerHTML = `<header>${head}<button class="ib" id="cl" aria-label="Đóng" title="Đóng (Esc)" style="position:absolute;right:14px;top:14px">${ico('x')}</button></header><div class="bd">${body}</div>`;
  ($('.cv') || $('main')).append(w); $('#cl', w).onclick = () => { w.remove(); $$('.b.hit').forEach(b => b.classList.remove('hit')); };
  w.addEventListener('click', e => { const b = e.target.closest('[data-n]'); if (b && S.open) S.open(b.dataset.n); }); return w;
}
async function nodePanel(nm, tab = 'link') {
  const d = await api(P(`node?name=${encodeURIComponent(nm)}&v=${S.v}`));
  const c = n => `<i>${n}</i>`, T = [['link', 'Đấu nối' + c(d.links.length)], d.log && ['l3', 'Layer 3'], d.log && ['vrf', 'VRF, VLAN'], d.log && ['cfg', 'Cấu hình'], d.parts.length && ['hw', 'Phần cứng'], ['hist', 'Lịch sử' + c(d.hist.length)], d.issues.length && ['iss', 'Cần kiểm tra' + c(d.issues.length)]].filter(Boolean);
  const F = [['Vai trò', E(d.rolename)], d.rack && ['Rack', E(d.rack)], d.inv.model && ['Model', E(d.inv.model)], d.inv.serial && ['Serial', E(d.inv.serial)], d.ver && ['NX-OS / IOS', E(d.ver)], d.asn && ['AS', E(d.asn)], d.pair && [d.vpc?.sure ? `Cặp vPC ${E(d.vpc.dom)}${d.vpc.virt ? ', Fabric Peering' : ''}` : 'Cặp (suy đoán)', `<button class="lnk" data-n="${E(d.pair)}">${E(d.pair)}</button>`], ['Log', d.log ? E(d.taken) || 'không rõ giờ' : 'Chưa có, lấy từ thiết bị đối diện']].filter(Boolean);
  const w = drawer(`<div class="tt"><img alt="" src="${P('icon/' + d.role + '.png?t=' + (S.ic?.t || 0))}"><div style="padding-right:40px"><h2>${E(d.name)}</h2></div></div><dl class="fx">${F.map(([a, b]) => `<div><dt>${a}</dt><dd>${b}</dd></div>`).join('')}</dl><div class="tabs">${T.map(([k, n]) => `<button data-k="${k}">${n}</button>`).join('')}</div>`, '');
  const show = guard(async k => {
    $$('.tabs button', w).forEach(b => b.classList.toggle('on', b.dataset.k === k)); const B = $('.bd', w), nb = n => `<button class="lnk" data-n="${E(n)}">${E(n)}</button>`;
    if (k === 'link') {
      B.innerHTML = `<div class="mini"><div style="position:relative;width:${d.scene.w}px;height:${d.scene.h}px">${scene(d.scene)}</div></div><div class="bx"><table><tr><th>Cổng</th><th>Thiết bị đầu xa</th><th>Cổng đầu xa</th><th>Po / vPC</th><th>Trạng thái</th><th>Description</th></tr>${d.links.map(l => `<tr><td class="mono">${E(l.port) || '?'}${l.ip ? `<br>${E(l.ip)}` : ''}</td><td>${nb(l.nbr)}${l.peer ? ' <span class="mut">(peer-link)</span>' : ''}</td><td class="mono">${E(l.nport)}</td><td>${l.po ? 'Po' + E(l.po) : ''}${l.vpc ? ' / vPC ' + E(l.vpc) : ''}</td><td>${l.down ? `<span class="sv high">${E(l.down)}</span>` : l.src === 'lldp' ? '<span class="sv ok">Có LLDP</span>' : '<span class="sv minor">Không có LLDP</span>'}</td><td class="mut">${E(l.desc)}</td></tr>`).join('')}</table></div>`;
    } else if (k === 'l3') B.innerHTML = `<div class="bx"><table><tr><th>Interface</th><th>IP</th><th>VIP</th><th>VRF</th><th>Ghi chú</th></tr>${d.l3.map(l => `<tr><td class="mono">${E(l.i)}</td><td class="mono">${E(l.ip)}</td><td class="mono">${E(l.vip)}</td><td>${E(l.vrf)}</td><td class="mut">${l.any ? 'anycast gateway ' : ''}${E(l.desc)}</td></tr>`).join('')}</table></div>`;
    else if (k === 'vrf') B.innerHTML = `<h3 style="margin-top:0">VRF (${d.vrf.length})</h3><div class="bx"><table><tr><th>VRF</th><th>L3VNI</th><th>Static route</th></tr>${d.vrf.map(v => `<tr><td>${E(v.v)}</td><td class="mono">${E(v.vni)}</td><td class="mono">${v.routes.length ? `<details><summary>${v.routes.length} route</summary>${v.routes.map(E).join('<br>')}</details>` : ''}</td></tr>`).join('')}</table></div><h3>VLAN (${d.vlan.length})</h3><div class="bx"><table><tr><th>VLAN</th><th>Tên</th><th>VNI</th></tr>${d.vlan.map(v => `<tr><td class="mono">${E(v.id)}</td><td>${E(v.name)}</td><td class="mono">${E(v.vni)}</td></tr>`).join('')}</table></div>`;
    else if (k === 'hw') B.innerHTML = `<div class="bx"><table><tr><th>Thành phần</th><th>PID</th><th>Serial</th></tr>${d.parts.map(x => `<tr><td>${E(x[0])}</td><td class="mono">${E(x[1])}</td><td class="mono">${E(x[2])}</td></tr>`).join('')}</table></div>`;
    else if (k === 'cfg') { B.innerHTML = `<div class="row"><input id="fc" placeholder="Lọc dòng cấu hình" aria-label="Lọc"><span class="mut">Mật khẩu, khóa, community đã được che.</span></div><pre class="cfg"></pre>`; const p = $('pre', B), f = () => { const s = $('#fc').value.toLowerCase(); p.textContent = s ? d.cfg.split('\n').filter(l => l.toLowerCase().includes(s)).join('\n') : d.cfg; }; $('#fc').oninput = f; f(); }
    else if (k === 'hist') B.innerHTML = d.hist.length ? `<div class="bx"><table><tr><th>Phiên bản</th><th>Mức</th><th>Thay đổi</th></tr>${d.hist.map(c => `<tr><td>${c.no}<br><span class="mut">${dt(c.created)}</span></td><td><span class="sv ${c.sev}">${SV[c.sev]}</span></td><td>${E(c.text)}</td></tr>`).join('')}</table></div>` : '<p class="mut">Chưa có thay đổi nào từ phiên bản đầu tiên.</p>';
    else B.innerHTML = `<div class="bx">${chgTable(d.issues.map(c => ({ ...c, kind: '' })), false)}</div>`;
  });
  $$('.tabs button', w).forEach(b => b.onclick = () => show(b.dataset.k)); show(tab);
}
async function savePdf(L) {
  const n = Math.min(+new URLSearchParams(location.hash.slice(1)).get('g') || 0, L.pages.length - 1), d = document.createElement('dialog');
  const R = (name, L) => L.map(([v, t, x], i) => `<label class="op"><input type="radio" name="${name}" value="${v}" ${i ? '' : 'checked'}><span>${E(t)}${x ? `<small>${E(x)}</small>` : ''}</span></label>`).join('');
  d.innerHTML = `<form method="dialog"><h3>Tải PDF</h3><fieldset><legend>Trang</legend>${R('g', [[n, 'Trang đang xem', pname(L.pages[n].name)], [-1, `Cả ${L.pages.length} trang`, 'Một file, có mục lục']])}</fieldset><fieldset><legend>Khổ giấy</legend>${R('size', [['', 'Khổ gốc', 'Rõ nhất khi xem và phóng to trên máy'], ['A0', 'A0', 'In khổ lớn'], ['A3', 'A3', 'In thông thường, sơ đồ lớn chữ sẽ nhỏ'], ['A4', 'A4', 'Chỉ hợp với trang nhỏ']])}</fieldset><div class="row"><button class="btn" value="">Hủy</button><button class="btn p" value="1">Tải PDF</button></div></form>`;
  document.body.append(d); d.onclose = () => {
    const f = new FormData($('form', d)), ok = d.returnValue; d.remove(); if (!ok) return;
    const a = document.createElement('a'); a.href = P(`export.pdf?v=${S.v}&g=${f.get('g')}&size=${f.get('size')}`); a.download = ''; document.body.append(a); a.click(); a.remove(); toast('Đang tạo PDF, file sẽ tự tải về');
  };
  d.showModal(); $('.btn.p', d).focus();
}

/* ---------- bảng thay đổi */
function chgTable(L, kind = true) {
  if (!L.length) return '<p class="mut">Không có thay đổi.</p>';
  return `<table><tr><th>Mức</th>${kind ? '<th>Loại</th>' : ''}<th>Nội dung</th></tr>${L.map(c => `<tr data-s="${c.sev}" data-k="${c.kind}"><td><span class="sv ${c.sev}">${SV[c.sev]}</span></td>${kind ? `<td class="nw">${KN[c.kind] || c.kind}</td>` : ''}<td>${c.node ? `<button class="lnk" data-n="${E(c.node)}">${E(c.text)}</button>` : E(c.text)}</td></tr>`).join('')}</table>`;
}
function chgBox(L) {
  const k = [...new Set(L.map(c => c.kind))];
  return `<div class="row" style="margin-bottom:12px"><select class="fs" aria-label="Lọc mức"><option value="">Mọi mức</option>${Object.keys(SV).map(s => { const n = L.filter(c => c.sev === s).length; return n ? `<option value="${s}">${SV[s]} (${n})</option>` : ''; }).join('')}</select><select class="fk" aria-label="Lọc loại"><option value="">Mọi loại</option>${k.map(x => `<option value="${x}">${KN[x]} (${L.filter(c => c.kind === x).length})</option>`).join('')}</select></div>${chgTable(L)}`;
}
function wire(el, vid) {
  const f = () => $$('tr[data-s]', el).forEach(r => r.hidden = ($('.fs', el).value && r.dataset.s !== $('.fs', el).value) || ($('.fk', el).value && r.dataset.k !== $('.fk', el).value));
  $$('.fs,.fk', el).forEach(s => s.onchange = f); $$('[data-n]', el).forEach(b => b.onclick = () => { location.hash = new URLSearchParams({ p: S.pid, t: 'topo', n: b.dataset.n, ...(vid ? { v: vid } : {}) }); });
}
const sumt = s => '<div class="sums">' + (['high', 'warn', 'info', 'minor'].filter(k => s[k]).map(k => `<span class="sv ${k}" >${s[k]} ${SV[k].toLowerCase()}</span>`).join('') || '<span class="mut">Không có thay đổi</span>') + '</div>';

/* ---------- Cập nhật */
async function vUpdate(M, h, gone) {
  const [p, pend] = await Promise.all([api(`/api/p/${S.pid}`), api(P('pending'))]); if (gone()) return;
  const pr = S.projs.find(q => q.id === S.pid); if (pr) { pr.pend = pend.length; badge(); }
  M.innerHTML = `<div class="pad"><div class="hd2"><div><h2>Cập nhật topology</h2><p>Gửi log mới của một hoặc nhiều thiết bị. Thiết bị không có trong lần gửi được giữ nguyên.</p></div></div>
  ${pend.map(q => `<div class="card pd" data-i="${q.id}"><div class="row" style="justify-content:space-between;align-items:flex-start"><div><h3>Thay đổi đang chờ duyệt</h3><div class="meta" style="margin-bottom:8px">${E(q.source)}, ${E(q.user)} gửi lúc ${dt(q.created)}</div>${sumt(q.sum)}</div>${can() ? '<div class="row"><button class="btn d no">Bỏ</button><button class="btn p ok">Áp dụng</button></div>' : ''}</div>${q.reason ? `<div class="note">${ico('warn')}<div>Giữ lại vì ${E(q.reason)}. Kiểm tra xem log có bị thiếu không trước khi áp dụng.</div></div>` : ''}${msgs(q.msgs)}<details ${pend.length === 1 ? 'open' : ''}><summary>Xem ${q.changes.length} thay đổi</summary><div style="margin-top:8px">${chgBox(q.changes)}</div></details></div>`).join('')}
  ${can() ? `<form class="card"><div class="drop">${ico('update')}Kéo thả file .txt, .log hoặc .zip vào đây, hoặc <label class="lnk" tabindex="0">chọn file<input type="file" multiple hidden></label><div class="fl"></div></div>
  <input id="nt" placeholder="Ghi chú, ví dụ: chuyển server rack A07" style="width:100%;margin:14px 0" aria-label="Ghi chú">
  <div style="display:grid;gap:9px;justify-items:start"><label class="ck"><input type="checkbox" id="pv" checked> Xem trước thay đổi rồi mới áp dụng</label><label class="ck"><input type="checkbox" id="fo"> Nhận cả log cũ hơn bản đang dùng</label><label class="ck"><input type="checkbox" id="fu"> Thay toàn bộ dữ liệu (thiết bị không có log sẽ bị bỏ)</label></div>
  <p style="margin:18px 0 0"><button class="btn p" disabled>Kiểm tra và cập nhật</button></p><div class="rs"></div></form>` : ''}
  <p class="mut">Muốn log tự vào hệ thống, cấu hình FTP server, thư mục hoặc API ở <button class="lnk" id="gs">Nguồn log</button>.</p></div>`;
  $('#gs').onclick = () => location.hash = new URLSearchParams({ p: S.pid, t: 'src' });
  $$('.pd', M).forEach(c => { wire(c); const act = a => guard(async () => { if (a === 'reject' && !await ask('Bỏ lần cập nhật này?', 'Topology giữ nguyên bản đang dùng. Muốn áp dụng lại thì phải gửi lại log.', [['1', 'Bỏ cập nhật']])) return; const r = await api(P(`pending/${c.dataset.i}/${a}`), { json: {} }); S.projs = await api('/api/projects'); toast(a === 'approve' ? 'Đã tạo phiên bản mới' : 'Đã bỏ'); a === 'approve' ? go({ t: 'topo', v: 0 }) : route(); }); if ($('.ok', c)) { $('.ok', c).onclick = act('approve'); $('.no', c).onclick = act('reject'); } });
  const F = $('form', M); if (!F) return; let fs = []; const dp = $('.drop', F), set = l => { fs = [...l]; $('.fl', F).textContent = fs.length ? `${fs.length} file: ${fs.slice(0, 6).map(f => f.name).join(', ')}${fs.length > 6 ? '…' : ''}` : ''; $('.btn.p', F).disabled = !fs.length; };
  dp.ondragover = e => { e.preventDefault(); dp.classList.add('on'); }; dp.ondragleave = () => dp.classList.remove('on'); dp.ondrop = e => { e.preventDefault(); dp.classList.remove('on'); set(e.dataTransfer.files); }; $('input[type=file]', F).onchange = e => set(e.target.files);
  F.onsubmit = async e => {
    e.preventDefault(); try { if (!fs.length) return; } catch { return; } if ($('#fu').checked && !await ask('Thay toàn bộ dữ liệu?', `Topology mới chỉ gồm các thiết bị trong ${fs.length} file vừa chọn. Bản hiện tại vẫn còn trong lịch sử.`, [['1', 'Thay toàn bộ']])) return; const b = $('.btn.p', F), R = $('.rs', F); b.disabled = true; b.textContent = 'Đang phân tích…'; const d = new FormData(); fs.forEach(f => d.append('files', f)); d.append('note', $('#nt').value); d.append('preview', $('#pv').checked ? '1' : '0'); d.append('mode', $('#fu').checked ? 'full' : 'merge'); d.append('force', $('#fo').checked ? '1' : '');
    try { const r = await api(P('upload'), { method: 'POST', body: d }); S.projs = await api('/api/projects'); toast(r.text); if (r.result === 'new') return go({ t: 'topo', v: 0 }); if (r.result === 'pending') return route(); R.innerHTML = `<p><b>${E(r.text)}</b></p>${msgs(r.msgs)}`; } catch (x) { R.innerHTML = `<p class="err">${E(x.message)}</p>`; }
    b.disabled = false; b.textContent = 'Kiểm tra và cập nhật';
  };
}
const msgs = m => m && m.length ? `<details><summary>${m.length} lưu ý khi đọc log</summary><ul>${m.map(x => `<li>${E(x)}</li>`).join('')}</ul></details>` : '';

/* ---------- Inventory */
const IV = { g: 'net', s: '', role: '', model: '', ver: '', st: '', by: '', up: 1 };
async function vInv(M, h, gone) {
  const d = await api(P('inventory')); if (gone()) return;
  if (IV.pid !== S.pid) Object.assign(IV, { pid: S.pid, g: 'net', s: '', role: '', model: '', ver: '', st: '', by: '', up: 1 });
  const nn = d.rows.filter(r => r.net).length, old = r => r.taken && Date.now() / 1000 - r.taken > d.stale * 86400, noSn = !d.rows.some(r => r.net && r.serial);
  const G = [['net', 'Thiết bị mạng', nn], ['srv', 'Server, storage', d.rows.length - nn], ['all', 'Tất cả', d.rows.length]];
  const ST = { log: ['Có log', r => r.log], nolog: ['Chưa có log', r => !r.log], old: ['Log quá hạn', old], down: ['Có cổng down', r => r.down], nosn: ['Chưa có serial', r => !r.serial] };
  const COL = [['n', 'Thiết bị'], ['rolename', 'Vai trò'], ['model', 'Model'], ['serial', 'Serial'], ['ver', 'Phiên bản OS'], ['mgmt', 'IP quản lý'], ['loc', 'Vị trí'], ['used', 'Cổng đang nối'], ['pair', 'Cặp vPC'], ['taken', 'Log lấy lúc']];
  M.innerHTML = `<div class="pad iv"><div class="hd2"><div><h2>Inventory thiết bị</h2><p>Tự lập từ log của phiên bản ${d.no}. Phần log không có thì nhập tay bằng nút sửa ở cuối dòng.</p></div><a class="btn" href="${P('export.xlsx')}" download>${ico('dl')}Tải Excel</a></div>
  ${noSn ? `<div class="note">${ico('warn')}<div>Chưa có serial nào vì log chưa có lệnh <b>show inventory</b>. Thêm lệnh này vào log là hệ thống tự điền model, serial và linh kiện.</div></div>` : ''}
  <div class="row" style="margin-bottom:12px"><div class="sg">${G.map(([k, n, c]) => `<button data-g="${k}">${n} (${c})</button>`).join('')}</div></div>
  <div class="row" style="margin-bottom:14px"><div class="sr" style="flex:1 1 240px;max-width:340px">${ico('find')}<input id="is_" type="search" placeholder="Tên, serial, IP, vị trí, ghi chú" aria-label="Tìm trong inventory" value="${E(IV.s)}"></div><select data-f="role" aria-label="Lọc vai trò"></select><select data-f="model" aria-label="Lọc model"></select><select data-f="ver" aria-label="Lọc phiên bản OS"></select><select data-f="st" aria-label="Lọc trạng thái"></select><span class="mut num" id="ic_"></span></div>
  <div class="card t"><div class="scr"><table><thead></thead><tbody></tbody></table></div></div></div>`;
  const NA = { role: 'Mọi vai trò', model: 'Mọi model', ver: 'Mọi phiên bản OS', st: 'Mọi trạng thái' }, val = (r, k) => k === 'role' ? r.rolename : r[k] || '';
  const hit = (r, skip) => (IV.g === 'all' || r.net === (IV.g === 'net')) && ['role', 'model', 'ver'].every(k => k === skip || !IV[k] || (val(r, k) || '-') === IV[k]) && (skip === 'st' || !IV.st || ST[IV.st][1](r)) && (!IV.s || IV.s.toLowerCase().split(/\s+/).every(w => [r.n, r.serial, r.mgmt, r.lo, r.loc, r.model, r.note, r.owner, r.pair].join(' ').toLowerCase().includes(w)));
  const src = (r, k) => k === 'tên' ? '<span class="mut" title="Suy ra từ tên thiết bị, chưa có trong log">theo tên</span>' : k === 'tay' ? '<span class="mut">nhập tay</span>' : '';
  const draw = () => {
    $$('.sg button', M).forEach(b => b.classList.toggle('on', b.dataset.g === IV.g));
    for (const s of $$('select[data-f]', M)) {
      const k = s.dataset.f, c = {}; d.rows.filter(r => hit(r, k)).forEach(r => { if (k === 'st') for (const x in ST) ST[x][1](r) && (c[x] = (c[x] || 0) + 1); else { const v = val(r, k) || '-'; c[v] = (c[v] || 0) + 1; } });
      if (IV[k] && !c[IV[k]]) c[IV[k]] = 0;
      s.innerHTML = `<option value="">${NA[k]}</option>` + (k === 'st' ? Object.keys(ST).filter(x => x in c) : Object.keys(c).sort((a, b) => c[b] - c[a])).map(v => `<option value="${E(v)}" ${IV[k] === v ? 'selected' : ''}>${k === 'st' ? ST[v][0] : v === '-' ? 'Chưa rõ' : E(v)} (${c[v]})</option>`).join('');
    }
    let L = d.rows.filter(r => hit(r)); if (IV.by) L = L.slice().sort((a, b) => IV.up * (typeof a[IV.by] === 'number' ? a[IV.by] - b[IV.by] : !a[IV.by] - !b[IV.by] || String(a[IV.by]).localeCompare(String(b[IV.by]), 'vi', { numeric: true })));
    $('#ic_').textContent = `${L.length} thiết bị`;
    $('thead', M).innerHTML = `<tr>${COL.map(([k, n]) => `<th aria-sort="${IV.by === k ? (IV.up > 0 ? 'ascending' : 'descending') : 'none'}"><button data-s="${k}">${n}${IV.by === k ? (IV.up > 0 ? ' ▲' : ' ▼') : ''}</button></th>`).join('')}<th></th></tr>`;
    $('tbody', M).innerHTML = L.map(r => `<tr><td><button class="lnk" data-n="${E(r.n)}">${E(r.n)}</button>${r.note ? `<div class="mut">${E(r.note)}</div>` : ''}</td><td class="nw">${E(r.rolename)}</td><td>${E(r.model)} ${r.model ? src(r, r.msrc) : ''}</td><td class="mono nw">${E(r.serial) || '<span class="mut" style="font-family:var(--sans)">Chưa có</span>'}</td><td class="nw">${E(r.ver)}</td><td class="mono" ${r.isrc === 'tên' && r.mgmt ? 'title="Suy ra từ tên thiết bị"' : ''}>${E(r.mgmt)}</td><td>${E(r.loc)}</td><td class="num nw">${r.used}${r.total ? ` / ${r.total}` : ''}${r.down ? `<br><span class="sv high">${r.down} down</span>` : ''}</td><td>${r.pair ? `<button class="lnk" data-n="${E(r.pair)}" title="${E(r.pair)}">${E(r.pairs)}</button>` : ''}</td><td class="num nw">${r.log ? `<span class="${old(r) ? 'sv warn' : ''}">${dt(r.taken)}</span>` : '<span class="mut">Chưa có log</span>'}</td><td>${can() ? `<button class="ib" data-e="${E(r.n)}" aria-label="Sửa thông tin ${E(r.n)}" title="Sửa thông tin">${ico('pen')}</button>` : ''}</td></tr>`).join('') || `<tr><td colspan="11" class="mut">Không có thiết bị nào khớp bộ lọc.</td></tr>`;
  };
  draw();
  $$('.sg button', M).forEach(b => b.onclick = () => { Object.assign(IV, { g: b.dataset.g, role: '', model: '', ver: '', st: '' }); draw(); });
  $$('select[data-f]', M).forEach(s => s.onchange = () => { IV[s.dataset.f] = s.value; draw(); }); $('#is_').oninput = e => { IV.s = e.target.value.trim(); draw(); };
  $('.scr', M).onclick = e => {
    const s = e.target.closest('[data-s]'), n = e.target.closest('[data-n]'), p = e.target.closest('[data-e]');
    if (s) { const k = s.dataset.s; if (IV.by !== k) { IV.by = k; IV.up = 1; } else if (IV.up > 0) IV.up = -1; else IV.by = ''; draw(); }
    if (n) location.hash = new URLSearchParams({ p: S.pid, t: 'topo', n: n.dataset.n }); if (p) edit(d.rows.find(r => r.n === p.dataset.e));
  };
  function edit(r) {
    const D = document.createElement('dialog'), F = d.fields; D.innerHTML = `<form method="dialog"><h3 style="overflow-wrap:anywhere">${E(r.n)}</h3>${Object.keys(F).map(k => { const lock = k === 'serial' && r.ssrc === 'log'; return `<label class="fd">${F[k]}<input name="${k}" type="${k === 'expire' ? 'date' : 'text'}" maxlength="500" value="${E(lock ? r.serial : r.man[k])}" ${lock ? 'disabled' : ''} placeholder="${E(lock ? '' : k === 'model' ? r.model : k === 'loc' ? r.loc : '')}">${lock ? '<small class="mut">Lấy từ log, không sửa tay</small>' : ''}</label>`; }).join('')}<div class="row"><button class="btn" value="" formnovalidate>Hủy</button><button class="btn p" value="1">Lưu</button></div></form>`;
    document.body.append(D); $$('input', D).forEach(i => i.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); $('.btn.p', D).click(); } });
    D.onclose = guard(async () => { const o = Object.fromEntries(new FormData($('form', D))), ok = D.returnValue; D.remove(); if (!ok) return; await api(P('inventory'), { method: 'PUT', json: { n: r.n, data: { ...r.man, ...o } } }); const x = await api(P('inventory')); d.rows = x.rows; if (gone()) return; toast('Đã lưu'); draw(); });
    D.showModal();
  }
}

/* ---------- Nguồn log */
const sz = n => n > 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' KB';
const inMin = t => { const m = Math.round((t - Date.now() / 1000) / 60); return m < 1 ? 'ngay bây giờ' : m < 60 ? `sau ${m} phút` : m < 1440 ? `sau ${Math.round(m / 60)} giờ` : dt(t); };
async function vSrc(M, h, gone) {
  const [p, d] = await Promise.all([api(`/api/p/${S.pid}`), api(P('ftp'))]); if (gone()) return;
  const pr = S.projs.find(q => q.id === S.pid); if (pr) { pr.alert = d.alert; badge(); }
  const c = d.cfg, FS = { new: ['info', 'Thiết bị mới'], changed: ['warn', 'Có thay đổi'], same: ['ok', 'Không đổi'], older: ['minor', 'Cũ hơn bản đang dùng'], unread: ['minor', 'Không phải log'], big: ['minor', 'Quá 50 MB'] };
  const RT = { new: ['info', 'Có phiên bản mới'], pending: ['warn', 'Chờ duyệt'], same: ['ok', 'Không thay đổi'], error: ['high', 'Lỗi'], warn: ['warn', 'Cần xem lại'] };
  const sec = (t, x, b) => `<section class="sec"><div><h3>${t}</h3><p>${x}</p></div><div>${b}</div></section>`;
  const st = d.running ? ['info', 'Đang kiểm tra'] : !d.saved ? ['minor', 'Chưa cấu hình'] : !c.on ? ['minor', 'Đang tắt lịch'] : d.alert ? ['high', 'Cần xử lý'] : d.last ? ['ok', 'Hoạt động tốt'] : ['info', 'Chờ lượt đầu'];
  M.innerHTML = `<div class="pad"><div class="hd2"><div><h2>Nguồn log</h2><p>Hệ thống tự kiểm tra FTP theo lịch, chỉ tải file mới hoặc đã đổi, rồi so nội dung với topology đang dùng.</p></div>${can() && d.saved ? `<div class="row"><button class="btn" id="ra" ${d.running ? 'disabled' : ''}>Đọc lại tất cả</button><button class="btn p" id="rn_" ${d.running ? 'disabled' : ''}>${d.running ? 'Đang kiểm tra…' : 'Kiểm tra ngay'}</button></div>` : ''}</div>
  ${d.alert ? `<div class="note">${ico('warn')}<div>${E(d.alert)}</div></div>` : ''}
  <div class="card"><dl class="fx" style="margin:0;gap:12px 44px"><div><dt>Trạng thái FTP</dt><dd><span class="sv ${st[0]}">${st[1]}</span></dd></div><div><dt>Kiểm tra gần nhất</dt><dd>${dt(d.last) || 'Chưa có'}</dd></div><div><dt>Lượt tiếp theo</dt><dd>${c.on && d.nxt ? inMin(d.nxt) : 'Không có'}</dd></div><div><dt>File mới nhất trên FTP</dt><dd>${dt(d.newest) || 'Chưa có'}</dd></div><div><dt>File đang theo dõi</dt><dd>${d.nfiles}</dd></div></dl></div>
  ${d.saved ? `<div class="tabs" style="margin:22px 0 16px;border-bottom:1px solid var(--line)"><button data-k="r">Các lượt kiểm tra</button><button data-k="f">File trên FTP<i>${d.nfiles}</i></button></div><div class="card t"><div class="scr" style="max-height:380px;min-height:0"></div></div>` : ''}
  ${adm() ? sec('FTP server', 'Nên dùng tài khoản chỉ có quyền đọc. Hệ thống không ghi hay xóa gì trên FTP. Mật khẩu được mã hóa khi lưu và không hiện lại.', `<form class="card g2" id="ff" autocomplete="off">
    <label class="ck w"><input type="checkbox" name="on" ${c.on || !d.saved ? 'checked' : ''}> Tự kiểm tra theo lịch</label>
    <label>Giao thức<select name="proto"><option value="ftp">FTP</option><option value="ftps" ${c.proto === 'ftps' ? 'selected' : ''}>FTPS (FTP có TLS)</option></select></label><label>Cổng<input name="port" type="number" min="1" max="65535" value="${c.port}"></label>
    <label class="w">Địa chỉ server<input name="host" value="${E(c.host)}" placeholder="Ví dụ: 192.0.2.20" required></label>
    <label>Tài khoản<input name="user" value="${E(c.user)}" autocomplete="off"></label><label>Mật khẩu<input name="pw" type="password" autocomplete="new-password" placeholder="${d.haspw ? 'Đã lưu, để trống nếu không đổi' : ''}"></label>
    <label>Thư mục chứa log<input name="path" value="${E(c.path)}"></label><label>Mẫu tên file<input name="pattern" value="${E(c.pattern)}"></label>
    <label class="ck"><input type="checkbox" name="recursive" ${c.recursive ? 'checked' : ''}> Đọc cả thư mục con</label><label class="ck"><input type="checkbox" name="pasv" ${c.pasv ? 'checked' : ''}> Chế độ passive</label>
    <label class="ck w" id="vf"><input type="checkbox" name="verify" ${c.verify ? 'checked' : ''}> Kiểm tra chứng chỉ TLS</label><hr class="w">
    <label>Lịch kiểm tra<select name="sched"><option value="every">Lặp lại sau mỗi khoảng</option><option value="daily" ${c.sched === 'daily' ? 'selected' : ''}>Giờ cố định mỗi ngày</option></select></label>
    <label id="ev">Khoảng lặp<select name="every">${[[5, '5 phút'], [15, '15 phút'], [30, '30 phút'], [60, '1 giờ'], [180, '3 giờ'], [360, '6 giờ'], [720, '12 giờ'], [1440, '1 ngày']].map(([v, n]) => `<option value="${v}" ${v === c.every ? 'selected' : ''}>${n}</option>`).join('')}</select></label><label id="tm">Giờ kiểm tra, cách nhau dấu phẩy<input name="times" value="${E(c.times)}" placeholder="02:00, 14:00"></label>
    <label>Cảnh báo khi không có file mới quá (giờ, 0 là tắt)<input name="silent_h" type="number" min="0" value="${c.silent_h}"></label><label>Chỉ đọc file trong (ngày gần đây, 0 là tất cả)<input name="max_days" type="number" min="0" value="${c.max_days}"></label>
    <div class="w row"><button class="btn p">Lưu và áp dụng</button><button type="button" class="btn" id="tf">Thử kết nối</button></div><div class="w" id="fr" role="status"></div></form>`) : ''}
  ${sec('Cách khác', 'Dùng khi tool lấy log chạy ngay trên server này hoặc gọi được API.', `<div class="card">Thả file log vào thư mục này trên server, hệ thống quét mỗi ${p.poll} giây${code(p.inbox)}Đẩy qua API, token tạo ở Cài đặt${code(`curl -H "Authorization: Bearer TOKEN" -F "files=@LEAF_01.txt" -F "files=@LEAF_02.txt" ${location.origin}/api/push/${S.pid}`)}</div>`)}</div>`;
  const show = k => {
    $$('.tabs button', M).forEach(b => b.classList.toggle('on', b.dataset.k === k));
    $('.scr', M).innerHTML = k === 'r' ? (d.runs.length ? `<table><tr><th>Thời gian</th><th>Chạy bởi</th><th>File</th><th>Mới</th><th>Đổi</th><th>Đã xóa</th><th>Kết quả</th><th>Chi tiết</th></tr>${d.runs.map(x => `<tr><td class="num nw">${dt(x.created)}</td><td>${E(x.user)}</td><td class="num">${x.total}</td><td class="num">${x.new}</td><td class="num">${x.chg}</td><td class="num">${x.gone}</td><td><span class="sv ${RT[x.state][0]}">${RT[x.state][1]}</span></td><td>${E(x.text)}${x.detail.files?.length ? `<details><summary>File mới hoặc đổi</summary><ul>${x.detail.files.map(f => `<li>${E(f)}</li>`).join('')}</ul></details>` : ''}${msgs(x.detail.msgs)}</td></tr>`).join('')}</table>` : '<p class="mut" style="padding:0 16px">Chưa có lượt kiểm tra nào.</p>')
      : (d.files.length ? `<table><tr><th>File</th><th>Dung lượng</th><th>Sửa lúc</th><th>Thiết bị</th><th>Lần đọc gần nhất</th><th>Nội dung</th></tr>${d.files.map(f => `<tr><td style="overflow-wrap:anywhere">${E(f.path)}</td><td class="num nw">${sz(f.size)}</td><td class="num nw">${dt(f.mtime)}</td><td>${f.host ? `<button class="lnk" data-n="${E(f.host)}">${E(f.host)}</button>` : ''}</td><td class="num nw">${dt(f.got)}</td><td><span class="sv ${(FS[f.state] || FS.same)[0]}">${(FS[f.state] || FS.same)[1]}</span></td></tr>`).join('')}</table>` : '<p class="mut" style="padding:0 16px">Chưa đọc file nào.</p>'); wire2(M);
  };
  if ($('.scr', M)) { $$('.tabs button', M).forEach(b => b.onclick = () => show(b.dataset.k)); show('r'); }
  const go_ = all => guard(async () => { if (all && !await ask('Đọc lại tất cả file?', 'Hệ thống tải lại mọi file trên FTP và so lại nội dung. Dùng khi đã bỏ một lần chờ duyệt hoặc vừa đổi quy tắc tên.', [['1', 'Đọc lại']])) return; await api(P('ftp/run'), { json: { all } }); route(); });
  if ($('#rn_')) { $('#rn_').onclick = go_(false); $('#ra').onclick = go_(true); }
  if (d.running) { const k = async () => { if (gone()) return; const x = await api(P('ftp')).catch(() => null); if (gone()) return; if (!x || x.running) return setTimeout(k, 1200); S.projs = await api('/api/projects'); toast(x.runs[0]?.text || 'Đã kiểm tra xong'); route(); }; setTimeout(k, 900); }
  const F = $('#ff'); if (!F) return;
  const sy = () => { const e = F.sched.value === 'every'; $('#ev').hidden = !e; $('#tm').hidden = e; $('#vf').hidden = F.proto.value !== 'ftps'; }; F.sched.onchange = F.proto.onchange = sy; sy();
  const val = () => { const o = {}; for (const e of F.elements) if (e.name) o[e.name] = e.type === 'checkbox' ? e.checked : e.value; return o; };
  $('#tf').onclick = async () => { if (!F.reportValidity()) return; const R = $('#fr'), b = $('#tf'); b.disabled = true; R.innerHTML = '<span class="mut">Đang kết nối…</span>'; try { const x = await api(P('ftp/test'), { json: val() }); R.innerHTML = `<span class="sv ${x.n ? 'ok' : 'warn'}">${x.n ? `Kết nối được, thấy ${x.n} file khớp mẫu tên` : 'Kết nối được nhưng không có file nào khớp mẫu tên'}</span>${x.n ? `<ul>${x.files.map(f => `<li>${E(f.path)} <span class="mut">${sz(f.size)}, ${dt(f.mtime)}</span></li>`).join('')}</ul>` : ''}`; } catch (e) { R.innerHTML = `<span class="sv high" style="white-space:normal">${E(e.message)}</span>`; } b.disabled = false; };
  F.onsubmit = guard(async e => { e.preventDefault(); await api(P('ftp'), { method: 'PUT', json: val() }); toast('Đã lưu'); setTimeout(() => { if (!gone()) route(); }, 1500); });
}

/* ---------- Lịch sử */
async function vHist(M, h, gone) {
  const V = await api(P('versions')); if (gone()) return; if (!V.length) throw Error('Chưa có phiên bản nào.');
  M.innerHTML = `<div class="pad"><div class="hd2"><div><h2>Lịch sử thay đổi</h2><p>Mỗi lần log có nội dung mới, hệ thống tạo một phiên bản.</p></div>${V.length > 1 ? `<div class="row">So sánh bản <select id="a" aria-label="Phiên bản gốc">${V.map((v, i) => `<option value="${v.id}" ${i === 1 ? 'selected' : ''}>${v.no}</option>`).join('')}</select> với <select id="b" aria-label="Phiên bản so sánh">${V.map(v => `<option value="${v.id}">${v.no}</option>`).join('')}</select><button class="btn" id="cp">So sánh</button></div>` : ''}</div><div id="cr"></div>
  <div class="vs">${V.map(v => `<div class="card vr ${v.cur ? 'cur' : ''}" data-v="${v.id}"><div class="no">${v.no}</div><div class="row" style="justify-content:space-between;align-items:flex-start"><div><h3>${E(v.note) || E(v.source)}${v.cur ? ' <span class="sv ok" style="margin-left:10px;font-size:13px">Đang dùng</span>' : ''}</h3><div class="meta">${dt(v.created)}, ${E(v.user)}${v.note ? ', ' + E(v.source.toLowerCase()) : ''}</div><div style="margin-top:8px">${v.no === 1 ? `${v.stat.dev} thiết bị có log, ${v.stat.links.toLocaleString('vi-VN')} link` : sumt(v.sum)}</div></div><div class="row">${v.no > 1 ? '<button class="btn dt">Chi tiết</button>' : ''}<button class="btn vw">Xem topology</button>${can() && !v.cur ? '<button class="btn rt">Khôi phục</button>' : ''}</div></div><div class="ct"></div></div>`).join('')}</div></div>`;
  const cfgBtn = (el, a, b) => { const hs = [...new Set($$('tr[data-k] [data-n]', el).map(x => x.dataset.n))]; if (!hs.length) return; const w = document.createElement('div'); w.className = 'row'; w.style.margin = '10px 0'; w.innerHTML = `Khác biệt running-config của <select aria-label="Thiết bị">${hs.map(x => `<option>${E(x)}</option>`).join('')}</select><button class="btn">Xem</button>`; const p = document.createElement('pre'); el.append(w, p); $('button', w).onclick = guard(async () => { const L = await api(P(`cfgdiff?host=${encodeURIComponent($('select', w).value)}&a=${a}&b=${b}`)); p.innerHTML = L.length ? L.map(l => `<span class="${l[0] === '+' ? 'ad' : l[0] === '-' ? 'de' : l[0] === '@' ? 'hd' : ''}">${E(l)}</span>${/^[-+@]/.test(l) ? '' : '\n'}`).join('') : 'Không có khác biệt'; }); };
  if ($('#cp')) $('#cp').onclick = guard(async () => { const a = $('#a').value, b = $('#b').value, L = await api(P(`compare?a=${a}&b=${b}`)); $('#cr').innerHTML = `<div class="card">${chgBox(L)}</div>`; wire($('#cr'), b); cfgBtn($('#cr .card'), a, b); });
  $$('.vr', M).forEach((c, i) => {
    const id = c.dataset.v; $('.vw', c).onclick = () => { location.hash = new URLSearchParams({ p: S.pid, t: 'topo', ...(V[i].cur ? {} : { v: id }) }); };
    if ($('.dt', c)) $('.dt', c).onclick = guard(async () => { const t = $('.ct', c); if (t.innerHTML) return t.innerHTML = ''; t.innerHTML = chgBox(await api(P(`versions/${id}/changes`))); wire(t, V[i].cur ? 0 : id); if (V[i + 1]) cfgBtn(t, V[i + 1].id, id); });
    if ($('.rt', c)) $('.rt', c).onclick = guard(async () => { if (!await ask(`Khôi phục phiên bản ${V[i].no}?`, 'Hệ thống tạo một phiên bản mới từ dữ liệu này. Lịch sử được giữ nguyên.', [['1', 'Khôi phục']])) return; await api(P('restore/' + id), { method: 'POST' }); S.projs = await api('/api/projects'); toast('Đã khôi phục'); route(); });
  });
}

/* ---------- Kiểm tra */
async function vCheck(M, h, gone) {
  const d = await api(P('status')); if (gone()) return;
  const RS = { same: ['ok', 'Không thay đổi'], new: ['info', 'Tạo phiên bản'], pending: ['warn', 'Chờ duyệt'], approved: ['info', 'Đã duyệt, phiên bản'], rejected: ['minor', 'Đã bỏ'], error: ['high', 'Không đọc được log'] }, st = d.devices.filter(x => x.stale).length;
  const nl = d.nolog || [], nb = n => `<button class="lnk" data-n="${E(n)}">${E(n)}</button>`;
  const V = {
    iss: ['Bất thường', d.issues.length, 'Các điểm không khớp giữa cấu hình, description và LLDP. Bấm vào dòng để mở thiết bị.', () => chgTable(d.issues, false)],
    age: ['Tuổi log', d.devices.length, st ? `${st} thiết bị có log quá hạn, topology của các thiết bị này có thể không còn đúng.` : 'Tất cả log còn trong hạn.', () => `<table><tr><th>Thiết bị</th><th>Log lấy lúc</th><th>Tuổi log</th><th>Kiểm tra gần nhất</th><th>Hàng xóm LLDP</th></tr>${d.devices.map(x => `<tr><td>${nb(x.n)}</td><td class="num">${dt(x.t)}</td><td><span class="sv ${x.stale ? 'warn' : 'ok'}">${ago(x.t)}</span></td><td class="num">${dt(x.checked)}</td><td class="num">${x.lldp}</td></tr>`).join('')}</table>`],
    no: ['Chưa có log', nl.length, 'Thiết bị trong fabric chỉ thấy qua LLDP hoặc description của thiết bị khác. Nạp thêm log để có đủ thông tin.', () => nl.length ? `<table><tr><th>Thiết bị</th></tr>${nl.map(n => `<tr><td>${nb(n)}</td></tr>`).join('')}</table>` : '<p class="mut" style="padding:0 16px">Mọi thiết bị trong fabric đều có log.</p>'],
    log: ['Nhật ký input', d.checks.length, 'Các lần hệ thống nhận log gần đây, kể cả khi không có thay đổi.', () => `<table><tr><th>Thời gian</th><th>Nguồn</th><th>Người gửi</th><th>Kết quả</th><th>Chi tiết</th></tr>${d.checks.map(c => `<tr><td class="num">${dt(c.created)}</td><td>${E(c.source)}</td><td>${E(c.user)}</td><td><span class="sv ${RS[c.result]?.[0] || 'minor'}">${RS[c.result]?.[1] || E(c.result)}${c.no && c.result !== 'same' ? ' ' + c.no : ''}</span></td><td>${c.detail.devices ? `${c.detail.files} file, ${c.detail.devices} thiết bị` : ''}${msgs(c.detail.msgs)}</td></tr>`).join('')}</table>`]
  };
  M.innerHTML = `<div class="pad"><div class="hd2"><div><h2>Kiểm tra</h2><p id="ds"></p></div></div><div class="tabs" style="margin:-6px 0 16px;border-bottom:1px solid var(--line)">${Object.entries(V).map(([k, v]) => `<button data-k="${k}">${v[0]}<i>${v[1]}</i></button>`).join('')}</div><div class="card t"><div class="scr"></div></div></div>`;
  const show = k => { $$('.tabs button', M).forEach(b => b.classList.toggle('on', b.dataset.k === k)); $('#ds').textContent = V[k][2]; $('.scr', M).innerHTML = V[k][3](); $('.scr', M).scrollTop = 0; wire2(M); };
  $$('.tabs button', M).forEach(b => b.onclick = () => show(b.dataset.k)); show('iss');
}
const wire2 = M => $$('[data-n]', M).forEach(b => b.onclick = () => { location.hash = new URLSearchParams({ p: S.pid, t: 'topo', n: b.dataset.n }); });

/* ---------- Cài đặt */
async function vSet(M, h, gone) {
  const [p, ic] = await Promise.all([api(`/api/p/${S.pid}`), api(P('icons'))]), us = adm() ? await api('/api/users') : [], c = p.cfg;
  if (gone()) return;
  const sec = (t, x, b) => `<section class="sec"><div><h3>${t}</h3><p>${x}</p></div><div>${b}</div></section>`;
  M.innerHTML = `<div class="pad"><div class="hd2"><h2>Cài đặt</h2></div>${sec('Bộ icon', 'Nạp cả bộ bằng file .docx (bảng Icon, Loại thiết bị) hoặc .zip, hoặc bấm từng ô để đổi một icon.', `${can() ? '<label class="btn" style="margin-bottom:14px">Nạp bộ icon<input type="file" id="is" accept=".docx,.zip" hidden></label>' : ''}<div class="icg">${ic.roles.map(r => `<label><img alt="" src="${P(`icon/${r.r}.png?t=${ic.t}`)}">${r.name}<small>${r.custom ? 'Icon của bạn' : 'Mặc định'}</small>${can() ? `<input type="file" accept="image/*" data-r="${r.r}">` : ''}</label>`).join('')}</div>`)}
  ${adm() ? sec('Kiểm soát cập nhật', 'Áp dụng cho log đến từ thư mục trên server và API. Upload trên web luôn có tùy chọn xem trước.', `<form class="card f" id="fc"><label for="au">Khi log có thay đổi</label><select id="au"><option value="auto">Tự tạo phiên bản mới</option><option value="approve" ${c.auto === 'approve' ? 'selected' : ''}>Luôn chờ duyệt</option></select>
  <label for="gp">Giữ lại chờ duyệt nếu mất quá (% link)</label><input id="gp" type="number" min="1" max="100" value="${c.guard_pct}"><label for="sd_">Cảnh báo log cũ hơn (ngày)</label><input id="sd_" type="number" min="1" value="${c.stale_days}"><label for="kd">Giữ file log gốc từ thư mục trên server (ngày, 0 là xóa ngay vì log chứa mật khẩu)</label><input id="kd" type="number" min="0" value="${c.keep_days}">
  <label for="rn">Rút gọn tên thiết bị, mỗi dòng: mẫu regex =&gt; tên thay</label><textarea id="rn" rows="6">${E(c.rename.map(r => r.join(' => ')).join('\n'))}</textarea><label for="rr">Nhận vai trò theo tên, mỗi dòng: vai trò = mẫu regex. Dòng trên được xét trước</label><textarea id="rr" rows="12">${E(c.role_rules.map(r => r.join(' = ')).join('\n'))}</textarea><p style="margin:18px 0 0"><button class="btn p">Lưu cài đặt</button></p></form>`)
  + sec('Token API', 'Dùng cho tool lấy log tự động.', `<div class="card"><p style="margin:0 0 12px">${p.token ? 'Đã có token. Tạo token mới sẽ vô hiệu token cũ.' : 'Chưa có token.'}</p><button class="btn" id="tk">Tạo token mới</button><div id="to"></div></div>`)
  + sec('Tài khoản', 'Quản trị đổi được cài đặt. Cập nhật được nạp và duyệt log. Chỉ xem thì không thay đổi được gì.', `<div class="card t"><table><tr><th>Tên đăng nhập</th><th>Quyền</th><th></th></tr>${us.map(u => `<tr><td><b>${E(u.name)}</b></td><td>${ROLE[u.role]}</td><td style="text-align:right">${u.name !== S.me.name ? `<button class="lnk du" data-u="${E(u.name)}">Xóa</button>` : '<span class="mut">Bạn</span>'}</td></tr>`).join('')}</table></div><form id="fu" class="row"><input id="un" placeholder="Tên đăng nhập" autocomplete="off" aria-label="Tên đăng nhập" style="flex:1;min-width:140px"><input id="up" type="password" placeholder="Mật khẩu, ít nhất 8 ký tự" autocomplete="new-password" aria-label="Mật khẩu" style="flex:1;min-width:190px"><select id="ur" aria-label="Quyền"><option value="viewer">Chỉ xem</option><option value="editor">Cập nhật</option><option value="admin">Quản trị</option></select><button class="btn">Thêm tài khoản</button></form>`) : ''}</div>`;
  const up = async (fs, role) => { const d = new FormData(); [...fs].forEach(f => d.append('files', f)); if (role) d.append('role', role); const r = await api(P('icons'), { method: 'POST', body: d }); toast(`Đã cập nhật ${r.roles.length} icon`); route(); };
  if ($('#is')) $('#is').onchange = guard(e => up(e.target.files)); $$('[data-r]', M).forEach(i => i.onchange = guard(e => up(e.target.files, i.dataset.r)));
  if (!adm()) return;
  $('#fc').onsubmit = guard(async e => { e.preventDefault(); const sp = (t, s) => t.split('\n').filter(x => x.trim()).map(x => { const i = x.indexOf(s); return i < 0 ? [x.trim(), ''] : [x.slice(0, i).trim(), x.slice(i + s.length).trim()]; }); await api(P('cfg'), { method: 'PUT', json: { auto: $('#au').value, guard_pct: $('#gp').value, stale_days: $('#sd_').value, keep_days: $('#kd').value, rename: sp($('#rn').value, '=>'), role_rules: sp($('#rr').value, '=') } }); toast('Đã lưu'); });
  $('#tk').onclick = guard(async () => { if (p.token && !await ask('Tạo token mới?', 'Tool đang dùng token cũ sẽ không gửi log được nữa.', [['1', 'Tạo token mới']])) return; const k = (await api(P('token'), { method: 'POST' })).token; $('#to').innerHTML = `<p style="margin:16px 0 0">Lưu lại ngay, token chỉ hiện một lần.</p>${code(k)}`; p.token = true; });
  $$('.du', M).forEach(b => b.onclick = guard(async () => { if (await ask(`Xóa tài khoản ${b.dataset.u}?`, 'Người này sẽ bị đăng xuất ngay.', [['1', 'Xóa tài khoản']])) { await api('/api/users/' + encodeURIComponent(b.dataset.u), { method: 'DELETE' }); route(); } }));
  $('#fu').onsubmit = guard(async e => { e.preventDefault(); await api('/api/users', { json: { name: $('#un').value, pw: $('#up').value, role: $('#ur').value } }); toast('Đã thêm tài khoản'); route(); });
}
boot().catch(e => toast(e.message));
