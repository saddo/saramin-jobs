"""사람인 공고 관리 웹앱"""
import io
import os
import re
import time
from datetime import date, datetime

import pandas as pd
import streamlit as st

import applied
import db
import saramin
import sync

st.set_page_config(page_title="사람인 공고 관리", layout="wide")
db.init_db()
db.ensure_jobtype()   # 유형 칸이 없으면 추가


def label(text):
    """화면 소제목: 진한 오렌지 바탕 + 흰 굵은 글자"""
    st.markdown(
        f"<span style='background:#D35400;color:white;font-weight:700;"
        f"padding:3px 10px;border-radius:6px'>{text}</span>",
        unsafe_allow_html=True,
    )


def dday(deadline):
    """마감일 → 'D-5', 'D-day', '마감'. 3일 이내는 빨간 점. 날짜가 아니면 빈칸"""
    try:
        left = (date.fromisoformat(deadline) - date.today()).days
    except (TypeError, ValueError):
        return ""   # '채용시' 같은 글자
    if left < 0:
        return "마감"
    text = "D-day" if left == 0 else f"D-{left}"
    return f"🔴 {text}" if left <= 3 else text


def save_remote():
    """DB가 바뀌면 Z:에도 저장 (다른 PC에서 같은 내용을 보도록)"""
    if sync.push():
        st.session_state["pushed_at"] = datetime.now().strftime("%H:%M:%S")
    else:
        st.toast("Z: 드라이브에 닿지 않아 저장하지 못했습니다.")


def data_changed():
    """수집·등록·DROP 등으로 DB가 바뀌었으니 표를 새로 만들라는 표시"""
    st.session_state["data_ver"] = st.session_state.get("data_ver", 0) + 1


# 맨 위 2열: 왼쪽 = 제목·버튼·전체 건수 / 오른쪽 = 파일 올리기·상태 필터
# 사람인 오픈API: 2026-12-29 사람인 회신 "정책 검토 중, 모든 API 신청 승인 불가".
# 승인이 다시 열리면 아래 False 를 True 로만 바꾸면 수집 버튼이 살아납니다.
API_OPEN = False
API_OFF_MSG = "사람인 API 승인 중단(12-29 사람인 회신). 공고는 오른쪽 '파일 올리기'로 등록합니다."
top_l, top_r = st.columns(2, gap="large")
with top_l:
    st.markdown("### 사람인 공고 관리")
    col1, col2, col3 = st.columns([1.3, 1, 2.2])
    z_slot = col3.empty()       # Z: 마지막 저장 시각 (맨 끝에서 채운다)
    if col1.button("사람인에서 수집", type="primary", disabled=not API_OPEN,
                   help=None if API_OPEN else API_OFF_MSG):
        try:
            with st.spinner("수집 중... 1분 정도 걸릴 수 있습니다"):
                rows = saramin.fetch_all()
            new_count = db.save_jobs(rows)
            save_remote()
            data_changed()
            st.success(f"받은 공고 {len(rows)}건 · 새 공고 {new_count}건")
        except saramin.SaraminError as e:
            st.error(str(e))
    if col2.button("작업 종료"):
        ok = sync.push()
        sync.release()
        if ok:
            st.success("Z:에 저장하고 잠금을 풀었습니다. 이 브라우저 탭을 닫으세요.")
        else:
            st.error("Z:에 닿지 않아 저장하지 못했습니다. 이 PC의 파일은 그대로 있습니다.")
        time.sleep(1.5)
        os._exit(0)   # 앱 서버 종료

with top_r:
    # 사람인 검색 결과 파일 올리기: 누르면 떠오르는 창(팝오버)이라 아래 화면이 밀리지 않는다
    with st.popover("사람인 검색 결과 파일 올리기", icon=":material/upload_file:", width="stretch"):
        st.caption("검색 결과 화면에서 Ctrl+S → '웹페이지, HTML만'으로 저장한 파일. 여러 개를 한 번에 올려도 됩니다.")
        files = st.file_uploader("HTML 파일", type=["html", "htm"], accept_multiple_files=True)
        if files and st.button("올린 파일 등록"):
            total, new_total = 0, 0
            for f in files:
                rows = saramin.parse_search_html(f.getvalue().decode("utf-8", errors="replace"))
                if not rows:
                    st.warning(f"{f.name}: 공고를 찾지 못했습니다. 검색 결과 화면을 'HTML만'으로 저장했는지 확인하세요.")
                    continue
                total += len(rows)
                new_total += db.save_jobs(rows)
                st.write(f"- {f.name}: {len(rows)}건")
            save_remote()
            data_changed()
            st.success(f"읽은 공고 {total}건 · 새 공고 {new_total}건")

# 둘째 줄: 왼쪽 = 전체 건수·키워드별 건수 / 오른쪽 = 상태 필터 (주황 소제목 높이를 맞춘다)
mid_l, mid_r = st.columns(2, gap="large")
total_box = mid_l.container()   # 데이터를 읽은 뒤 채운다
filter_box = mid_r.container()  # 아래에서 채운다

# 제외어 자동 DROP: 제목에 제외어가 있는 신규 공고를 숨긴다 (등록 직후 것까지)
dropped = db.auto_drop(applied.load_excluded())
if dropped:
    st.toast(f"제외어로 {dropped}건 DROP")
    save_remote()
    data_changed()

# 표에 보여줄 데이터
df = db.load_jobs()
df["memo"] = df["memo"].fillna("")
df["chance"] = df["chance"].fillna("").replace("", "-")     # 빈 가능성은 화면에만 "-"로
df["jobtype"] = df["jobtype"].fillna("").replace("", "-")   # 빈 유형도 "-"로

# 지원이력 업체 표시: 목록 파일 + 앱에서 상태를 '제출'로 바꾼 공고의 회사
applied_set = applied.load_applied() | {
    applied.normalize(c) for c in df.loc[df["state"] == "제출", "company"]
}
df.insert(3, "applied", [
    "✅ 지원함" if applied.normalize(c) in applied_set else ""
    for c in df["company"]
])
df.insert(3, "dday", [dday(d) for d in df["deadline"]])
# 제목을 링크로: 주소 끝에 '#제목'을 붙이고, 화면에는 '#' 뒤 제목만 보여 준다
df.insert(df.columns.get_loc("title"), "title_link", df["url"] + "#" + df["title"])

LABELS = {
    "job_id": "공고번호", "state": "상태", "chance": "가능성", "jobtype": "유형",
    "dday": "D-day", "applied": "지원이력",
    "company": "회사", "title_link": "제목", "location": "지역",
    "experience": "경력", "salary": "연봉", "posted": "게시일",
    "deadline": "마감일", "apply_cnt": "지원자수", "keyword": "검색어",
    "memo": "메모", "first_seen": "처음 수집",
}
STATES = ["신규", "검토", "진행", "제출", "DROP"]
CHANCES = ["-", "상", "중", "하"]
TYPES = ["-", "PM", "신사업", "정부과제", "기술영업", "공통", "개발", "생산·제작관리"]
EDITABLE = ["상태", "가능성", "유형", "메모"]

# 키워드별 건수: 어떤 키워드가 너무 넓은지 판단 (왼쪽 칸)
with total_box:
    label(f"전체 {len(df)}건")
with total_box.popover("키워드별 건수", icon=":material/bar_chart:", width="stretch"):
    kw = df.assign(kw=df["keyword"].fillna("").str.split(", ")).explode("kw")
    kw = kw[kw["kw"] != ""]
    latest_day = df["first_seen"].str[:10].max()
    table = kw.groupby("kw").agg(
        전체=("job_id", "count"),
        최근수집=("first_seen", lambda s: (s.str[:10] == latest_day).sum()),
        DROP=("state", lambda s: (s == "DROP").sum()),
    )
    table["남은 공고"] = table["전체"] - table["DROP"]
    table["DROP 비율"] = (table["DROP"] / table["전체"] * 100).round().astype(int).astype(str) + "%"
    table.index.name = "키워드"
    st.dataframe(table.sort_values("전체", ascending=False))
    st.caption("최근수집이 매일 100에 가깝거나 DROP 비율이 높으면 너무 넓은 키워드입니다.")

def exp_key(t):
    """경력 칸 → 정렬 순서. 작을수록 위. (묶음, 값1, 값2)"""
    t = (t or "").replace(" ", "")
    if t.startswith("경력") and t.endswith("년↑") and t[2:-2].isdigit():
        return (0, -int(t[2:-2]), 0)          # 상한 없음: 최소 연차 높은 순
    if t == "경력":
        return (1, 0, 0)                      # 상한 없음 (연차 표시 없음)
    if t.startswith("경력") and t.endswith("년") and "~" in t:
        lo, hi = t[2:-1].split("~", 1)
        if lo.isdigit() and hi.isdigit():
            return (2, -int(hi), -int(lo))    # 상한 있음: 상한 높은 순
    if t == "경력무관":
        return (3, 0, 0)                      # 신입도 지원 가능 → 아래로
    if t == "신입·경력":
        return (3, 1, 0)
    return (4, 0, 0)                          # 신입 등


with filter_box:
    label("상태 필터")
    picked = st.multiselect("상태 필터", STATES, default=["신규", "검토", "진행", "제출"],
                            label_visibility="collapsed")

# 옵션 한 줄: 최근 수집분만 · 마감 숨기기 · 경력 보기 · 표시 건수와 도구
opt1, opt2, opt3, opt4 = st.columns([1, 1, 2.4, 2.8], vertical_alignment="center")
only_new = opt1.checkbox("최근 수집분만", value=True, help="가장 최근에 수집한 날의 새 공고만 봅니다.")
hide_closed = opt2.checkbox("마감 숨기기", value=True, help="마감일이 지난 공고를 숨깁니다. '채용시'는 남깁니다.")
exp_mode = opt3.radio("경력 보기", ["상한 높은 순", "상한 없는 것만", "수집 순서 그대로"],
                      horizontal=True, label_visibility="collapsed",
                      help="상한 없음 = 경력N년↑, 경력. 경력무관·신입은 아래로 내립니다.")
view = df[df["state"].isin(picked)]
if only_new:
    latest = df["first_seen"].str[:10].max()   # 가장 최근 수집 날짜
    view = view[view["first_seen"].str[:10] == latest]
hidden = 0
if hide_closed:
    today = date.today().isoformat()
    is_date = view["deadline"].fillna("").str.match(r"\d{4}-\d{2}-\d{2}")
    closed = is_date & (view["deadline"] < today)   # '채용시'는 날짜가 아니라 남는다
    hidden = int(closed.sum())
    view = view[~closed]
if exp_mode != "수집 순서 그대로":
    keys = {i: exp_key(t) for i, t in view["experience"].items()}
    if exp_mode == "상한 없는 것만":
        view = view[[keys[i][0] <= 1 for i in view.index]]
    view = view.loc[sorted(view.index, key=lambda i: keys[i])]   # 같은 묶음은 원래 순서 유지

view = view.drop(columns=["title", "url"]).rename(columns=LABELS)

# 표 고정: 필터와 데이터가 그대로면 처음 만든 표를 계속 쓴다.
# 고칠 때마다 표를 새로 만들면, 저장하는 사이에 누른 다음 변경이 사라진다.
sig = (tuple(picked), only_new, hide_closed, exp_mode, st.session_state.get("data_ver", 0))
if st.session_state.get("view_sig") != sig:
    st.session_state["view_sig"] = sig
    st.session_state["view_snap"] = view
    st.session_state["saved_rows"] = {}
    st.session_state["editor_ver"] = st.session_state.get("editor_ver", 0) + 1
view = st.session_state["view_snap"]

# 띠 오른쪽: 표시 건수 / 엑셀 / 표 새로 고침
with opt4:
    cnt, xl_col, rf_col = st.columns([1.7, 0.8, 1.2], vertical_alignment="center")
    cnt.markdown(f"**표시 {len(view)}건** · 마감 숨김 {hidden}")
    if rf_col.button("표 새로 고침", help="DROP 등으로 바꾼 행을 필터에 맞게 정리합니다. 고친 칸은 바로 저장됩니다."):
        data_changed()
        st.rerun()
    xl = view.copy()
    parts = xl["제목"].str.split("#", n=1)           # 엑셀에는 제목과 링크를 따로
    xl["제목"] = parts.str[1]
    xl.insert(xl.columns.get_loc("제목") + 1, "링크", parts.str[0])
    buf = io.BytesIO()
    xl.to_excel(buf, index=False)
    xl_col.download_button(
        "엑셀",
        data=buf.getvalue(),
        file_name=f"사람인공고_{date.today():%Y%m%d}.xlsx",
        help="지금 표를 엑셀로 내려받습니다.",
    )

# 표 번호: 필터나 데이터가 바뀔 때만 올라간다 (위 '표 고정' 참조)
ver = st.session_state.get("editor_ver", 0)

edited = st.data_editor(
    view,
    key=f"editor_{ver}",
    hide_index=True,
    disabled=[c for c in view.columns if c not in EDITABLE],
    height=800,
    column_order=[
        "상태", "가능성", "유형", "D-day", "메모", "지원이력", "회사", "제목",
        "경력", "연봉", "마감일", "검색어", "지역", "처음 수집",
        "공고번호", "게시일", "지원자수",
    ],
    column_config={
        "제목": st.column_config.LinkColumn("제목", display_text=r"#(.*)$", width="large"),
        "상태": st.column_config.SelectboxColumn("상태", options=STATES, required=True),
        "가능성": st.column_config.SelectboxColumn("가능성", options=CHANCES),
        "유형": st.column_config.SelectboxColumn("유형", options=TYPES),
        "메모": st.column_config.TextColumn("메모", width="medium"),
    },
)

# 자동 저장: 표는 그대로 두고, 아직 저장하지 않은 변경만 DB와 Z:에 저장한다
to_db = {v: k for k, v in LABELS.items()}
cur = edited.rename(columns=to_db)[["job_id", "state", "chance", "memo", "jobtype"]].fillna("")
cur["chance"] = cur["chance"].replace("-", "")     # DB에는 빈 글자로 저장
cur["jobtype"] = cur["jobtype"].replace("-", "")
saved = st.session_state.setdefault("saved_rows", {})
touched = (edited[EDITABLE].fillna("") != view[EDITABLE].fillna("")).any(axis=1)
touched |= cur["job_id"].isin(list(saved))         # 되돌린 행도 다시 저장
new = [r for r in cur[touched].to_dict("records") if saved.get(r["job_id"]) != r]
if new:
    db.update_status([{k: r[k] for k in ("job_id", "state", "chance", "memo")} for r in new])
    db.update_jobtype([{k: r[k] for k in ("job_id", "jobtype")} for r in new])
    for r in new:
        saved[r["job_id"]] = r
    save_remote()
    st.toast(f"{len(new)}건 저장")


# ---------------- 표 아래: Claude와 주고받기 ----------------
label("Claude와 주고받기")

# 내보내기: 검토 목록(1차 분류·사전검토) 또는 지금 표 전체(지원이력 대조)
with st.expander("① 내보내기 — Claude에 붙여 넣을 글"):
    mode = st.radio("요청 종류", ["1차 분류", "사전검토(1단계)", "지원이력 대조"], horizontal=True,
                    help="1차 분류·사전검토는 상태가 '검토'인 공고, 지원이력 대조는 지금 표에 보이는 공고 전부를 내보냅니다.")
    if mode == "지원이력 대조":   # 지금 표에 보이는 공고 그대로 (표와 같은 순서)
        src = df.set_index("job_id").loc[list(view["공고번호"])].reset_index()
    else:
        src = df[df["state"] == "검토"]
        if hide_closed:   # 표와 같은 기준으로 마감 지난 공고는 빼고 내보낸다
            is_date = src["deadline"].fillna("").str.match(r"\d{4}-\d{2}-\d{2}")
            src = src[~(is_date & (src["deadline"] < date.today().isoformat()))]
        if exp_mode == "상한 없는 것만":   # 표와 같은 경력 기준 (경력무관·신입 제외)
            src = src[[exp_key(t)[0] <= 1 for t in src["experience"]]]
        if exp_mode != "수집 순서 그대로":   # 표와 같은 순서 (상한 없는 것 → 상한 높은 순)
            src = src.loc[sorted(src.index, key=lambda i: exp_key(src.at[i, "experience"]))]
    if src.empty:
        st.caption("내보낼 공고가 없습니다." if mode == "지원이력 대조" else "상태가 '검토'인 공고가 없습니다.")
    else:
        if mode == "1차 분류":
            head = (f"사람인 공고 {len(src)}건 1차 분류 요청 — 공고를 열지 말고 "
                    "아래 제목·조건만으로 '볼 만함 / 애매 / 아님'과 한 줄 사유를 달아 주세요. "
                    "[ ] 안은 내가 본 직무 유형입니다.\n"
                    "답 맨 끝에 결과만 코드 블록 하나로 모아 주세요. 한 줄에 하나씩 "
                    "'공고번호 | 상태 | 판정: 한 줄 사유' 형식이고, "
                    "상태는 아님 → DROP, 볼 만함·애매 → 검토로 적어 주세요.")
        elif mode == "사전검토(1단계)":
            head = (f"사람인 공고 {len(src)}건 사전검토(1단계) 요청. "
                    "[ ] 안은 내가 본 직무 유형이니 출발점으로 쓰고 본문으로 확인해 주세요.\n"
                    "답 맨 끝에 결과만 코드 블록 하나로 모아 주세요. 한 줄에 하나씩 "
                    "'공고번호 | 상태 | 권고: 한 줄 사유' 형식이고, "
                    "상태는 비권장 → DROP, 권장·조건부 → 검토로 적어 주세요.")
        else:
            head = (f"사람인 공고 {len(src)}건 지원이력 대조 요청 — 지원이력표(1절 지원 이력, "
                    "32절 검토 후 중단)와 대조해 이미 지원했거나 결정한 공고만 골라 주세요. "
                    "같은 회사라도 직무가 다르면 넣지 않습니다.\n"
                    "답 맨 끝에 결과만 코드 블록 하나로 모아 주세요. 한 줄에 하나씩 "
                    "'공고번호 | 상태 | 지원이력: 짧은 메모' 형식이고, 상태는 제출 완료 → 제출, "
                    "승인·제출 대기 → 진행, 검토 후 중단·미제출 종료 → DROP, 사전검토 중 → 검토로 적어 주세요.")
        lines = [head]
        for i, r in enumerate(src.itertuples(), 1):
            if mode == "지원이력 대조":   # 대조에는 회사·제목·마감만
                lines.append(f"{i}. 공고번호 {r.job_id} | {r.company} | {r.title} | 마감 {r.deadline or '미확인'}")
                continue
            kind = f"[{r.jobtype}] " if r.jobtype != "-" else ""
            line = (f"{i}. 공고번호 {r.job_id} | {kind}{r.company} | {r.title} | {r.location} | {r.experience} | "
                    f"마감 {r.deadline or '미확인'} | {r.url}")
            if r.applied:
                line += " | 지원이력 있는 회사"
            if r.memo:
                line += f" | 메모: {r.memo}"
            lines.append(line)
        st.code("\n".join(lines), language=None)
        st.caption("오른쪽 위 복사 버튼으로 복사해 Claude에 붙여 넣으세요. "
                   "Claude가 준 결과 블록은 아래 ②에 붙여 넣습니다.")

# 검토 결과 한꺼번에 반영: Claude가 준 '공고번호 | 상태 | 메모' 줄을 붙여 넣는다
def parse_results(text, known):
    """결과 줄을 읽는다. 공고번호 자리에 사람인 링크나 '1. 공고번호 55357078'이 와도 된다."""
    rows, bad = {}, []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("```"):
            continue
        parts = [p.strip() for p in line.split("|")]
        found = re.search(r"\d{6,}", parts[0])
        state = parts[1] if len(parts) > 1 else ""
        if not found or found.group() not in known or state not in STATES:
            bad.append(raw)
            continue
        rows[found.group()] = {"job_id": found.group(), "state": state,
                               "memo": " | ".join(parts[2:]).strip()}
    return list(rows.values()), bad


with st.expander("② 결과 한꺼번에 반영 — Claude가 준 결과 붙여넣기"):
    done = st.session_state.pop("bulk_done", "")
    if done:
        st.success(done)
    st.caption("한 줄에 하나: 공고번호 | 상태 | 메모. 상태는 신규·검토·진행·제출·DROP 중 하나. "
               "메모는 지금 메모 뒤에 덧붙이고, 가능성·유형은 그대로 둡니다.")
    bulk_key = f"bulk_text_{st.session_state.get('bulk_ver', 0)}"
    pasted = st.text_area("결과", height=180, key=bulk_key, label_visibility="collapsed")
    if pasted.strip():
        base = df.set_index("job_id")
        rows, bad = parse_results(pasted, set(base.index))
        if rows:
            st.dataframe(pd.DataFrame([{
                "회사": base.at[r["job_id"], "company"],
                "제목": base.at[r["job_id"], "title"],
                "지금": base.at[r["job_id"], "state"],
                "바꿀 상태": r["state"],
                "덧붙일 메모": r["memo"],
            } for r in rows]), hide_index=True)
        if bad:
            st.warning(f"읽지 못한 줄 {len(bad)}개 — 공고번호가 없거나, 상태 글자가 다르거나, 없는 공고입니다.")
            st.code("\n".join(bad), language=None)
        if rows and st.button(f"{len(rows)}건 적용", type="primary"):
            changes = []
            for r in rows:
                old = base.at[r["job_id"], "memo"]
                if not r["memo"] or r["memo"] in old:
                    memo = old                              # 같은 메모는 두 번 붙이지 않는다
                else:
                    memo = f"{old} / {r['memo']}" if old else r["memo"]
                chance = base.at[r["job_id"], "chance"].replace("-", "")
                changes.append({"job_id": r["job_id"], "state": r["state"],
                                "chance": chance, "memo": memo})
            db.update_status(changes)
            save_remote()
            data_changed()
            st.session_state["bulk_done"] = f"{len(changes)}건 반영했습니다."
            st.session_state["bulk_ver"] = st.session_state.get("bulk_ver", 0) + 1   # 입력칸 비우기
            st.rerun()

z_slot.caption(f"Z: 마지막 저장 {st.session_state.get('pushed_at', '이번 실행에서는 아직 없음')}")