import sys, time
sys.path.insert(0, '<tau-testnet-checkout>')
import tau_native
m = tau_native.load_tau_module()
spec = sys.stdin.read()
before = m.tref_count()
t = time.time()
r = m.get_interpreter(spec)
dt = time.time() - t
after = m.tref_count()
s = str(r).splitlines()[0] if str(r) else ''
print(f"{dt:.4f} tref_before={before} tref_after={after} tref_delta={after-before} RESULT {s}")
