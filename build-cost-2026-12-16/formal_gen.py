#!/usr/bin/env python3
"""Generator BARU hill-climb formal TFDS-v3 (commit bc758e793316).
Bukan generator lama. Semua gerbang formal ditegakkan by-construction
dan divalidasi ulang dari teks + AST:
- lebar per-stream: i300 bv8; i301-303,i309-312 bv24; i304,305,313,314 bv64;
  i306-308 bv384; output o300 bv8, o303,o304,o307 bv24
- arith bebas hanya di bv24; bv64 hanya linear/bitwise; bv384 hanya =/!= (<=2)
- mul/div/mod wajib satu operand literal daun; pembagi konstanta positif
- mul<=4 divmod<=4 arith<=24 leaves=4 outputs=4 product=16
- cond cmps=18 (6/guard) guard nonlinear=0 byte<=2048 nodes<=200 (approx konservatif)
"""
import copy, hashlib, json, random, re, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = "python3"
RUNNER = str(HERE / "run_one.py")

WIDTHS = {}
WIDTHS["i300"] = 8
for n in (301,302,303,309,310,311,312): WIDTHS[f"i{n}"] = 24
for n in (304,305,313,314): WIDTHS[f"i{n}"] = 64
for n in (306,307,308): WIDTHS[f"i{n}"] = 384
WIDTHS.update({"o300":8,"o303":24,"o304":24,"o307":24})
BV24 = [f"i{n}" for n in (301,302,303,309,310,311,312)]
BV64 = [f"i{n}" for n in (304,305,313,314)]
BV384 = [f"i{n}" for n in (306,307,308)]
OUTPUTS = ["o300","o303","o304","o307"]
LINEAR = ["+","-","&","|","^"]
CMP = ["<","<=",">",">=","!=","="]

# AST: ["in",name] ["lit",val,width] ["bin",op,l,r]
def render(e):
    if e[0] == "in": return f"{e[1]}[t]:bv[{WIDTHS[e[1]]}]"
    if e[0] == "lit": return "{%d}:bv[%d]" % (e[1], e[2])
    return f"({render(e[2])} {e[1]} {render(e[3])})"

def count_ops(e, c=None):
    if c is None: c = {"arith":0,"mul":0,"divmod":0,"nodes":0}
    c["nodes"] += 1
    if e[0] == "bin":
        c["arith"] += 1
        if e[1] == "*": c["mul"] += 1
        if e[1] in "/%": c["divmod"] += 1
        count_ops(e[2], c); count_ops(e[3], c)
    return c

def rand_lit(rng, w, kind="any"):
    if kind == "divisor":
        return rng.choice([3,5,7,11,13,97,255,4095,65535,8388607,16777201,
                           rng.randrange(2, 1<<24) | 1, rng.randrange(2, 100000)])
    if kind == "mul":
        return rng.choice([(1<<24)-1,(1<<24)-3,10144193,16777213,8388607,
                           rng.randrange(1<<23, 1<<24) | 1,
                           rng.randrange(3, 1<<24) | 1])
    r = rng.random()
    if r < 0.5: return rng.randrange(0, 1<<w)
    if r < 0.75: return rng.choice([x for x in [0,1,97,255,4095,65535,(1<<w)-1,(1<<w)-3] if 0 <= x < (1<<w)])
    return rng.randrange(0, 1<<min(w,24))

def atom24(rng):
    if rng.random() < 0.8: return ["in", rng.choice(BV24)]
    return ["lit", rand_lit(rng,24), 24]

def expr24(rng, mul, divmod, linear):
    """Pohon bv24 dengan tepat mul/divmod/linear op. Nonlinear literal-operand."""
    ops = (["*"]*mul + [rng.choice(["/","%"]) for _ in range(divmod)]
           + [rng.choice(LINEAR) for _ in range(linear)])
    rng.shuffle(ops)
    def build(ops):
        if not ops: return atom24(rng)
        op, rest = ops[0], ops[1:]
        if op == "*":
            lit = ["lit", rand_lit(rng,24,"mul"), 24]
            sub = build(rest)
            return ["bin","*",lit,sub] if rng.random()<0.5 else ["bin","*",sub,lit]
        if op in "/%":
            return ["bin",op,build(rest),["lit",rand_lit(rng,24,"divisor"),24]]
        # linear: bagi sisa op ke dua subpohon
        k = rng.randrange(0, len(rest)+1)
        return ["bin",op,build(rest[:k]),build(rest[k:])]
    return build(ops)

def guard_expr(rng, width, linear_ops):
    names = {8:["i300"],24:BV24,64:BV64}[width]
    if linear_ops == 0:
        return ["in", rng.choice(names)] if rng.random()<0.85 else ["lit",rand_lit(rng,width),width]
    op = rng.choice(LINEAR)
    k = rng.randrange(0, linear_ops)  # sisa linear_ops-1 dibagi
    left = guard_expr(rng, width, k)
    right = guard_expr(rng, width, linear_ops-1-k)
    return ["bin",op,left,right]

def make_guard(rng, arith_budget, bv384_budget):
    cmps = []
    # distribusi arith guard ke 6 cmp
    alloc = [0]*6
    for _ in range(arith_budget): alloc[rng.randrange(6)] += 1
    for i in range(6):
        r = rng.random()
        if bv384_budget > 0 and r < 0.10:
            bv384_budget -= 1
            a = ["in", rng.choice(BV384)]
            b = ["in", rng.choice(BV384)] if rng.random()<0.6 else ["lit",rand_lit(rng,384),384]
            cmps.append([rng.choice(["=","!="]), a, b])
            # arith alloc slot ini dibuang (bv384 tanpa arith) -> pindah ke slot lain nanti tidak; kurangi total
            alloc[i] = 0
            continue
        width = 24 if r < 0.78 else (64 if r < 0.93 else 8)
        a = guard_expr(rng, width, alloc[i])
        # sisi kanan: atom/lit se-lebar, kadang ekspresi 0-op
        names = {8:["i300"],24:BV24,64:BV64}[width]
        b = ["in", rng.choice(names)] if rng.random()<0.45 else ["lit",rand_lit(rng,width),width]
        cmps.append([rng.choice(CMP), a, b])
    return cmps, bv384_budget

def make_genome(rng):
    guard_arith_each = rng.choice([2,3,3,4,4,5])
    leaf_linear_total = 24 - 3*guard_arith_each - 8  # mul4+divmod4=8
    if leaf_linear_total < 0: leaf_linear_total = 0
    # konsentrasi nonlinear: semua leaf0 / split 2 leaf / split 3 leaf
    mode = rng.random()
    if mode < 0.55: leaf_nonlin = [(4,4),(0,0),(0,0),(0,0)]
    elif mode < 0.85: leaf_nonlin = [(2,2),(2,2),(0,0),(0,0)]
    else: leaf_nonlin = [(2,1),(1,2),(1,1),(0,0)]
    # linear daun mengikuti leaf nonlinear
    leaf_lin = [0,0,0,0]
    active = [i for i,(m,d) in enumerate(leaf_nonlin) if m+d>0] or [0]
    for _ in range(leaf_linear_total): leaf_lin[rng.choice(active)] += 1
    guards = []
    b384 = rng.choice([0,1,2,2])
    for _ in range(3):
        g, b384 = make_guard(rng, guard_arith_each, b384)
        guards.append(g)
    leaves = []
    for li in range(4):
        m, d = leaf_nonlin[li]
        # bagi nonlinear+linear ke 3 output bv24
        outs = []
        # alokasi per output
        ma = [0,0,0]; da=[0,0,0]; la=[0,0,0]
        for _ in range(m): ma[rng.randrange(3)] += 1
        for _ in range(d): da[rng.randrange(3)] += 1
        for _ in range(leaf_lin[li]): la[rng.randrange(3)] += 1
        for oi in range(3):
            if ma[oi]+da[oi]+la[oi] == 0:
                outs.append(["in", rng.choice(BV24)])
            else:
                outs.append(expr24(rng, ma[oi], da[oi], la[oi]))
        leaves.append(outs)
    return {"guards":guards, "leaves":leaves}

def genome_text(g):
    def guard_text(cmps):
        return "(" + " && ".join(f"({render(a)} {op} {render(b)})" for op,a,b in cmps) + ")"
    def leaf_text(outs):
        parts = ["o300[t]:bv[8] = {1}:bv[8]"]
        for name, e in zip(OUTPUTS[1:], outs):
            parts.append(f"{name}[t]:bv[24] = {render(e)}")
        return "(" + " && ".join(parts) + ")"
    t = leaf_text(g["leaves"][3])
    for i in (2,1,0):
        t = f"({guard_text(g['guards'][i])} ? {leaf_text(g['leaves'][i])} : {t})"
    return f"always {t}."

def validate(g, text):
    errs = []
    if len(text.encode()) > 2048: errs.append("byte")
    # lebar dari teks
    for name, w in re.findall(r"([io]\d+)\[t\]:bv\[(\d+)\]", text):
        if WIDTHS.get(name) != int(w): errs.append(f"width {name} {w}")
    for val, w in re.findall(r"\{(\d+)\}:bv\[(\d+)\]", text):
        if int(val) >= (1 << int(w)): errs.append("lit-overflow")
    total = {"arith":0,"mul":0,"divmod":0,"nodes":0}
    cond = 0; b384 = 0
    def check_expr(e, in_guard):
        nonlocal b384
        if e[0] == "bin":
            if in_guard and e[1] in "*/%": errs.append("guard-nonlinear")
            if e[1] in "*/%":
                l, r = e[2], e[3]
                if l[0] != "lit" and r[0] != "lit": errs.append("nonlinear-no-literal")
                if e[1] in "/%" and not (r[0]=="lit" and r[1] > 0): errs.append("divisor")
            # bv64/bv384 nonlinear: atom lebar
            check_expr(e[2], in_guard); check_expr(e[3], in_guard)
    for cmps in g["guards"]:
        if len(cmps) > 12: errs.append("guard-cmps")
        cond += len(cmps)
        for op,a,b in cmps:
            for e in (a,b):
                c = count_ops(e)
                for k in total: total[k] += c[k]
                check_expr(e, True)
            # lebar cmp
            def width_of(e):
                if e[0]=="in": return WIDTHS[e[1]]
                if e[0]=="lit": return e[2]
                return width_of(e[2])
            if width_of(a) != width_of(b): errs.append("cmp-width")
            if width_of(a) == 384:
                b384 += 1
                if op not in ("=","!="): errs.append("bv384-op")
    if cond > 18: errs.append("cond")
    if b384 > 2: errs.append("bv384-count")
    if len(g["leaves"]) != 4: errs.append("leaves")
    for outs in g["leaves"]:
        if len(outs) != 3: errs.append("outputs")
        for e in outs:
            c = count_ops(e)
            for k in total: total[k] += c[k]
            check_expr(e, False)
    # nodes approx konservatif: AST nodes + cmp + && + ?: + assignments + always
    nodes = total["nodes"] + cond + 27 + 6 + 16 + 1
    if total["mul"] > 4: errs.append("mul")
    if total["divmod"] > 4: errs.append("divmod")
    if total["arith"] > 24: errs.append("arith")
    if nodes > 200: errs.append(f"nodes {nodes}")
    # cross-check teks arith
    single_amp = text.count("&") - 2*text.count("&&")
    text_arith = single_amp + sum(text.count(ch) for ch in "|^+-%") + text.count("*") + text.count("/")
    if text_arith != total["arith"]: errs.append(f"text-arith {text_arith}!={total['arith']}")
    return errs, {**total, "cond_cmps":cond, "bv384_cmps":b384, "nodes_approx":nodes,
                  "byte":len(text.encode()), "leaves":4, "outputs":4, "product":16}

def run_build(text, timeout=20):
    t0 = time.time()
    try:
        p = subprocess.run([PY, RUNNER], input=text, capture_output=True,
                           text=True, timeout=timeout)
        wall = time.time()-t0
        out = p.stdout.strip().splitlines()
        line = out[0] if out else ""
        m = re.match(r"([\d.]+) tref_before=(\d+) tref_after=(\d+) tref_delta=(\d+) RESULT (.*)", line)
        if m:
            return {"dt":float(m.group(1)), "wall":wall, "tref_delta":int(m.group(4)),
                    "result":m.group(5), "rc":p.returncode}
        return {"dt":wall, "wall":wall, "tref_delta":None, "result":line[:200],
                "stderr":p.stderr[-300:], "rc":p.returncode}
    except subprocess.TimeoutExpired:
        return {"dt":timeout, "wall":time.time()-t0, "tref_delta":None,
                "result":f"TIMEOUT>{timeout}s", "censored":True}

def all_nodes(g):
    """(path, node) untuk mutasi; path = tuple indeks ke struktur genome."""
    out = []
    def walk(e, path):
        out.append((path, e))
        if e[0] == "bin":
            walk(e[2], path+(2,)); walk(e[3], path+(3,))
    for gi, cmps in enumerate(g["guards"]):
        for ci,(op,a,b) in enumerate(cmps):
            walk(a, ("guards",gi,ci,1)); walk(b, ("guards",gi,ci,2))
    for li, outs in enumerate(g["leaves"]):
        for oi, e in enumerate(outs):
            walk(e, ("leaves",li,oi))
    return out

def get_path(g, path):
    cur = g
    for p in path: cur = cur[p]
    return cur

def set_path(g, path, val):
    cur = g
    for p in path[:-1]: cur = cur[p]
    cur[path[-1]] = val

def mutate(rng, g):
    g = copy.deepcopy(g)
    kind = rng.random()
    if kind < 0.12:
        # ganti operator comparison
        gi = rng.randrange(3); ci = rng.randrange(6)
        cmp_node = g["guards"][gi][ci]
        # bv384 hanya =/!=
        a = cmp_node[1]
        w = WIDTHS[a[1]] if a[0]=="in" else (a[2] if a[0]=="lit" else 24)
        cmp_node[0] = rng.choice(["=","!="]) if w==384 else rng.choice(CMP)
        return g
    nodes = all_nodes(g)
    path, node = rng.choice(nodes)
    if node[0] == "lit":
        w = node[2]
        # jaga divisor positif: cek parent tidak mudah; nilai >=2 aman untuk semua peran
        node[1] = max(2, rand_lit(rng, w)) if rng.random()<0.7 else max(2, node[1] ^ rng.randrange(1, 1<<min(w,20)))
        if node[1] >= (1<<w): node[1] %= (1<<w)
        if node[1] < 2: node[1] = 3
    elif node[0] == "in":
        w = WIDTHS[node[1]]
        same = [n for n,ww in WIDTHS.items() if ww==w and n.startswith("i")]
        node[1] = rng.choice(same)
    elif node[0] == "bin":
        if node[1] in LINEAR:
            node[1] = rng.choice(LINEAR)
        elif node[1] in "/%":
            node[1] = rng.choice(["/","%"])
        # mul tetap mul (jaga counter)
    return g

if __name__ == "__main__":
    rng = random.Random(1)
    for i in range(5):
        g = make_genome(rng); t = genome_text(g)
        errs, stats = validate(g, t)
        print(i, errs, stats)
