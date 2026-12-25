#!/usr/bin/env python3
"""paper-read 的小工具，只用 Python 自带的库。
  add   <工作目录> <PDF/txt 路径 | arXiv 编号或链接 | PDF 链接>   存成下一个来源 S0、S1……
  find  <工作目录> <S0> <词>                                     找词在第几页
  dims  <工作目录>                                               生成维度.md（add 存 S0 时会自动做）
  check <工作目录> <报告.md>                                     核对〔S0 p.3｜原文词〕是否真在那一页；研读报告还查维度填完没有
  fig   <工作目录> <S0> <页码> <左,上,右,下 | 整页> <输出.png>      截原图；四个数是占页面的比例，如 0.05,0.1,0.95,0.4
"""
import json, pathlib, re, shutil, subprocess, sys, unicodedata

JXA = '''ObjC.import("PDFKit");function run(a){const d=$.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(a[0]));
if(d.isNil())throw "打不开 PDF";const o=[];for(let i=0;i<d.pageCount;i++){const s=d.pageAtIndex(i).string;o.push(s.isNil()?"":ObjC.unwrap(s))}return JSON.stringify(o)}'''

def pages_of(pdf):
    if sys.platform == 'darwin':
        r = subprocess.run(['osascript', '-l', 'JavaScript', '-e', JXA, str(pdf.resolve())], capture_output=True, text=True)
        if r.returncode == 0: return json.loads(r.stdout)
    if shutil.which('pdftotext'):
        r = subprocess.run(['pdftotext', '-layout', str(pdf), '-'], capture_output=True, text=True, check=True)
        return r.stdout.rstrip('\f').split('\f')
    try:
        from pypdf import PdfReader
        return [p.extract_text() or '' for p in PdfReader(str(pdf)).pages]
    except ImportError:
        sys.exit('读不了 PDF 的文字：需要 pdftotext（poppler）或 pypdf，先问用户要不要装。')

FIG = '''ObjC.import("PDFKit");ObjC.import("AppKit");function run(a){const d=$.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(a[0]));
const p=d.pageAtIndex(+a[1]-1);if(p.isNil())throw "没有这一页";const b=p.boundsForBox(1),[l,t,r,m]=a[2].split(",").map(Number),W=b.size.width,H=b.size.height;
p.setBoundsForBox($.NSMakeRect(b.origin.x+l*W,b.origin.y+(1-m)*H,(r-l)*W,(m-t)*H),1);
const w=+a[4],i=p.thumbnailOfSizeForBox($.NSMakeSize(w,w*(m-t)*H/((r-l)*W)),1);
$.NSBitmapImageRep.imageRepWithData(i.TIFFRepresentation).representationUsingTypeProperties(4,$()).writeToFileAtomically(a[3],true)}'''

def fig(d, sid, page, box, out):
    pdf = d / f'{sid}.pdf'
    if not pdf.exists(): sys.exit(f'没有 {pdf}')
    b = [0, 0, 1, 1] if box == '整页' else [float(v) for v in box.split(',')]
    if len(b) != 4 or not (0 <= b[0] < b[2] <= 1 and 0 <= b[1] < b[3] <= 1): sys.exit('范围要写成 左,上,右,下，都在 0 到 1 之间')
    out = pathlib.Path(out).expanduser().resolve(); out.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == 'darwin':
        r = subprocess.run(['osascript', '-l', 'JavaScript', '-e', FIG, str(pdf.resolve()), page, ','.join(map(str, b)), str(out), '1600'], capture_output=True, text=True)
        if r.returncode: sys.exit('截图失败：' + r.stderr.strip())
    elif shutil.which('pdftoppm'):
        q = subprocess.run(['pdfinfo', '-f', page, '-l', page, str(pdf)], capture_output=True, text=True).stdout
        w, h = map(float, re.search(r'size:\s*([\d.]+) x ([\d.]+)', q).groups()); k = 200 / 72
        a = [b[0] * w * k, b[1] * h * k, (b[2] - b[0]) * w * k, (b[3] - b[1]) * h * k]
        subprocess.run(['pdftoppm', '-png', '-singlefile', '-cropbox', '-r', '200', '-f', page, '-l', page] + sum([[o, str(round(v))] for o, v in zip(('-x', '-y', '-W', '-H'), a)], []) + [str(pdf), str(out.with_suffix(''))], check=True)
    else: sys.exit('这台机器截不了 PDF，需要 poppler')
    print(f'{sid} 第 {page} 页 → {out}')

def load(d):
    f = d / 'sources.json'
    return json.loads(f.read_text()) if f.exists() else {}

def dims(d):
    # 维度只在 SKILL.md 里写一份，这里照着抄成空表
    f = d / '维度.md'
    if f.exists(): return print(f'已经有 {f}')
    rows = re.findall(r'^\| (\d+) \| (.+?) \| (.+?) \| (.+?) \|', (pathlib.Path(__file__).resolve().parent.parent / 'SKILL.md').read_text(), re.M)
    d.mkdir(parents=True, exist_ok=True)
    f.write_text('# 思考维度\n\n| 号 | 层 | 维度 | 要回答的问题 | 结果（带来源，或「没查到」「不适用：原因」） |\n|---|---|---|---|---|\n'
                 + ''.join('| ' + ' | '.join(r) + ' | |\n' for r in rows))
    print(f'{len(rows)} 个维度 → {f}')

def undone(d):
    f = d / '维度.md'
    if not f.exists(): return ['还没有维度.md，先运行 dims']
    rows = [[c.strip() for c in l.strip().strip('|').split('|')] for l in f.read_text().splitlines() if re.match(r'\| \d+ \|', l)]
    return [f'{r[0]} {r[2]}：{r[3]}' for r in rows if len(r) < 5 or not r[4]] if rows else ['维度.md 里没有表']

def add(d, src):
    d.mkdir(parents=True, exist_ok=True)
    S = load(d)
    sid = f'S{len(S)}'
    url = None
    m = re.fullmatch(r'(?:arxiv:)?(\d{4}\.\d{4,5}(?:v\d+)?)', src, re.I) or re.search(r'arxiv\.org/(?:abs|pdf|html)/([^?#]+?)(?:\.pdf)?/?$', src, re.I)
    if m: url = 'https://arxiv.org/pdf/' + m[1]
    elif re.match(r'https?://', src): url = src
    for k, v in S.items():
        if v['from'] == (url or src): return print(f'已经有了：{k}')
    if url:
        f = d / f'{sid}.pdf'
        r = subprocess.run(['curl', '-fsSL', '-m', '90', '-o', str(f), url], capture_output=True, text=True)
        if r.returncode or not f.exists() or f.read_bytes()[:5] != b'%PDF-':
            f.unlink(missing_ok=True)
            sys.exit(f'没拿到 PDF（可能要付费，或者链接是网页）：{url} {r.stderr.strip()}')
        pages = pages_of(f)
    else:
        p = pathlib.Path(src).expanduser()
        if not p.exists(): sys.exit(f'找不到文件：{p}')
        if p.suffix.lower() == '.pdf':
            shutil.copy(p, d / f'{sid}.pdf'); pages = pages_of(p)
        else: pages = [p.read_text(errors='replace')]
    (d / f'{sid}.txt').write_text('\n'.join(f'===== p.{i} =====\n{t}' for i, t in enumerate(pages, 1)))
    S[sid] = {'from': url or src, 'pages': len(pages)}
    (d / 'sources.json').write_text(json.dumps(S, ensure_ascii=False, indent=1))
    n = sum(map(len, pages))
    print(f'{sid}：{len(pages)} 页，{n} 字符 → {d / (sid + ".txt")}')
    if sid == 'S0': dims(d)
    if n < 300 * len(pages): print('注意：文字很少，可能是扫描版，请直接看 PDF 页面。')

def pages_in(d, sid):
    f = d / f'{sid}.txt'
    if not f.exists(): return None
    x = re.split(r'^===== p\.(\d+) =====\n', f.read_text(), flags=re.M)
    return {int(x[i]): x[i + 1] for i in range(1, len(x), 2)}

def norm(t):
    # 去掉空白、连字符和标点差异，跨行断词也能对上
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFKC', t)).lower()

def find(d, sid, q):
    P = pages_in(d, sid)
    if P is None: sys.exit(f'没有 {sid}')
    hit = 0
    for n, t in P.items():
        t = re.sub(r'\s+', ' ', re.sub(r'-\n', '', t))
        for m in re.finditer(re.escape(q), t, re.I):
            hit += 1; print(f'p.{n}: …{t[max(0, m.start() - 110):m.end() + 160]}…')
    if not hit: print('没找到')

def check(d, report):
    T = pathlib.Path(report).read_text(); bad = 0
    marks = re.findall(r'〔(S\d+)\s*([^〕]*)〕', T)
    for sid, rest in marks:
        m = re.fullmatch(r'p\.(\d+)\s*[｜|]\s*(.+)', rest.strip(), re.S)
        P = pages_in(d, sid); why = None
        if not m: why = '格式不对，要写成〔S0 p.3｜原文词〕'
        elif P is None: why = '没有这个来源'
        else:
            q = norm(m[2])
            where = [n for n, t in P.items() if q and q in norm(t)]
            if len(q) < 4: why = '原文词太短，定位不了'
            elif int(m[1]) not in where: why = f'不在这一页，实际在第 {where} 页' if where else '原文里没有这几个词'
        if why: bad += 1; print(f'✗ 〔{sid} {rest}〕 {why}')
    used = {s for s, _ in marks}
    for s in load(d):
        if s not in used: print(f'提醒：{s} 存了但报告里没用到')
    if '研读报告' in pathlib.Path(report).name:
        for x in undone(d): bad += 1; print(f'✗ 维度没填：{x}')
        H = ' '.join(re.findall(r'<h[1-3][^>]*>.*?</h[1-3]>|<div class="part".*?</div>|^#+ .*$', T, re.S | re.M))
        for k in ('一句话', '领域', '骨架', '总图', '方法', '实验', '结论', '影响', '学术网络', '来源', '没核实'):
            if k not in H: print(f'提醒：报告里没有「{k}」这一节')
    print(f'来源标记 {len(marks)} 个，共 {bad} 处要改；〔我的解释〕{T.count("〔我的解释〕")} 处')
    sys.exit(1 if bad or not marks else 0)

if __name__ == '__main__':
    a = sys.argv[1:]
    F = {'add': (add, 3), 'dims': (dims, 2), 'find': (find, 4), 'check': (check, 3), 'fig': (fig, 6)}
    if not a or a[0] not in F or len(a) != F[a[0]][1]: sys.exit(__doc__)
    F[a[0]][0](pathlib.Path(a[1]).expanduser(), *a[2:])
