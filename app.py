import streamlit as st

import db
import saramin

st.set_page_config(page_title="사람인 공고 관리", layout="wide")

# 1) DB 준비 → 2) 공고를 가져와 저장 → 3) DB에서 읽기
db.init_db()
new_count = db.save_jobs(saramin.load_sample())
df = db.load_jobs()

# 화면에 보일 한글 열 이름
LABELS = {
    "job_id": "공고번호", "state": "상태", "chance": "가능성",
    "company": "회사", "title": "제목", "location": "지역",
    "experience": "경력", "salary": "연봉", "posted": "게시일",
    "deadline": "마감일", "apply_cnt": "지원자수", "url": "링크",
    "memo": "메모", "first_seen": "처음 수집",
}

st.title("사람인 공고 관리")
st.write(f"전체 {len(df)}건 · 이번 실행에서 새로 추가 {new_count}건")
st.dataframe(
    df.rename(columns=LABELS),
    hide_index=True,
    column_config={"링크": st.column_config.LinkColumn("링크", display_text="열기")},
)