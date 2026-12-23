import sys, re, glob, os, json
root='D:/Projects/Retro/TVC/agi/TVCAGI/'
owner={}
for f in glob.glob(root+'engine/*.a80'):
    for line in open(f, encoding='utf-8', errors='replace'):
        m=re.match(r'^([A-Za-z_]\w*):', line)
        if m: owner[m.group(1)]=os.path.basename(f)
sums=json.load(open(sys.argv[1]))
tot=sum(sums.values()); by={}
for n,t in sums.items():
    k=owner.get(n, 'logic' if re.match(r'LOGIC_|R\d', n) else 'other')
    if n=='WF_LOOP': k='idle'
    by[k]=by.get(k,0)+t
for k,t in sorted(by.items(), key=lambda x:-x[1])[:16]: print('%6.2f%%  %s'%(100*t/tot,k))
