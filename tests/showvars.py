import sys
S = sys.argv[1]
v = open(S + '/vars.bin', 'rb').read(); c = open(S + '/cc.bin', 'rb').read(); m = open(S + '/ml.bin', 'rb').read()
print('cycles', c[0] | c[1] << 8, 'missing logic', m[0])
print('vars nonzero:', {i: v[i] for i in range(256) if v[i]})
f = v[256:288]
print('flags set:', [i for i in range(256) if f[i // 8] >> (i % 8) & 1])
