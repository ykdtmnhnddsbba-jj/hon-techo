#!/usr/bin/env python3
"""調査の生データ（tools/raw/<月>/amazon.json・mercari.json）＋ annot.py から data/<月>.json と data/index.json を作る。
使い方: python3 build.py <repo_dir> <YYYY-MM> <window_from> <window_to> <researched_at>
"""
import json, sys, re, statistics, urllib.parse, os
sys.path.insert(0, os.path.dirname(__file__))
from annot import A

repo, month, wfrom, wto, rat = sys.argv[1:6]
RAW = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'raw', month)
amz = json.load(open(os.path.join(RAW, 'amazon.json')))
mer = json.load(open(os.path.join(RAW, 'mercari.json')))

def dims(s):
    m = re.findall(r'[\d.]+', s or '')
    if len(m) < 3: return None
    v = sorted(float(x) * 10 for x in m[:3])
    return {'h': round(v[2], 1), 'w': round(v[1], 1), 't': round(v[0], 1)}

def weight(s):
    if not s: return None
    m = re.match(r'([\d.]+)\s*(\S+)', s)
    if not m: return None
    v = float(m.group(1))
    return round(v * 1000) if m.group(2).lower().startswith('k') else round(v)

def ymd(s):
    y, m, d = (int(x) for x in s.split('/'))
    return f'{y:04d}-{m:02d}-{d:02d}'

def yen(s):
    m = re.search(r'[\d,]+', s or '')
    return int(m.group(0).replace(',', '')) if m else None

# Amazon本体に在庫がなく価格が取れなかった本の補足（任意）
PRICE_NOTE = json.load(open(os.path.join(RAW, 'price_note.json'))) if os.path.exists(os.path.join(RAW, 'price_note.json')) else {}
books, excluded = [], []
for isbn, (genres, use, dem, comment) in A.items():
    a = amz.get(isbn)
    if a is None and month >= '2026-12':
        continue  # 2026-12 以降は amazon.json（書誌情報）にある本だけを対象にする
    r = mer.get(isbn, {})
    if not a:
        excluded.append({'title': isbn, 'reason': 'Amazonの書誌情報を取得できず'}); continue
    rd = ymd(a['date']) if a.get('date') else None
    size = dims(a.get('dim'))
    if size is not None:
        size['weight_g'] = weight(a.get('wt'))
    kw = r.get('kw') or a['t']
    q = urllib.parse.quote(kw)
    sold = r.get('sp', [])
    onsale = r.get('op', [])
    b = {
        'isbn': isbn, 'asin': isbn, 'title': a['t'], 'author': a.get('by', ''), 'publisher': a.get('pub', ''),
        'release_date': rd, 'in_window': bool(rd and wfrom <= rd <= wto), 'genres': genres, 'genre_ok': True,
        'price': yen(a.get('price')), 'price_label': ('定価' if a.get('rb') else 'Amazon価格（11/23時点）') if month >= '2026-12' else '', 'price_note': PRICE_NOTE.get(isbn, ''), 'pages': int(a['pages']) if a.get('pages') else None,
        'amazon_rank': int(a['rank'].replace(',', '')) if a.get('rank') else None,
        'size': size,
        'size_note': ('寸法は推定（高さ＝紀伊國屋の表記、幅＝' + a.get('fmt', '判型') + 'の標準、厚さ＝ページ数×0.065mm＋2mm）。実物で確認を' if a.get('size_est') else ''),
        'mercari': {
            'checked_at': rat, 'search_keyword': kw,
            'sold_count': len(sold), 'sold_prices': sold,
            'sold_median': statistics.median(sold) if sold else None,
            'on_sale_count': len(onsale), 'on_sale_min': min(onsale) if onsale else None, 'on_sale_prices': onsale,
            'sold_items': [{'id': i, 'name': n, 'price': p} for i, n, p in r.get('si', [])],
            'search_url_sold': f'https://jp.mercari.com/search?keyword={q}&status=sold_out',
            'search_url_on_sale': f'https://jp.mercari.com/search?keyword={q}&status=on_sale',
            'note': r.get('note', ''), 'raw_hits': r.get('raw'),
        },
        'usefulness': use, 'demand': dem, 'comment': comment,
        'sources': ([
            {'label': '楽天ブックス 商品ページ（定価・発売日・ページ数）', 'url': f"https://books.rakuten.co.jp/rb/{a['rb']}/"},
            {'label': '紀伊國屋書店 商品ページ（判型・高さ）', 'url': f"https://www.kinokuniya.co.jp/f/dsg-01-{a['isbn13']}"},
            {'label': 'Amazon.co.jp 商品ページ（未確認）', 'url': f'https://www.amazon.co.jp/dp/{isbn}'},
        ] if a.get('rb') else [
            {'label': 'Amazon.co.jp 商品ページ（価格・発売日・寸法・重量・売れ筋順位。' + ('2026-11-23 時点' if month >= '2026-12' else '調査日時点') + '）', 'url': f'https://www.amazon.co.jp/dp/{isbn}'},
        ]) + [
            {'label': 'メルカリ 売り切れ検索（売れた価格）', 'url': f'https://jp.mercari.com/search?keyword={q}&status=sold_out'},
            {'label': 'メルカリ 出品中検索（競合）', 'url': f'https://jp.mercari.com/search?keyword={q}&status=on_sale'},
        ],
    }
    books.append(b)

out = {
    '_readme': {
        'about': '本の手帖の候補データ。Claudeが調査日時点で' + ('Amazon.co.jp' if month < '2026-12' else '楽天ブックス・紀伊國屋書店') + 'とメルカリを確認した結果。',
        'price': 'Amazon.co.jpの新品価格（税込）' if month < '2026-12' else '定価（税込）。楽天ブックス表記、前回からの本は2026-11-23時点のAmazon価格',
        'size': 'Amazon商品ページの寸法をmmに換算（h=高さ, w=幅, t=厚さ）。weight_g=重量',
        'mercari.sold_prices': 'メルカリ「売り切れ」検索の結果のうち、書名が一致した商品の価格（＝実際に売れた価格）。検索結果は最大120件まで、売れた時期は未確認',
        'mercari.on_sale_prices': 'メルカリ「出品中」検索で書名が一致した商品の価格（＝競合の出品価格。売れた価格ではない）',
        'usefulness/demand': 'Claudeによる実務有用性・需要の続きやすさの評価（1〜5）',
    },
    'month': month, 'label': f'{int(month[:4])}年{int(month[5:])}月の調査', 'researched_at': rat,
    'window': {'from': wfrom, 'to': wto},
    'notes': ([
        'この月は Amazon.co.jp を開けなかったため、母集団は楽天ブックス「パソコン・システム開発」「ビジネス・経済・就職」週間ランキング（各360位まで）＋前回（2026-11）の候補のうち対象期間に発売されたIT・ビジネス書。',
        '価格は定価（税込）。新刊は再販制度で Amazon の新品価格も定価と同じだが、Amazon 本体の在庫は未確認。前回からの本の寸法・重量は 2026-11-23 時点の Amazon 表記、新しく入った本の寸法は推定（紀伊國屋の判型・高さ＋ページ数から厚さを推定）なので、ネコポス判定は実物で確認を。',
    ] if month >= '2026-12' else [
        '候補の母集団：Amazon.co.jp「コンピュータ・IT」「ビジネス・経済」の新着ランキング・売れ筋ランキング（各1〜2ページ）に載った本のうち、対象期間に発売されたIT・ビジネス書。',
    ]) + [
        'メルカリは内蔵ブラウザで「売り切れ」「出品中」を書名で検索し、書名が一致したものだけ数えています（旧版・別の本・セット売りは除外）。',
        '発売から2週間以内の本は、まだ中古が出回っておらず売却実績0件になりやすい点に注意。',
        '年度版（〜2027など）は翌年版が出ると相場が大きく下がるため、早めに読んで売る前提です。',
    ],
    'books': books, 'excluded': excluded,
}
os.makedirs(os.path.join(repo, 'data'), exist_ok=True)
fn = f'data/{month}.json'
json.dump(out, open(os.path.join(repo, fn), 'w'), ensure_ascii=False, indent=1)
idxp = os.path.join(repo, 'data/index.json')
idx = json.load(open(idxp)) if os.path.exists(idxp) else {'months': []}
idx['months'] = [m for m in idx['months'] if m['month'] != month]
idx['months'].insert(0, {'month': month, 'label': out['label'], 'file': fn, 'researched_at': rat})
idx['months'].sort(key=lambda m: m['month'], reverse=True)
json.dump(idx, open(idxp, 'w'), ensure_ascii=False, indent=1)
print('books', len(books), 'excluded', len(excluded))
