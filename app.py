import io
from datetime import date

import streamlit as st

import applied
import db
import saramin

st.set_page_config(page_title="사람인 공고 관리", layout="wide")
st.title("사람인 공고 관리")
db.init_db()

# ★ 수집은 버튼을 누를 때만 한다
col1, col2, _ = st.columns([1, 1, 4])
if col1.button("사람인에서 수집", type="primary"):
    try:
        with st.spinner("수집 중... 1분 정도 걸릴 수 있습니다"):
            rows = saramin.fetch_all()
        new_count = db.save_jobs(rows)
        st.success(f"받은 공고 {len(rows)}건 · 새 공고 {new_count}건")
    except saramin.SaraminError as e:
        st.error(str(e))
if col2.button("가짜 데이터 넣기 (연습용)"):
    new_count = db.save_jobs(saramin.load_sample())
    st.info(f"가짜 데이터 저장 · 새 공고 {new_count}건")

# 사람인 검색 결과 파일 올리기 (API 없이 일괄 등록)
with st.expander("사람인 검색 결과 파일 올리기", expanded=True):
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
        st.success(f"읽은 공고 {total}건 · 새 공고 {new_total}건")

df = db.load_jobs()

# 지원이력 업체 표시
applied_set = applied.load_applied()
df.insert(3, "applied", [
    "✅ 지원함" if applied.normalize(c) in applied_set else ""
    for c in df["company"]
])

LABELS = {
    "job_id": "공고번호", "state": "상태", "chance": "가능성",
    "applied": "지원이력",
    "company": "회사", "title": "제목", "location": "지역",
    "experience": "경력", "salary": "연봉", "posted": "게시일",
    "deadline": "마감일", "apply_cnt": "지원자수", "keyword": "검색어",  # ★
    "url": "링크", "memo": "메모", "first_seen": "처음 수집",
}
STATES = ["신규", "검토", "진행", "제출", "DROP"]
CHANCES = ["", "상", "중", "하"]
EDITABLE = ["상태", "가능성", "메모"]

st.write(f"전체 {len(df)}건")   # ★

picked = st.multiselect("상태 필터", STATES, default=["신규", "검토", "진행", "제출"])
view = df[df["state"].isin(picked)].rename(columns=LABELS)

edited = st.data_editor(
    view,
    hide_index=True,
    disabled=[c for c in view.columns if c not in EDITABLE],
    column_config={
        "링크": st.column_config.LinkColumn("링크", display_text="열기"),
        "상태": st.column_config.SelectboxColumn("상태", options=STATES, required=True),
        "가능성": st.column_config.SelectboxColumn("가능성", options=CHANCES),
        "메모": st.column_config.TextColumn("메모", width="large"),
    },
)

if st.button("변경 내용 저장"):   # ★ 강조 색은 수집 버튼으로 옮김
    to_db = {v: k for k, v in LABELS.items()}
    changes = edited.rename(columns=to_db)[["job_id", "state", "chance", "memo"]]
    db.update_status(changes.fillna("").to_dict("records"))
    st.success(f"{len(changes)}건 저장했습니다.")

buf = io.BytesIO()
db.load_jobs().rename(columns=LABELS).to_excel(buf, index=False, sheet_name="공고")
st.download_button(
    "엑셀로 내보내기",
    data=buf.getvalue(),
    file_name=f"사람인공고_{date.today():%Y%m%d}.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)