"""Mac Codex helper. Run from the trusted vertic-dashboard checkout."""
import os, sys, tempfile, argparse, datetime as dt
from pathlib import Path
from vertic_reports import convert,read_sheets

def main():
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    p.add_argument('period')
    p.add_argument('--publish-ad',type=Path,metavar='COLLECTOR_ROOT')
    a=p.parse_args()
    os.umask(0o077)
    today=dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()
    ad=len(a.period)==8
    if ad:
        if dt.datetime.strptime(a.period,'%Y%m%d').date()>today-dt.timedelta(days=15):
            p.error('14일 전환 집계 대기')
    elif a.period!=(today.replace(day=1)-dt.timedelta(days=1)).strftime('%Y%m') or a.publish_ad:
        p.error('판매는 전월만 허용하며 Drive 전용입니다')
    out=Path.home()/'.vertic'/'reports-ready'
    path,count=convert(a.source,a.period,out)
    if ad:
        if not Path('src/files.py').is_file() or not Path('pc/collector.py').is_file():
            p.error('vertic-dashboard 루트에서 실행하세요')
        sys.path.insert(0,str(Path('src').resolve()))
        import files
        result=files.ads(read_sheets(path)[0][1],path.name)
        if result['유형']!='상품광고':p.error('광고 유형 불일치')
        if a.publish_ad:
            folder=a.publish_ad.expanduser()/'광고'
            if not folder.is_dir():p.error('기존 광고 폴더 확인 필요')
            dest=folder/path.name
            data=path.read_bytes()
            if dest.exists():
                if dest.read_bytes()!=data:p.error('기존 파일 충돌')
            else:
                with tempfile.NamedTemporaryFile(dir=folder,delete=False) as tmp:
                    tmp.write(data)
                try:os.link(tmp.name,dest)
                finally:os.unlink(tmp.name)
    print(path,count,'rows',path.stat().st_size,'bytes')
if __name__=='__main__':main()
