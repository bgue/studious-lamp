# Independent check of the xr-uid/1 and xr-shape/1 golden vectors (concrete-acceptance.md A4). Standard library only.
# Usage: python3 uid_vectors.py   (exit code 0 when every vector matches)
import hashlib, math, sys

A = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'

def um(v): return math.floor(v * 1e6 + 0.5)
def cell(v, r): return (um(v) - 370) // (r * 1000)   # Python // floors toward minus infinity

def crock(text, nbytes):
    n = int.from_bytes(hashlib.sha256(text.encode()).digest()[:nbytes], 'big')
    digits = -(-nbytes * 8 // 5)
    return ''.join(A[(n >> (5 * i)) & 31] for i in range(digits - 1, -1, -1))

def uid(r, lo, hi):
    c = [cell(v, r) for v in (*lo, *hi)]
    return 'XR1-' + crock('xr-uid/1|%d|%s' % (r, '|'.join(map(str, c))), 8)

bad = 0
def check(name, got, want):
    global bad
    if got != want:
        bad += 1
        print('FAIL', name, got, want)

for v, c in [(0, -1), (0.000369, -1), (0.00037, 0), (0.005, 0), (0.01, 0), (0.01037, 1), (0.125, 12), (2.9999999, 299), (3.0, 299), (3.0000001, 299), (-0.005, -1), (-0.01, -2), (0.3048, 30), (500000.115, 50000011)]:
    check('cell %r' % v, cell(v, 10), c)
check('uid R10', uid(10, (0, 0, 0), (0.3, 0.3, 3)), 'XR1-D7J3X33X3Y6TV')
check('uid R5', uid(5, (0, 0, 0), (0.3, 0.3, 3)), 'XR1-3M7VSTFT46M3P')
check('uid R50', uid(50, (0, 0, 0), (0.3, 0.3, 3)), 'XR1-D9WYK2AXEXXQ5')
check('uid neg', uid(10, (-0.15, -0.15, -0.5), (0.15, 0.15, 0)), 'XR1-8CMZKMT8QPG99')
check('uid x3', uid(10, (3, 0, 0), (3.3, 0.3, 3)), 'XR1-0Z02NQ8KC6N2V')
check('uid x3 noise', uid(10, (2.9999999, 0, 0), (3.3000001, 0.3, 3)), 'XR1-0Z02NQ8KC6N2V')
check('uid far', uid(10, (500000.115, 4200000.005, 12.5), (500000.415, 4200006.005, 12.75)), 'XR1-40H14KS3ESZ7S')
check('shape 000', 'S1-' + crock('xr-shape/1|10|1|270|378|14|14|149|000', 5), 'S1-PB00QP5H')
check('shape 0+0', 'S1-' + crock('xr-shape/1|10|1|270|378|14|14|149|0+0', 5), 'S1-PE47W577')
check('shape 0-0', 'S1-' + crock('xr-shape/1|10|1|270|378|14|14|149|0-0', 5), 'S1-JB5Y7BGQ')
print('all vectors match' if not bad else '%d vector(s) failed' % bad)
sys.exit(1 if bad else 0)
