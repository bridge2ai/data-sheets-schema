#!/usr/bin/env python3
"""List every file of a commit that holds text copied from the collected source documents or supplied RO-Crates.

Purpose: find the paths that .github/zenodo-archive-leave-out.txt has to name (release 3.3.0, issue 7272).
Method: word 12-grams that start at an anchor word (crc32 % 16 == 0). For each file, the share of each
  document's 12-grams that the file contains. Also files identical to a source file (same blob id).
  Containers (gz, tar, zip, docx) are opened in memory, and long base64 runs are decoded.
  Images and scanned PDF pages are found only as identical files.
  An older edition of a document that is not among the sources can show up as an excerpt: look at those too.
Inputs: argv REPO COMMIT OUT_TSV. Reads git objects only; writes OUT_TSV.
Output rows: path, bytes, kind (source|copy|excerpt), best share, number of documents with share >= 0.5,
  name of the best matching document, and whether the commit's leave-out list keeps the file (archive) or
  not (left_out). The source and copy rows that stay in the archive are printed: judge each of them.
  Datasheets made from the documents quote them and are expected there. No text of any file is printed.
Date: 2027-01-02.
"""
import base64, gzip, io, json, re, subprocess, sys, tarfile, zipfile, zlib
repo, commit, out = sys.argv[1:4]
tree = []
for row in subprocess.run(['git','-C',repo,'ls-tree','-r','-l','-z',commit],capture_output=True,check=True).stdout.decode().split('\0'):
    if row:
        meta, path = row.split('\t',1); _, typ, sha, size = meta.split()
        if typ == 'blob': tree.append((path, sha, int(size)))
SRC = re.compile(r'^(data/(raw|publications|ATTIC/raw|ATTIC/preprocessed/superseded[^/]*|ATTIC/root_downloads|preprocessed/individual|release_[^/]+/(raw|processed)|ro-crate_packages[^/]*/[^/]+/raw)/|data/compare/ai_readiness_biorxiv|data/ATTIC/RO-Crate/|data/ro-crate/profiles/fairscape/|tests/fixtures/assistant_bundle/'
                 r'|notes/matched_cborg_2026-09-13/kids_first/(processed/|KIDS_FIRST_preprocessed|study_catalogue))')
BIN = re.compile(r'\.(pdf|docx|png|jpe?g|gif|gz|tgz|zip|xlsx?|pptx|ico|woff2?|ttf|svg|db|pkl|parquet)$', re.I)
CONT = re.compile(r'\.(gz|tgz|zip|docx|xlsx|pptx)$', re.I)
word = re.compile(rb'[a-z0-9]+')
cache = {}
def anchor(w):
    v = cache.get(w)
    if v is None:
        v = cache[w] = (len(w) > 3 and zlib.crc32(w) % 16 == 0)
    return v
tag = re.compile(rb'<(script|style)\b.*?</\1>|<[^>]{0,2000}>', re.S | re.I)
def grams(b, html=False):
    if html: b = tag.sub(b' ', b)
    b = b.replace(b'\\n', b' ').replace(b'\\t', b' ')
    w = word.findall(b.lower())
    n = len(w) - 11
    return {hash(b' '.join(w[i:i+12])) for i in range(n) if anchor(w[i])}
p = subprocess.Popen(['git','-C',repo,'cat-file','--batch'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
def blob(sha):
    p.stdin.write(sha.encode()+b'\n'); p.stdin.flush()
    size = int(p.stdout.readline().split()[2]); data = p.stdout.read(size); p.stdout.read(1); return data
B64 = re.compile(rb'[A-Za-z0-9+/]{2000,}={0,2}')
def expand(data, path='', depth=0):
    """The text layers of a file: itself, members of gz/tar/zip containers, and long base64 runs."""
    if depth > 4: return
    if data[:2] == b'\x1f\x8b':
        try: inner = gzip.decompress(data)
        except Exception: return
        yield from expand(inner, '', depth+1); return
    if data[:4] == b'PK\x03\x04':
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
            for n in z.namelist(): yield from expand(z.read(n), n, depth+1)
        except Exception: return
        return
    if data[257:262] == b'ustar':
        t = tarfile.open(fileobj=io.BytesIO(data))
        for m in t:
            if m.isfile(): yield from expand(t.extractfile(m).read(), m.name, depth+1)
        return
    yield data, path
    for m in B64.finditer(data.replace(b'\\n', b'')):
        s = m.group(0)
        try: raw = base64.b64decode(s + b'=' * (-len(s) % 4))
        except Exception: continue
        if b'\x00' not in raw[:64] or raw[:2] == b'\x1f\x8b': yield from expand(raw, '', depth+1)
docs = {}; srcsha = {}
for path, sha, size in tree:
    if SRC.match(path):
        srcsha.setdefault(sha, path)
        if not BIN.search(path) and not path.endswith(('.md','.tsv')):
            g = grams(blob(sha), path.endswith(('.html','.htm')))
            if len(g) >= 8: docs[path] = g
index = {}
names = list(docs)
for k, n in enumerate(names):
    for h in docs[n]: index.setdefault(h, []).append(k)
rows = []
seen = {}
for path, sha, size in tree:
    if SRC.match(path):
        rows.append((path, size, 'source', 1.0, 1, path)); continue
    if sha in srcsha:
        rows.append((path, size, 'copy', 1.0, 1, srcsha[sha])); continue
    if BIN.search(path) and not CONT.search(path): continue
    if sha not in seen:
        hit = {}; found = set()
        for layer, name in expand(blob(sha), path):
            found |= {h for h in grams(layer, name.endswith(('.html','.htm'))) if h in index}
        for h in found:
            for k in index[h]: hit[k] = hit.get(k, 0) + 1
        best = (0.0, '', 0)
        if hit:
            share = {k: v/len(docs[names[k]]) for k, v in hit.items()}
            k = max(share, key=share.get)
            best = (share[k], names[k], sum(s >= 0.5 for s in share.values()))
        seen[sha] = best
    s, n, m = seen[sha]
    if s >= 0.10: rows.append((path, size, 'copy' if s >= 0.5 else 'excerpt', round(s,3), m, n))
LIST = '.github/zenodo-archive-leave-out.txt'
listed = subprocess.run(['git','-C',repo,'show',f'{commit}:{LIST}'],capture_output=True,text=True).stdout.splitlines()
globs = [f':(exclude,glob){g}' for g in listed if g and not g.startswith('#')]
empty = subprocess.run(['git','-C',repo,'hash-object','-t','tree','/dev/null'],capture_output=True,text=True,check=True).stdout.strip()
kept = set(subprocess.run(['git','-C',repo,'diff','--name-only','--no-renames','-z',empty,commit,'--','.',*globs],
                          capture_output=True,check=True).stdout.decode().split('\0'))
with open(out,'w') as f:
    f.write('path\tbytes\tkind\tbest_share\tdocuments_at_least_half\tbest_document\tzenodo\n')
    for r in rows: f.write('\t'.join(map(str,r))+('\tarchive\n' if r[0] in kept else '\tleft_out\n'))
for r in rows:
    if r[2] != 'excerpt' and r[0] in kept: print('in the archive:', r[2], r[3], r[0])
print(json.dumps({'files': len(tree), 'documents': len(docs), **{k: sum(r[2]==k for r in rows) for k in ('source','copy','excerpt')}}))
