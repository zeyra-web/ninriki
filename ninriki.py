# N人力診断（FDEバンク） https://fdebank.jp/ninriki/
# このパソコンに残っている Claude Code の記録（ホームフォルダの .claude/projects の中）から、
# 直前の月（1日〜末日）に AI が道具を使った回数と文字数を数えて、数字だけを出す。記録や数字を外に送らない。記録を書き換えない。
# 使い方：  curl -fsSL https://fdebank.jp/ninriki/ninriki.py | python3 -
#           （診断のページの診断文は、この中身の指紋 SHA-256 を確かめてから実行する。指紋は GitHub の README にもある）
# ほかの自分のパソコンも足す（このパソコンから ssh で入れるとき）：
#           curl -fsSL https://fdebank.jp/ninriki/ninriki.py | NINRIKI_HOSTS=名前1,名前2 python3 -
#           名前は ssh で使うもの（例：mini、user@host.local）。そのパソコンの中で同じ診断を動かし、数字だけを受け取って足す。
# 公開している場所：https://github.com/zeyra-web/ninriki （MIT License）

# N人力診断 定義 v1.2 の集計（v1.1 からの違いは、量る期間だけ：直近720時間 → 直前の終わった月）。（この1本が定義の実装。定義表の「判定の順番」と1対1で対応する）
# 出すのは時間と件数だけ。会話の中身・ファイル名は出さない。
import json, glob, os, collections, datetime, re, zlib

NOW = datetime.datetime.now().astimezone()
# 量る期間 = 直前の、終わった月（1日 0時〜末日 24時。このパソコンの時刻で）。その月に数える記録が1つも無いときだけ、今月の1日から今までを量る（「途中」）
def _first(y, m):
    return datetime.datetime(y, m, 1).astimezone()
END = _first(NOW.year, NOW.month)
CUT = _first(NOW.year - (NOW.month == 1), (NOW.month - 2) % 12 + 1)
PART = False

# ---- 表A：数えないパス（この文字列を含むパスの Write／直し は数えない）
EXCLUDE = ("_sessions", "_activity", "/memory/", "scratchpad", "/tmp/", "/.claude/", "node_modules")

# ---- 表B：拡張子 → 区分（上から順に見て、最初に当たった区分。どれにも当たらなければ「その他」）
EXT = [
 ("ドキュメント作成", ".md .txt .docx .doc .pdf .pptx .ppt .key .rtf .tex"),
 ("データ集計・分析", ".csv .tsv .xlsx .xls .parquet"),
 ("クリエイティブ制作", ".svg .png .jpg .jpeg .gif .webp .mp4 .mov .mp3 .wav .psd .ai .fig"),
 ("開発・実装", ".html .htm .css .scss .py .js .ts .tsx .jsx .mjs .cjs .sh .zsh .json .jsonl .yaml .yml .toml .sql .go .rs .java .rb .php .swift .c .cpp .h .ipynb .plist .gs .env .conf .ini .lock .xml .vue"),
]
EXT = {e: k for k, s in EXT for e in s.split()}
LIGHT = {".md", ".txt", ".csv"}                    # 長いときの時間が短いほうになる拡張子

# ---- 表C：コマンドの語 → 区分（クリエイティブを先に見る。どちらにも当たらなければ数えない）
CRE = re.compile(r"ffmpeg|render4k|movie_v\d|\.mp4|\.mov|voice\.py|voice_alt|\btts\b|elevenlabs|jingle|\.wav|\.mp3|codex\b.*(image|画像)|image[-_]?gen|gpt-image|imagen|generated/images", re.I)
DATA = re.compile(r"gws\s+sheets|to_csv|to_excel|csv\.writer|openpyxl|>\s*\S+\.csv|\.xlsx", re.I)

# ---- 表D：外部サービスの道具（名前が mcp__ で始まり、mcp__ccd_ で始まらないもの）。上から順
BROWSER = re.compile(r"browser|chrome", re.I)      # 道具の名前全体に含む → オペレーション 15秒
SHEETW = re.compile(r"(update|append|write|create).*(sheet|spreadsheet|values)|(sheet|spreadsheet).*(update|append|write|create)", re.I)  # 名前の最後の部分 → データ集計・分析（会話単位）
WRITEW = re.compile(r"create|update|write|send|draft|append|publish", re.I)  # 名前の最後の部分 → オペレーション 3分

# ---- 表E：リサーチの道具と時間（分）
RES = {"Read": 2, "Grep": 2, "Glob": 2, "WebSearch": 1, "WebFetch": 3}

EDITS = {"Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}

def write_h(n, ext):                               # 新しく書いたファイル1つの時間
    light = ext in LIGHT
    return 0.5 if n < 2000 else 2 if n < 8000 else (6 if light else 8) if n < 30000 else (12 if light else 16)

def unit_h(n):                                     # コマンド経由の仕事1件（1会話×1区分）の時間
    return 0.5 if n < 5 else 2 if n < 20 else 8 if n < 100 else 16

def cat_of(path):
    return EXT.get(os.path.splitext(path)[1].lower(), "その他")

seen = set()
ops = []            # (時刻, 記録ファイル番号, 種類, 区分, 値, パス)
human = collections.Counter()
day_all = collections.Counter(); day_win = collections.Counter()   # 日ごとの照合用の値（その日の操作の ID をまとめて1つの数にしたもの。ID そのものは出さない）。複数のパソコンで同じ記録を二重に数えないために使う
seen_t = []   # 数えない操作も含む、すべての操作の（時刻, 照合用の値）。量る期間が決まってから、日ごとの照合用の値と、演出の絵のマスに入れる
grid = []   # 量る月の、日（0=1日〜）×時刻（0〜23時）ごとの操作の数。数えない操作も含む（演出の絵に使うだけで、人力の計算には使わない）
files = glob.glob(os.path.expanduser("~/.claude/projects/**/*.jsonl"), recursive=True)
sub = {}
for fi, f in enumerate(files):
    sub[fi] = "/subagents/" in f
    for line in open(f, errors="ignore"):
        is_tool = '"tool_use"' in line
        if not is_tool and '"human"' not in line:
            continue
        try:
            d = json.loads(line)
            t = datetime.datetime.fromisoformat(d.get("timestamp").replace("Z", "+00:00")).astimezone()
        except Exception:
            continue
        if d.get("type") == "user" and (d.get("origin") or {}).get("kind") == "human":
            human[fi] += 1
            continue
        m = (d.get("message") or {}).get("content")
        if d.get("type") != "assistant" or not isinstance(m, list):
            continue
        for b in m:
            if not (isinstance(b, dict) and b.get("type") == "tool_use") or b.get("id") in seen:
                continue
            seen.add(b.get("id"))
            hid = zlib.crc32(str(b.get("id")).encode())
            day_all[t.date()] ^= hid
            seen_t.append((t, hid))
            n = b.get("name", ""); inp = b.get("input") or {}
            if n == "Write" or n in EDITS:                                   # 順番1：ファイルを書く・直す
                p = str(inp.get("file_path" if n == "Write" else EDITS[n], ""))
                if any(x in p for x in EXCLUDE):
                    continue
                if n == "Write":
                    ops.append((t, fi, "W", cat_of(p), len(str(inp.get("content", ""))), p))
                else:
                    ops.append((t, fi, "H", cat_of(p), 0.25, ""))
            elif n == "Bash":                                                # 順番2：コマンド
                c = str(inp.get("command", ""))
                k = "クリエイティブ制作" if CRE.search(c) else "データ集計・分析" if DATA.search(c) else None
                if k:
                    ops.append((t, fi, "U", k, 1, ""))
            elif n.startswith("mcp__") and not n.startswith("mcp__ccd_"):    # 順番3：外部サービスの道具
                last = n.split("__")[-1]
                if BROWSER.search(n):
                    ops.append((t, fi, "H", "オペレーション", 15 / 3600, ""))
                elif SHEETW.search(last):
                    ops.append((t, fi, "U", "データ集計・分析", 1, ""))
                elif WRITEW.search(last):
                    ops.append((t, fi, "H", "オペレーション", 0.05, ""))
            elif n in RES:                                                   # 順番4：リサーチ
                ops.append((t, fi, "H", "リサーチ", RES[n] / 60, ""))
            # 順番5：それ以外は数えない

def who_of(fi):
    return "AI 間の委任" if sub[fi] else ("人の直接指示" if human[fi] else "AI の自律実行")

def total(rows, byday=None):
    """rows を集計して {(区分, 動き方): 時間} を返す。同じパスの Write は最大の1回、コマンドは1会話×1区分で1件。
    byday を渡すと、同じ時間を日ごとにも入れる（Write は最大の1回を書いた日、コマンドはその件の最初の日）。"""
    out = collections.Counter(); W = {}; U = {}
    def add(k, fi, h, t):
        out[(k, who_of(fi))] += h
        if byday is not None:
            byday[t.date()][(k, who_of(fi))] += h
    for t, fi, kind, k, v, p in rows:
        if kind == "H":
            add(k, fi, v, t)
        elif kind == "W":
            if p not in W or v >= W[p][0]:
                W[p] = (v, k, fi, t)
        else:
            n0, t0 = U.get((fi, k), (0, t))
            U[(fi, k)] = (n0 + v, min(t0, t))
    for p, (n, k, fi, t) in W.items():
        add(k, fi, write_h(n, os.path.splitext(p)[1].lower()), t)
    for (fi, k), (n, t) in U.items():
        add(k, fi, unit_h(n), t)
    return out

def show(out):
    cats = collections.Counter(); whos = collections.Counter()
    for (k, w), h in out.items():
        cats[k] += h; whos[w] += h
    tot = sum(out.values())
    n = round(1 + tot / 160, 1)
    return {"合計_h": round(tot, 1), "人力": n, "AIの人数": round(n - 1, 1),
            "称号": "相棒つき" if n < 2 else "ひとりチーム" if n < 5 else "ひとり課" if n < 10 else "ひとり部署" if n < 30 else "ひとり会社",
            "何の仕事か_人": {k: round(cats[k] / 160, 1) for k in ("ドキュメント作成", "データ集計・分析", "開発・実装", "クリエイティブ制作", "オペレーション", "リサーチ", "その他")},
            "どう動いたか_人": {k: round(whos[k] / 160, 1) for k in ("人の直接指示", "AI の自律実行", "AI 間の委任")},
            "何の仕事か_h": {k: round(v, 1) for k, v in cats.most_common()},
            "どう動いたか_h": {k: round(v, 1) for k, v in whos.most_common()}}

if not any(CUT <= o[0] < END for o in ops):        # 先月に数える記録が無い（今月から使い始めた人）→ 今月の1日から今まで
    PART = True; CUT = END; END = NOW + datetime.timedelta(seconds=1)
MO = CUT.strftime("%Y-%m")
import calendar
DM = calendar.monthrange(CUT.year, CUT.month)[1]
grid = [[0] * 24 for _ in range(DM)]
for t, hid in seen_t:
    if CUT <= t < END:
        day_win[t.date()] ^= hid; grid[t.day - 1][t.hour] += 1
wdays = collections.defaultdict(collections.Counter); mdays = collections.defaultdict(collections.Counter)
res = {"定義": "v1.2", "実行日時": NOW.strftime("%Y-%m-%d %H:%M"),
       "対象の月": "%d年%d月" % (CUT.year, CUT.month) + ("（途中。1日から今まで）" if PART else ""),
       "今回の結果": show(total([o for o in ops if CUT <= o[0] < END], wdays)), "月ごと": {}}
months = sorted(m for m in {o[0].strftime("%Y-%m") for o in ops} if m <= MO)   # 量る月まで（始まったばかりの今月は入れない）
for mo in months:
    s = show(total([o for o in ops if o[0].strftime("%Y-%m") == mo], mdays))
    res["月ごと"][mo] = {"合計_h": s["合計_h"], "人力": s["人力"]}
res["月の動き"] = {"操作の数": sum(map(sum, grid))}
# ---- 結果コード：結果ページ（動くカード）に渡す数字だけを1行にまとめたもの。会話の中身・ファイル名は入らない
import base64
nz = sorted(v for col in grid for v in col if v)
q = [nz[int(len(nz) * k)] for k in (.25, .5, .75)] if nz else [1, 1, 1]
lv = "".join(str(0 if v == 0 else 1 + sum(v >= x for x in q)) for col in grid for v in col)   # 日×時刻の濃さ（0〜4）
x = res["今回の結果"]
code = {"v": "1.0", "d": NOW.strftime("%Y-%m-%d"), "h": x["合計_h"], "p": x["人力"], "c": list(x["何の仕事か_人"].values()), "w": list(x["どう動いたか_人"].values()),
        "m": [[k, v["人力"]] for k, v in res["月ごと"].items()][-6:], "n": res["月の動き"]["操作の数"], "g": lv, "mo": MO, "dm": DM, "pt": int(PART),
        # 複数のパソコンを足すための、時間の値（区分・動き方・月ごと）
        "ch": [x["何の仕事か_h"].get(k, 0) for k in x["何の仕事か_人"]], "wh": [x["どう動いたか_h"].get(k, 0) for k in x["どう動いたか_人"]],
        "mh": [[k, v["合計_h"]] for k, v in res["月ごと"].items()][-6:]}
# 日ごとの値（複数のパソコンを足すとき、同じ日の同じ記録を1回だけ数えるため）。日は 2020-01-01 からの日数、時間は 0.01時間きざみ、どれも36進数
def b36(n):
    n = int(n); d = "0123456789abcdefghijklmnopqrstuvwxyz"; o = ""
    while True:
        o = d[n % 36] + o; n //= 36
        if not n:
            return o
E0 = datetime.date(2020, 1, 1); CK = list(x["何の仕事か_人"]); WK = list(x["どう動いたか_人"]); M6 = set(list(res["月ごと"])[-6:])
code["wd"] = ";".join(b36((d - E0).days) + ":" + b36(day_win[d]) + ":" + ".".join(b36(round(sum(h for (k, w), h in v.items() if k == c) * 100)) for c in CK) + "." + ".".join(b36(round(sum(h for (k, w), h in v.items() if w == c) * 100)) for c in WK) for d, v in sorted(wdays.items()))
code["md"] = ";".join(b36((d - E0).days) + ":" + b36(day_all[d]) + ":" + b36(round(sum(v.values()) * 100)) for d, v in sorted(mdays.items()) if d.strftime("%Y-%m") in M6)
code["k"] = sum(map(ord, code["g"] + code["wd"] + code["md"])) % 1000000      # 写しまちがいを見つけるための数

# ======== ここから v1.1：作った成果物を「対外デリバリー・社内活用・未活用」に分ける（N人力の計算は上のままで変えない）
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1.*?\n\2[ \t]*(?=\n|$)", re.S)
QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", re.S)
HEAD = r"(?:^|[;&|\n(])\s*(?:\w+=\S*\s+)*"
# 表F：本番に出すコマンド（コマンドの先頭にあるものだけ。文章の中の語は数えない）
DEPLOY = re.compile(HEAD + r"(?:(?:npx|bunx|pnpm\s+dlx)\s+(?:-\S+\s+)*)?(?:wrangler\s+(?:pages\s+)?(?:deploy|publish)\b|vercel\s+(?:deploy|--prod)\b|netlify\s+deploy\b|firebase\s+deploy\b|(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?(?:deploy|publish)\b|(?:\S*python3?\s+|node\s+|bash\s+|sh\s+|\./)(?:\S*/)?deploy\.(?:py|sh|js|mjs)\b)[^\n;&|]*")
PUSH = re.compile(HEAD + r"git\s+(?:-C\s+(\S+)\s+)?push\b[^\n;&|]*")
# 表G：ファイルを外に渡すコマンド（同じ1文にファイル名があるものだけ）
UPLOAD = re.compile(HEAD + r"(?:\S*python3?\s+|node\s+|bash\s+|sh\s+)?(?:\S*(?:upload|publish)\S*\.(?:py|js|mjs|sh)\b|curl\b(?=[^\n;&|]*\s(?:-F|--form|-T|--upload-file)\b)|gws\s+drive\s+(?:\+upload|files\s+create)|gh\s+release\s+(?:create|upload)|rclone\s+copy|aws\s+s3\s+(?:cp|sync))[^\n;|]*")
OUTTOOL = re.compile(r"publish_files|file_upload|upload_file|upload_asset", re.I)
CD = re.compile(r"(?:^|[;&|\n(])\s*cd\s+(\"[^\"]*\"|'[^']*'|[^\s;&|]+)")
FNAME = re.compile(r"[^\s/\"'=:@<>|;&(){}\[\],\\]+\.[A-Za-z0-9]{2,5}\b")
GID = re.compile(r"(?<![\w-])[\w-]{44}(?![\w-])")
MADE = {e for e, k in EXT.items() if k in ("クリエイティブ制作", "データ集計・分析")}

def names(s):                 # 名前で突き合わせるのは、拡張子の前が8文字以上のものだけ（out.mp4 や index.html の取り違えを防ぐ）
    return {x for x in FNAME.findall(s) if len(os.path.splitext(x)[0]) >= 8 and not set(x) & set("*$?") and os.path.splitext(x)[1].lower() in EXT}

def paths_in(o):
    if isinstance(o, dict):
        for v in o.values(): yield from paths_in(v)
    elif isinstance(o, list):
        for v in o: yield from paths_in(v)
    elif isinstance(o, str) and o.startswith("/") and "\n" not in o: yield o

def outs(n, i):               # ブラウザの操作は、まとめて呼ばれた中身も見る
    if OUTTOOL.search(n): yield from paths_in(i)
    if n.endswith("batch"):
        for a in i.get("actions") or []:
            if isinstance(a, dict) and OUTTOOL.search(str(a.get("name", ""))): yield from paths_in(a.get("input"))

def scan(f):
    if os.path.getmtime(f) < CUT.timestamp(): return []
    s = f.split("/subagents/")[0].removesuffix(".jsonl"); r = []; bad = set()
    for line in open(f, errors="ignore"):
        if '"tool_use"' not in line and '"is_error":true' not in line: continue
        try:
            d = json.loads(line); t = datetime.datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).astimezone()
        except Exception: continue
        m = (d.get("message") or {}).get("content")
        if not isinstance(m, list): continue
        for b in m:
            if not isinstance(b, dict): continue
            if b.get("type") == "tool_result" and b.get("is_error"): bad.add(b.get("tool_use_id"))
            if b.get("type") != "tool_use" or d.get("type") != "assistant" or not CUT <= t < END: continue
            n = b.get("name", ""); i = b.get("input") or {}; e = dict(id=b.get("id"), t=t, s=s, f=f, n=n)
            if n == "Write" or n in EDITS:
                e.update(p=str(i.get("file_path" if n == "Write" else EDITS[n], "")), size=len(str(i.get("content", ""))) if n == "Write" else None)
            elif n in RES: e.update(r=str(i.get("file_path", "")))
            elif n == "Bash":
                c0 = str(i.get("command", "")); c = HEREDOC.sub(" ", c0); q = QUOTED.sub(lambda m: "Q" * len(m.group()), c)
                e["k"] = "クリエイティブ制作" if CRE.search(c0) else "データ集計・分析" if DATA.search(c0) else None
                e["names"] = names(c); e["gid"] = set(GID.findall(c)); e["dep"] = []; e["push"] = []; e["up"] = set()
                def where(pos, given=None):
                    g = given or ([x.group(1) for x in CD.finditer(c[:pos + 1])] or [None])[-1]
                    cwd = d.get("cwd") or ""
                    return os.path.normpath(os.path.join(cwd, os.path.expanduser(g.strip("\"'").replace("$HOME", "~")))) if g else cwd
                for x in DEPLOY.finditer(q):
                    if not re.search(r"--dry-run|--help|--check", x.group()): e["dep"].append(where(x.start()))
                for x in PUSH.finditer(q):
                    if "--dry-run" not in x.group(): e["push"].append(where(x.start(), x.group(1)))
                for x in UPLOAD.finditer(q):      # 変数でファイルを指しているときは、同じコマンド全体のファイル名を見る。道具そのものの名前は除く
                    y = c[x.start():x.end()]; tool = {z for z in names(y) if re.search(r"upload|publish", z, re.I) and os.path.splitext(z)[1] in (".py", ".js", ".mjs", ".sh")}
                    e["up"] |= (names(y) | ({z for z in names(c) if cat_of(z) != "開発・実装" or z.endswith((".html", ".htm"))} if "$" in y else set())) - tool
            elif n.startswith("mcp__"):
                l = n.split("__")[-1]; o = list(outs(n, i))
                if o: e["outp"] = o
                if BROWSER.search(n): e["h"] = 15 / 3600
                elif n.startswith("mcp__ccd_"): pass
                elif SHEETW.search(l): e["k"] = "データ集計・分析"; e["gid"] = set(GID.findall(str(i)))
                elif WRITEW.search(l): e["h"] = 0.05
                else: e["gid"] = set(GID.findall(str(i)))
            r.append(e)
    for e in r: e["bad"] = e["id"] in bad
    return r

ROOT = {}
def root(p):
    if p in ROOT: return ROOT[p]
    x = p
    while x and x != "/" and not os.path.exists(os.path.join(x, ".git")): x = os.path.dirname(x)
    ROOT[p] = x if x and x != "/" else None
    return ROOT[p]
AUTO = {}
def auto(r):                  # git に上げると自動で公開される設定があるか
    if r not in AUTO:
        AUTO[r] = any(os.path.exists(os.path.join(r, x)) for x in ("vercel.json", ".vercel", "netlify.toml")) or any("deploy" in open(w, errors="ignore").read().lower() for w in glob.glob(os.path.join(r, ".github/workflows/*.y*ml")))
    return AUTO[r]

E = {}
for f in files:
    for e in scan(f):
        E.setdefault(e["id"], e)      # 同じ操作は、上と同じく最初に見つけた1回だけ
E = E.values()
A = {}; means = collections.Counter(); use = collections.defaultdict(list); out = collections.defaultdict(list); dep = {}; push = {}
for e in E:
    t, s = e["t"], e["s"]
    if "p" in e:
        p = e["p"]
        use[p].append((t, s))
        if not any(x in p for x in EXCLUDE):
            a = A.setdefault(("file", p), dict(k=cat_of(p), w=None, ed=0, t=t, s=s, keys={p} | names(os.path.basename(p))))
            if t < a["t"]: a["t"], a["s"] = t, s
            if e["size"] is None: a["ed"] += 1
            else: a["w"] = max(a["w"] or 0, e["size"])
    if e["n"] in RES:
        means["リサーチ"] += RES[e["n"]] / 60
        if e["r"]: use[e["r"]].append((t, s))
    if e.get("h"): means["オペレーション"] += e["h"]
    for x in e.get("names", set()) | e.get("gid", set()): use[x].append((t, s))
    if e.get("k"):
        a = A.setdefault(("cmd", e["f"], e["k"]), dict(k=e["k"], n=0, t=t, s=s, keys=set()))
        a["n"] += 1; a["t"] = min(a["t"], t)
        a["keys"] |= {x for x in e.get("names", ()) if os.path.splitext(x)[1].lower() in MADE} | e.get("gid", set())
    if not e["bad"]:
        for x in e.get("outp", ()): out[x].append(t); [out[y].append(t) for y in names(os.path.basename(x))]
        for x in e.get("up", ()): out[x].append(t)
        for x in e.get("dep", ()):
            r = root(x)
            if r: dep[r] = max(t, dep.get(r, t))
        for x in e.get("push", ()):
            r = root(x)
            if r: push[r] = max(t, push.get(r, t))
for r, t in push.items():
    if auto(r): dep[r] = max(t, dep.get(r, t))
H = collections.defaultdict(collections.Counter); N = collections.Counter(); why = collections.Counter()
for key, a in A.items():
    if key[0] == "file":
        ext = os.path.splitext(key[1])[1].lower(); h = (write_h(a["w"], ext) if a["w"] is not None else 0) + a["ed"] * .25; r = root(os.path.dirname(key[1]))
    else: ext = ""; h = unit_h(a["n"]); r = None
    if any(t >= a["t"] for k in a["keys"] for t in out.get(k, ())): lv, y = "対外デリバリー", "渡した・上げた"
    elif r and dep.get(r) and dep[r] >= a["t"] and ext not in (".md", ".txt"): lv, y = "対外デリバリー", "本番に出した"
    elif any(t > a["t"] and s != a["s"] for k in a["keys"] for t, s in use.get(k, ())): lv, y = "社内活用", "別の会話で使った"
    elif r and push.get(r) and push[r] >= a["t"]: lv, y = "社内活用", "git に上げた"
    else: lv, y = "未活用", ""
    H[lv][a["k"]] += h; N[lv] += 1; why[y or lv] += h
O = [sum(H[l].values()) for l in ("対外デリバリー", "社内活用", "未活用")]
code["v"] = "1.2"; code["o"] = [round(v, 1) for v in O]
res["定義"] = "v1.2"
res["今回の結果"]["有効稼働"] = {"有効稼働_人": round((O[0] + O[1]) / 160, 1), "有効稼働率_%": round((O[0] + O[1]) / sum(O) * 100) if sum(O) else 0, "作った成果物_人": round(sum(O) / 160, 1),
                          "内訳_人": {l: round(v / 160, 1) for l, v in zip(("対外デリバリー", "社内活用", "未活用"), O)}}

res["結果コード"] = base64.urlsafe_b64encode(json.dumps(code, separators=(",", ":")).encode()).decode().rstrip("=")
# ======== ここから下は表示だけ（数え方には関わらない）
# 結果のカードのアドレスを出し、ブラウザで開く。数字はアドレスの # のうしろに入るので、サーバーには届かない。
# ブラウザを開きたくないときは、環境変数 NINRIKI_NO_OPEN=1 を付けて実行する。
# NINRIKI_HOSTS があるときだけ、そこに書かれたパソコンに ssh で入り、その中で同じ診断を動かして、結果コード（数字だけ）を受け取る。
# 足し算はカードのページがする（同じ日の同じ記録は1回だけ数える）。パスワードは聞かない。つながらないパソコンは飛ばす。
codes = [res["結果コード"]]
hosts = [h for h in re.split(r"[,\s]+", os.environ.get("NINRIKI_HOSTS", "")) if h]
if hosts:
    import subprocess
    res["ほかのパソコン"] = {}
    for h in hosts:
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@-]*", h):
            res["ほかのパソコン"][h] = "名前を読めなかった"; continue
        try:
            # 指紋を確かめて実行したとき（_NINRIKI_SRC がある）は、その同じ中身を向こうに渡して動かす。無いときだけ、向こうで取りに行く
            me = globals().get("_NINRIKI_SRC")
            o = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", h,
                                "NINRIKI_NO_OPEN=1 python3 -" if me else "curl -fsSL https://fdebank.jp/ninriki/ninriki.py | NINRIKI_NO_OPEN=1 python3 -"],
                               input=me, capture_output=True, timeout=1800)
            r2 = json.loads(o.stdout.decode("utf-8", "ignore").strip().splitlines()[-1])
            codes.append(r2["結果コード"])
            res["ほかのパソコン"][h] = {"人力": r2["今回の結果"]["人力"], "称号": r2["今回の結果"]["称号"]}
        except Exception:
            res["ほかのパソコン"][h] = "診断できなかった（つながらない、または Python か記録が無い）"
    res["足したパソコンの数"] = len(codes)
res["結果ページ"] = "https://fdebank.jp/ninriki/result/#" + ".".join(codes)
res["ブラウザ"] = "開かない設定"
if not os.environ.get("NINRIKI_NO_OPEN"):
    try:
        import webbrowser
        res["ブラウザ"] = "開いた" if webbrowser.open(res["結果ページ"]) else "開けなかった"
    except Exception:
        res["ブラウザ"] = "開けなかった"
print(json.dumps(res, ensure_ascii=False))
