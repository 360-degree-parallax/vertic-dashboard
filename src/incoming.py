"""검증된 입고 전량 스냅샷. 발주/출고 행 식별자는 맥에만 둔다."""
from datetime import date
import json


def reconcile(data):
    day = date.fromisoformat(data["day"]).isoformat()
    seen = set()

    def amount(n):
        if type(n) is not int or n < 0:
            raise ValueError("수량 오류")
        return n

    def lines(kind, fields):
        rows = data[kind]
        if not isinstance(rows, list):
            raise ValueError("전체 목록 필요")
        for row in rows:
            key = kind, str(row["id"]).strip()
            if not key[1] or key in seen:
                raise ValueError("행 ID 중복")
            seen.add(key)
            if row["active"] is False:
                continue
            if row["active"] is not True:
                raise ValueError("주문 포함 여부 확인")
            q, sent, removed, pack = (amount(row[k]) for k in fields)
            if not pack or q < sent + removed or (q-sent-removed) % pack:
                raise ValueError("출고·제외·판매 단위 확인")
            rest = (q-sent-removed)//pack
            if rest:
                yield [str(row.get("option") or ""), str(row["name"])[:100], rest,
                       date.fromisoformat(row["eta"]).isoformat() if kind == "wing" and row.get("eta") else None]

    result = {"day": day}
    for kind, fields in [("cn", ("ordered","shipped","excluded","pack")),
                         ("wing", ("requested","received","cancelled","pack"))]:
        result[kind] = list(lines(kind, fields))
        if sum(r[2] for r in result[kind]) != amount(data[kind+"Total"]):
            raise ValueError("원본 합계 불일치")
    return result


def read(path):
    return reconcile(json.loads(path.read_text(encoding="utf-8-sig")))


def project(snapshot, side, day):
    out = {"day": snapshot["day"], "cn": [], "wing": []}
    for kind in ("cn", "wing"):
        for option, name, qty, eta in snapshot[kind]:
            idx = side.get(option) if option else None
            out[kind].append([idx, name, qty, day(eta) if eta else None])
    return out
