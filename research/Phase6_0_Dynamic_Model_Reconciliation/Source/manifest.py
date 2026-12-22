"""Build or verify the local artifact manifest. Skip caches and externally-owned 6D runs."""
from pathlib import Path
import hashlib,sys
R=Path(__file__).resolve().parents[1]
out=R/'SHA256SUMS.txt'
def selected():
    for f in sorted(R.rglob('*')):
        parts=f.relative_to(R).parts
        if (not f.is_file() or f==out or '__pycache__' in parts or parts[:2]==('Checks','mpl')
            or (parts[:2]==('Logs','traces') and f.name.startswith('6D_'))):continue
        yield f
def digest(f):
    with f.open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def main():
    if '--write' in sys.argv:
        data=''.join(digest(f)+'  '+f.relative_to(R).as_posix()+'\n' for f in selected())
        out.write_text(data,encoding='utf8')
    known={k:v for v,k in (row.split('  ',1) for row in out.read_text(encoding='utf8').splitlines())}
    files={f.relative_to(R).as_posix():f for f in selected()}
    missing=set(known)-set(files)
    bad=[k for k in known if k in files and digest(files[k])!=known[k]]
    print('Checked',len(known),'missing',len(missing),'changed',len(bad),'new',len(files.keys()-known.keys()))
    if missing or bad:
        print('Missing',sorted(missing)[:10],'Changed',bad[:10])
        sys.exit(1)
if __name__=='__main__':main()
