#!/usr/bin/env python3
"""Driver: sequential trials, randomized order after round 1 (seed recorded).
Per-trial timeout; partial facts retained. Appends one JSON line per trial."""
import json, os, random, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
PY = "/home/hatch/workspace/audit-tau/venv314-twonode/bin/python"
SEED = 20261210
# (mode, n, reps, timeout_s)
PLAN = [("cold",1,5,180),("cold",2,5,180),("cold",4,5,240),("cold",8,4,360),
        ("cold",12,2,700),("cold",16,1,1500),("cold",24,1,480),
        ("warm",1,3,240),("warm",2,3,240),("warm",4,3,360),
        ("warm",8,2,600),("warm",12,1,1200)]
trials = []
for mode, n, reps, to in PLAN:
    for r in range(reps): trials.append({"mode":mode,"n":n,"rep":r,"timeout":to})
# round 1: first rep of each (mode,n) ascending; rest shuffled
first = [t for t in trials if t["rep"]==0]
rest = [t for t in trials if t["rep"]>0]
random.Random(SEED).shuffle(rest)
order = first + rest
log = open(os.path.join(HERE,"trials.jsonl"),"a")
print(f"PLAN {len(order)} trials seed={SEED}", flush=True)
for i,t in enumerate(order):
    name = f"{t['mode']}-n{t['n']}-r{t['rep']}"
    out = os.path.join(HERE,"trials",name+".json")
    if os.path.exists(out):
        try:
            if json.load(open(out)).get("complete"): print("SKIP done",name,flush=True); continue
        except Exception: pass
    t0=time.time(); status="ok"
    try:
        p = subprocess.run([PY, os.path.join(HERE,"pop_worker.py"),"--n",str(t["n"]),
                            "--mode",t["mode"],"--out",out],
                           timeout=t["timeout"], capture_output=True, text=True)
        status = f"exit{p.returncode}"
        tail = (p.stdout+p.stderr).strip().splitlines()[-3:]
    except subprocess.TimeoutExpired:
        status="timeout"; tail=[]
    rec = {"trial":name,"mode":t["mode"],"n":t["n"],"rep":t["rep"],
           "timeout_s":t["timeout"],"status":status,
           "driver_wall_s":round(time.time()-t0,2),
           "load_after":[round(x,2) for x in os.getloadavg()],
           "started_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(t0)),
           "tail":tail}
    log.write(json.dumps(rec)+"\n"); log.flush()
    print(f"[{i+1}/{len(order)}] {name} {status} {rec['driver_wall_s']}s load={rec['load_after']}",flush=True)
print("ALL DONE",flush=True)
