#!/usr/bin/env python3
"""查一篇论文在学术网络里的位置。数据来自 OpenAlex（免费、公开），只用 Python 自带的库。
  title <论文标题>                                     只有标题时，查出编号
  fetch <工作目录> <DOI | arXiv 编号 | OpenAlex 编号>   查引用关系，存成 网络.json，并打印候选
  grep  <工作目录> <词> [词…]                          在引用它的论文标题里找词（同时包含所有词），用来找质疑和接着做的
  abs   <OpenAlex 编号> [编号…]                       打印摘要，选进图里之前先读
  draw  <工作目录>                                    按 网络选点.json 画图，存成 网络图.html（可整段放进报告）
"""
import collections, concurrent.futures as cf, html, json, pathlib, re, subprocess, sys, urllib.parse

API = 'https://api.openalex.org/works'
SEL = 'id,doi,title,publication_year,cited_by_count,authorships,type,referenced_works'

def get(path='', **q):
    u = API + path + ('?' + urllib.parse.urlencode(q) if q else '')
    r = subprocess.run(['curl', '-fsS', '-m', '60', '--retry', '2', u], capture_output=True, text=True)
    if r.returncode:
        e = r.stderr
        sys.exit('数据库里没有这个编号。换 DOI 或 arXiv 编号，或者用 title 按标题找。' if '404' in e else
                 '今天的免费查询次数用完了，明天再试。别自己去注册账号，先问用户。' if '429' in e else f'查询失败（多半是网络）：{u}\n{e.strip()}')
    return json.loads(r.stdout)

short = lambda i: i.rsplit('/', 1)[-1]
def slim(w):
    a = [x['author']['display_name'] for x in w.get('authorships') or []]
    return {'id': short(w['id']), 'doi': w.get('doi'), 'title': w.get('title') or '（没有标题）', 'year': w.get('publication_year'), 'type': w.get('type'),
            'cited': w.get('cited_by_count') or 0, 'first': a[0] if a else '?', 'last': a[-1] if a else '?', 'refs': [short(x) for x in w.get('referenced_works') or []]}

def many(ids):
    ids = list(ids); B = [ids[i:i + 50] for i in range(0, len(ids), 50)]
    f = lambda b: get(filter='openalex_id:' + '|'.join(b), select=SEL, **{'per-page': 50})['results']
    with cf.ThreadPoolExecutor(4) as x: return {w['id']: w for r in x.map(f, B) for w in map(slim, r)}

def citers(i, cap=3000):
    f = lambda p, s=SEL: get(filter=f'cites:{i}', sort='cited_by_count:desc', select=s, page=p, **{'per-page': 200})
    d = f(1); n = d['meta']['count']; last = min(-(-min(n, cap) // 200), 50)
    with cf.ThreadPoolExecutor(4) as x: R = d['results'] + [w for r in x.map(f, range(2, last + 1)) for w in r['results']]
    return n, [slim(w) for w in R]

def fetch(d, key):
    m = re.fullmatch(r'(?:arxiv:)?(\d{4}\.\d{4,5})(?:v\d+)?', key, re.I)
    if m: key = '10.48550/arXiv.' + m[1]
    key = re.sub(r'^https?://(dx\.)?doi\.org/', '', key)
    raw = get('/' + (key if re.fullmatch(r'W\d+', key) else 'doi:' + key)); me = slim(raw)
    refs = many(me['refs']); n, C = citers(me['id'])
    # 前身：它的参考文献又都在引用谁
    up = collections.Counter(x for r in refs.values() for x in set(r['refs']))
    # 邻居：引用它的论文，还常常一起引用谁
    co = collections.Counter(x for c in C for x in set(c['refs']) if x != me['id'])
    U = [i for i, _ in up.most_common(60)]; N = [i for i, _ in co.most_common(60)]
    W = many(set(U + N) - set(refs) - {me['id']}); W.update(refs)
    topic = raw.get('primary_topic') or {}
    out = {'date': __import__('datetime').date.today().isoformat(), 'me': me, 'me_total_citers': n, 'fetched_citers': len(C), 'by_year': raw.get('counts_by_year'),
           'topic': [topic.get(k, {}).get('display_name') for k in ('domain', 'field', 'subfield')] + [topic.get('display_name')] if topic else [],
           'refs': sorted(refs), 'citers': [c['id'] for c in C], 'up': dict(up.most_common(60)), 'co': dict(co.most_common(60)),
           'works': {**W, **{c['id']: c for c in C}, me['id']: me}}
    d.mkdir(parents=True, exist_ok=True); (d / '网络.json').write_text(json.dumps(out, ensure_ascii=False))
    P = lambda i, extra='': print(f"  {i} {W[i]['year']} 被引{W[i]['cited']} {W[i]['first']}…{W[i]['last']}｜{W[i]['title'][:100]} {extra}")
    print(me['title'], me['year'], f'被引 {me["cited"]}；参考文献 {len(refs)}/{len(me["refs"])}；拿到引用它的 {len(C)}/{n}\n分类：' + ' → '.join(map(str, out['topic'])))
    print('\n== 它引用的'); [P(i, f'〔{up[i]} 篇参考文献也引用〕') for i in sorted(refs, key=lambda i: refs[i]['year'] or 0)]
    print('\n== 前身：它的参考文献最常引用的'); [P(i, f'〔{up[i]}/{len(refs)}〕' + ('★直接引用' if i in refs else '')) for i in U[:25] if i in W]
    print('\n== 邻居：引用它的论文还常引用的'); [P(i, f'〔{co[i]}/{len(C)}〕' + ('★直接引用' if i in refs else '')) for i in N[:35] if i in W]
    print('\n== 人：最后一位作者（多数理工科里是带头人，要核对）')
    T = collections.defaultdict(lambda: [0, 0, 0])
    for k, L in enumerate((refs, U[:30], [c['id'] for c in C[:100]])):
        for i in L:
            w = W.get(i) or out['works'].get(i)
            if w: T[w['last']][k] += 1
    for a, (x, y, z) in sorted(T.items(), key=lambda t: -sum(t[1]))[:15]: print(f'  {a}：它引用的里 {x} 篇，前身前 30 里 {y} 篇，后续前 100 里 {z} 篇')
    W.update({c['id']: c for c in C[:60]})
    print('\n== 引用它的（按被引排前 45）'); [P(c['id'], c['type']) for c in C[:45]]

def title(q):
    for w in get(filter='title.search:' + re.sub(r'[,:|!()"]', ' ', q), select=SEL, **{'per-page': 5})['results']:
        w = slim(w); print(f"{w['id']} {w['year']} 被引{w['cited']} {w['first']}…{w['last']}｜{w['title'][:110]} {w['doi'] or ''}")

def grep(d, words):
    N = json.loads((d / '网络.json').read_text())
    R = [w for w in (N['works'][i] for i in N['citers']) if all(q.lower() in w['title'].lower() for q in words)]
    for w in sorted(R, key=lambda w: -w['cited'])[:40]: print(f"{w['id']} {w['year']} 被引{w['cited']} {w['first']}…{w['last']}｜{w['title'][:120]}")
    print(f'共 {len(R)} 篇，标题里同时有：{"、".join(words)}')

def abstracts(ids):
    for i in ids:
        w = get('/' + i, select='title,doi,publication_year,abstract_inverted_index')
        t = sorted((p, x) for x, ps in (w.get('abstract_inverted_index') or {}).items() for p in ps)
        print(f"{i} {w['publication_year']} {w['title']} {w.get('doi') or ''}\n  {' '.join(x for _, x in t) or '（库里没有摘要，去论文页面看）'}\n")

def draw(d):
    N = json.loads((d / '网络.json').read_text()); C = json.loads((d / '网络选点.json').read_text())
    W, me = N['works'], N['me']['id']; lanes, sel = C['分支'], C['点']; citers, refs = set(N['citers']), set(N['refs'])
    ids = [n['id'] for n in sel]
    if me not in ids: sys.exit('选点里没有这篇论文自己：' + me)
    if len(set(ids)) != len(ids): sys.exit('选点里有重复的编号')
    lack = [i for i in ids if i not in W]
    if lack: W.update(many(lack))
    if [i for i in ids if i not in W]: sys.exit(f'查不到：{[i for i in ids if i not in W]}')
    E = [(a, b) for a in ids for b in ids if a != b and b in W[a]['refs']]          # a 引用 b，只画真实的引用
    E += [(me, b) for b in ids if b in refs and (me, b) not in E] + [(a, me) for a in ids if a in citers and (a, me) not in E]
    alone = [i for i in ids if not any(i in e for e in E)]
    if alone: print('提醒：这些点和图里谁都没有引用关系：', alone)
    kind = lambda i: 'me' if i == me else 'ref' if (me, i) in E else 'cite' if (i, me) in E else 'near'
    LW, L0, RH = C.get('列宽', 144), 46, 86; X = lambda k: L0 + LW * k + LW / 2
    pos, y, ticks = {}, 74, []
    for yr in sorted({W[i]['year'] for i in ids}):
        col = collections.Counter(); y0 = y
        for n in (n for n in sel if W[n['id']]['year'] == yr):
            pos[n['id']] = (X(n['分支']), y0 + 30 + RH * col[n['分支']]); col[n['分支']] += 1
        y = y0 + RH * max(col.values()); ticks.append((yr, y0 + 30))
    H, Wd = y + 8, L0 + LW * len(lanes); r = lambda i: 15 if i == me else 4 + min(9, (W[i]['cited'] ** .5) / 14); e_ = html.escape
    o = [f'<svg viewBox="0 0 {Wd} {H:.0f}" style="width:{Wd}px;min-width:{Wd}px" role="img" aria-label="引用网络图">']
    for k, l in enumerate(lanes):
        if k == [n['分支'] for n in sel if n['id'] == me][0]: o.append(f'<rect class="nl" x="{L0 + LW * k + 3}" y="4" width="{LW - 6}" height="{H - 8:.0f}" rx="10"/>')
        o.append(f'<text class="nh" x="{X(k)}" y="27">{e_(l["名"])}</text><text class="ns" x="{X(k)}" y="45">{e_(l.get("说明", ""))}</text>')
    for yr, ty in ticks: o.append(f'<text class="ny" x="2" y="{ty + 4}">{yr}</text>')
    for a, b in sorted(E, key=lambda e: me in e):
        (x1, y1), (x2, y2) = pos[a], pos[b]; m = (y1 + y2) / 2
        bend = 40 if x1 == x2 else 0
        c = 'e-ref' if a == me else 'e-cite' if b == me else 'e-near'
        o.append(f'<path class="ne {c}" data-a="{a}" data-b="{b}" d="M{x1},{y1} C{x1 - bend},{m} {x2 - bend},{m} {x2},{y2}"/>')
    for n in sel:
        i = n['id']; w = W[i]; x, yy = pos[i]; R = r(i); who = n.get('谁') or w['last'].split()[-1]
        tip = f"{w['title']}（{w['first']} 等，{w['year']}，被引 {w['cited']} 次）"
        a = f'<a href="{e_(w["doi"])}" target="_blank" rel="noopener">' if w.get('doi') else '<a>'
        o.append(f'<g class="nn k-{kind(i)}" data-i="{i}">{a}<title>{e_(tip)}</title><circle cx="{x}" cy="{yy}" r="{R:.1f}"/>'
                 f'<text class="nw" x="{x}" y="{yy + R + 14:.0f}">{e_(who)}</text><text class="ng" x="{x}" y="{yy + R + 29:.0f}">{e_(n["说"])}</text></a></g>')
        if len(n['说']) * 12 > LW + 6: print(f'提醒：「{n["说"]}」太长，会碰到旁边一列')
    o.append('</svg>')
    css = """<style>.net{--c0:%s;overflow-x:auto;margin:16px 0}.net svg{display:block;max-width:none;font-family:inherit}
.net text{text-anchor:middle;font-size:12px;fill:#55525c}.net .nh{font-size:14px;font-weight:700;fill:#24212b}.net .ny{text-anchor:start;fill:#8a8790}
.net .nw{font-weight:700;fill:#24212b;font-size:12.5px}.net .nw,.net .ng{paint-order:stroke;stroke:#fff;stroke-width:4px;stroke-linejoin:round}.net .nl{fill:var(--c0);opacity:.06}
.net .ne{fill:none;stroke:#c9c7cf;stroke-width:1;opacity:.55}.net .e-ref{stroke:#2a6fc9;stroke-width:2;opacity:.8}.net .e-cite{stroke:#d07a00;stroke-width:2;opacity:.8}
.net circle{stroke:#fff;stroke-width:2;fill:#9a97a3}.net .k-ref circle{fill:#2a6fc9}.net .k-cite circle{fill:#d07a00}.net .k-me circle{fill:var(--c0)}.net a{cursor:pointer}
.net svg.on .nn,.net svg.on .ne{opacity:.1}.net svg.on .nn.hit{opacity:1}.net svg.on .ne.hit{opacity:1;stroke-width:2.5}
.netkey{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:14px;margin:12px 0}.netkey i{display:inline-block;width:12px;height:12px;border-radius:50%%;margin-right:6px;vertical-align:-1px}</style>""" % C.get('主色', '#a33a2e')
    key = ''.join(f'<span><i style="background:{c}"></i>{t}</span>' for c, t in ((C.get('主色', '#a33a2e'), '这篇论文'), ('#2a6fc9', '它引用的'), ('#d07a00', '引用它的'), ('#9a97a3', '没有直接引用，但在同一张网里')))
    js = """<script>document.querySelectorAll('.net svg').forEach(s=>{const N=[...s.querySelectorAll('.nn')],E=[...s.querySelectorAll('.ne')];
const off=()=>{s.classList.remove('on');[...N,...E].forEach(x=>x.classList.remove('hit'))};N.forEach(n=>{const go=()=>{off();const i=n.dataset.i,k=new Set([i]);
E.forEach(e=>{if(e.dataset.a==i||e.dataset.b==i){e.classList.add('hit');k.add(e.dataset.a);k.add(e.dataset.b)}});N.forEach(m=>k.has(m.dataset.i)&&m.classList.add('hit'));s.classList.add('on')};
n.addEventListener('mouseenter',go);n.addEventListener('mouseleave',off);n.addEventListener('focusin',go);n.addEventListener('focusout',off)})})</script>"""
    (d / '网络图.html').write_text(css + f'<div class="netkey">{key}</div><div class="net">' + '\n'.join(o) + '</div>' + js)
    print(f'{len(ids)} 个点，{len(E)} 条真实引用（它引用 {sum(a == me for a, _ in E)}，引用它 {sum(b == me for _, b in E)}）→ {d / "网络图.html"}；数据日期 {N["date"]}')

if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == 'fetch': fetch(pathlib.Path(a[1]).expanduser(), a[2])
    elif len(a) == 2 and a[0] == 'title': title(a[1])
    elif len(a) >= 3 and a[0] == 'grep': grep(pathlib.Path(a[1]).expanduser(), a[2:])
    elif len(a) >= 2 and a[0] == 'abs': abstracts(a[1:])
    elif len(a) == 2 and a[0] == 'draw': draw(pathlib.Path(a[1]).expanduser())
    else: sys.exit(__doc__)
