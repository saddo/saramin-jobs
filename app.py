import applied
import db
import saramin
import io
from datetime import date

import streamlit as st

import db
import saramin
import streamlit as st

import db
import saramin

st.set_page_config(page_title="사람인 공고 관리", layout="wide")

# 1) DB 준비 → 2) 공고를 가져와 저장 → 3) DB에서 읽기
db.init_db()
new_count = db.save_jobs(saramin.load_sample())
df = db.load_jobs()

# 지원이력 업체 표시 (회사 열 앞, 4번째 자리에 넣는다)
applied_set = applied.load_applied()
df.insert(3, "applied", [
    "✅ 지원함" if applied.normalize(c) in applied_set else ""
    for c in df["company"]
])

# 화면에 보일 한글 열 이름
LABELS = {
    "job_id": "공고번호", "state": "상태", "chance": "가능성",
    "applied": "지원이력",
    "company": "회사", "title": "제목", "location": "지역",
    "experience": "경력", "salary": "연봉", "posted": "게시일",
    "deadline": "마감일", "apply_cnt": "지원자수", "url": "링크",
    "memo": "메모", "first_seen": "처음 수집",
}

STATES = ["신규", "검토", "진행", "제출", "DROP"]
CHANCES = ["", "상", "중", "하"]
EDITABLE = ["상태", "가능성", "메모"]

st.title("사람인 공고 관리")
st.write(f"전체 {len(df)}건 · 이번 실행에서 새로 추가 {new_count}건")

# 상태로 거르기 (DROP은 기본으로 숨김)
picked = st.multiselect("상태 필터", STATES, default=["신규", "검토", "진행", "제출"])
view = df[df["state"].isin(picked)].rename(columns=LABELS)

# 편집 가능한 표: 상태·가능성·메모만 고칠 수 있다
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

if st.button("변경 내용 저장", type="primary"):
    to_db = {v: k for k, v in LABELS.items()}          # 한글 열 이름을 다시 영어로
    changes = edited.rename(columns=to_db)[["job_id", "state", "chance", "memo"]]
    db.update_status(changes.fillna("").to_dict("records"))
    st.success(f"{len(changes)}건 저장했습니다.")

# 엑셀 내보내기 (저장된 최신 내용 기준)
buf = io.BytesIO()
db.load_jobs().rename(columns=LABELS).to_excel(buf, index=False, sheet_name="공고")
st.download_button(
    "엑셀로 내보내기",
    data=buf.getvalue(),
    file_name=f"사람인공고_{date.today():%Y%m%d}.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)