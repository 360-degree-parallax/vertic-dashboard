"""쿠팡 다운로드 보고서 한 건을 VERTIC Operations용 UTF-8 CSV로 검증·변환합니다."""
import argparse,csv,datetime as dt,hashlib,io,re,zipfile,os
import xml.etree.ElementTree as ET
from pathlib import Path
Bad=ValueError
# vertic-dashboard/src/files.py 의 표준 라이브러리 리더
def read_sheets(p):
    """[(시트 이름, 줄들)]"""
    p = Path(p)
    if p.suffix.lower() == '.csv':
        raw = p.read_bytes()
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            try:
                text = raw.decode('cp949')
            except UnicodeDecodeError:
                raise Bad('글자를 읽을 수 없는 CSV입니다')
        return [('CSV', list(csv.reader(io.StringIO(text))))]
    if p.suffix.lower() != '.xlsx':
        raise Bad('xlsx와 csv만 읽을 수 있습니다')
    n, rel = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}', '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
    try:
        with zipfile.ZipFile(p) as z:
            names = z.namelist()
            shared = [''.join(t.text or '' for t in i.iter(n + 't')) for i in ET.fromstring(z.read('xl/sharedStrings.xml'))] if 'xl/sharedStrings.xml' in names else []
            paths = sorted((x for x in names if re.fullmatch(r'xl/worksheets/sheet\d+\.xml', x)), key=lambda x: int(re.search(r'\d+', x)[0]))
            title = {}
            if 'xl/workbook.xml' in names and 'xl/_rels/workbook.xml.rels' in names:
                link = {r.get('Id'): 'xl/' + r.get('Target').lstrip('/').removeprefix('xl/') for r in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
                title = {link.get(x.get(rel + 'id')): x.get('name') for x in ET.fromstring(z.read('xl/workbook.xml')).iter(n + 'sheet')}
            out = []
            for path in paths:
                rows = []
                for r in ET.fromstring(z.read(path)).iter(n + 'row'):
                    row = []
                    for c in r.iter(n + 'c'):
                        ref, k = re.match(r'[A-Z]+', c.get('r', '')), len(row) + 1
                        if ref:
                            k = 0
                            for ch in ref[0]:
                                k = k * 26 + ord(ch) - 64
                        v = c.find(n + 'v')
                        v = ''.join(t.text or '' for t in c.iter(n + 't')) if c.get('t') == 'inlineStr' else ('' if v is None else v.text or '')
                        row += [''] * (k - len(row))
                        row[k - 1] = shared[int(v)] if c.get('t') == 's' and v else v
                    rows.append(row)
                out.append((title.get(path) or Path(path).stem, rows))
            return out
    except (zipfile.BadZipFile, ET.ParseError, KeyError, IndexError, ValueError):
        raise Bad('엑셀 파일이 깨졌거나 잠겨 있습니다')



AD="날짜|과금 방식|판매방식|광고유형|캠페인 ID|캠페인명|광고그룹|광고집행 상품명|광고집행 옵션ID|광고전환매출발생 상품명|광고전환매출발생 옵션ID|광고 노출 지면|오디언스 플러스(외부 채널)|노출수|클릭수|광고비|클릭률|총 주문수(1일)|직접 주문수(1일)|간접 주문수(1일)|총 판매수량(1일)|직접 판매수량(1일)|간접 판매수량(1일)|총 전환매출액(1일)|직접 전환매출액(1일)|간접 전환매출액(1일)|총 주문수(14일)|직접주문수(14일)|간접 주문수(14일)|총 판매수량(14일)|직접 판매수량(14일)|간접 판매수량(14일)|총 전환매출액(14일)|직접 전환매출액(14일)|간접 전환매출액(14일)|총광고수익률(1일)|직접광고수익률(1일)|간접광고수익률(1일)|총광고수익률(14일)|직접광고수익률(14일)|간접광고수익률(14일)|캠페인 시작일|캠페인 종료일|비고".split('|')
SALE="옵션 ID|옵션명|상품명|등록상품ID|카테고리|판매방식|매출(원)|주문|판매량|방문자|조회|장바구니|구매전환율|아이템위너 비율(%)|총 매출(원)|총 판매수|총 취소 금액(원)|총 취소된 상품수|즉시 취소된 상품수".split('|')
def norm(v):return ''.join(str(v).split())
def parse_date(x):
    x=str(x).strip()
    if re.fullmatch(r'\d{5}',x):return (dt.date(1899,12,30)+dt.timedelta(days=int(x))).strftime('%Y%m%d')
    return re.sub(r'[-./ ]','',x)
def convert(path,period,out):
    ad=len(period)==8
    date=dt.datetime.strptime(period,'%Y%m%d' if ad else '%Y%m')
    if len(period) not in (6,8) or date.strftime('%Y%m%d' if ad else '%Y%m')!=period:raise Bad('YYYYMM 또는 YYYYMMDD가 필요합니다.')
    if path.stat().st_size>30000000:raise Bad('파일 크기 초과')
    if path.suffix.lower()=='.xlsx':
        with zipfile.ZipFile(path) as z:
            if sum(i.file_size for i in z.infolist())>120000000:raise Bad('압축 해제 크기 초과')
    h=AD if ad else SALE
    fields=list(map(norm,h))
    matches=[]
    for _,rows in read_sheets(path):
        for i,r in enumerate(rows[:15]):
            cols=list(map(norm,r))
            if set(fields)<=set(cols):
                if any(cols.count(c)!=1 for c in fields) or (set(cols)-set(fields)-({'','기준월'} if not ad else {''})):raise Bad('열이 중복되거나 추가됨. 원본 확인 필요')
                matches.append((cols,rows[i+1:]));break
    if len(matches)!=1:raise Bad('일치하는 보고서가 한 개여야 합니다. 광고 44열 또는 판매 19~20열')
    cols,rows=matches[0]
    buf=io.StringIO(newline='')
    wr=csv.writer(buf)
    wr.writerow(h+([] if ad else ['기준월']))
    seen=set()
    for src in rows:
        if not any(str(c).strip() for c in src):continue
        if any(src[len(cols):]):raise Bad('헤더 밖 값 존재')
        src=list(src)+['']*max(0,len(cols)-len(src))
        row=[str(src[cols.index(c)]).strip() for c in fields]
        if any(x.startswith('=') for x in row):raise Bad('수식 형태의 값 발견')
        opt=row[8 if ad else 0]
        if not opt.isdigit():raise Bad('옵션 ID 형식 확인 필요')
        if ad:
            if parse_date(row[0])!=period:raise Bad('요청한 하루와 다른 날짜 포함')
            row[0]=period
        else:
            if '기준월' in cols and parse_date(src[cols.index('기준월')])[:6]!=period:raise Bad('월 불일치')
            row.append(period[:4]+'-'+period[4:])
        key=tuple(row) if ad else opt
        if key in seen:raise Bad('중복 행 확인 필요')
        seen.add(key);wr.writerow(row)
    if not seen:raise Bad('빈 보고서')
    payload=buf.getvalue().encode('utf-8-sig')
    if len(payload)>15000000:raise Bad('수집 한도 초과')
    out.mkdir(parents=True,exist_ok=True)
    target=out/(('광고_' if ad else '판매_')+period+'.csv')
    if target.exists():
        if target.read_bytes()!=payload:raise Bad('같은 기간의 다른 파일 존재. 덮어쓰지 않음')
    else:
        with target.open('xb') as f:f.write(payload)
    return target,len(seen)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('file',type=Path);p.add_argument('period');p.add_argument('out',type=Path)
    a=p.parse_args();t,n=convert(a.file,a.period,a.out)
    print(t,n,'행 검증 완료')

