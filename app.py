import json
import pandas as pd
import streamlit as st


def flatten(job):
    """API의 중첩된 공고 1건을 표 한 줄(평평한 dict)로 바꾼다."""
    pos = job["position"]
    return {
        "공고번호": job["id"],
        "회사": job["company"]["detail"]["name"],
        "제목": pos["title"],
        "지역": pos["location"]["name"],
        "경력": pos["experience-level"]["name"],
        "연봉": job["salary"]["name"],
        "게시일": job.get("posting-date", "")[:10],
        "마감일": job.get("expiration-date", "")[:10],
        "지원자수": job.get("apply-cnt", ""),
        "링크": job["url"],
    }


# 1) 가짜 데이터 읽기 (8단계에서 API 호출로 바뀔 부분)
with open("sample_jobs.json", encoding="utf-8") as f:
    data = json.load(f)

# 2) 공고마다 flatten 해서 표로 만들기
rows = [flatten(job) for job in data["jobs"]["job"]]
df = pd.DataFrame(rows)

# 3) 화면 그리기
st.set_page_config(page_title="사람인 공고 관리", layout="wide")
st.title("사람인 공고 관리")
st.write(f"공고 {len(df)}건")
st.dataframe(
    df,
    hide_index=True,
    column_config={"링크": st.column_config.LinkColumn("링크", display_text="열기")},
)