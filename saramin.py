"""사람인 공고를 가져와 정리하는 모듈"""
import html
import json
import os
import re
import time
from datetime import date, timedelta
from urllib.parse import unquote

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

import config

API_URL = "https://oapi.saramin.co.kr/job-search"


class SaraminError(Exception):
    """수집 중 생긴 문제를 화면에 알리기 위한 오류"""


def flatten(job):
    """API의 중첩된 공고 1건을 평평한 dict로 바꾼다."""
    pos = job["position"]
    return {
        "job_id": str(job["id"]),
        "company": html.unescape(job["company"]["detail"]["name"]),
        "title": html.unescape(pos["title"]),
        "location": html.unescape(pos["location"]["name"]),
        "experience": pos["experience-level"]["name"],
        "salary": job["salary"]["name"],
        "posted": job.get("posting-date", "")[:10],
        "deadline": job.get("expiration-date", "")[:10],
        "apply_cnt": job.get("apply-cnt", ""),
        "url": job["url"],
    }


def load_sample(path="sample_jobs.json"):
    """가짜 데이터를 읽어 공고 목록으로 돌려준다. (연습용)"""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return [flatten(job) for job in data["jobs"]["job"]]


def get_key():
    """.env에서 API 키를 읽는다."""
    load_dotenv()
    key = os.getenv("SARAMIN_KEY", "").strip()
    if not key:
        raise SaraminError(".env의 SARAMIN_KEY가 비어 있습니다. API 승인 후 키를 넣어 주세요.")
    return key


def fetch_keyword(keyword, key, max_pages=3):
    """키워드 하나로 검색한다. 결과가 많으면 다음 페이지까지 받는다."""
    rows = []
    for page in range(max_pages):
        params = {
            "access-key": key,
            "keywords": keyword,
            "loc_mcd": config.LOCATIONS,
            "job_type": config.JOB_TYPE,
            "sort": config.SORT,
            "count": config.COUNT,
            "start": page,
            "fields": "posting-date,expiration-date,count",
        }
        try:
            r = requests.get(API_URL, params=params,
                             headers={"Accept": "application/json"}, timeout=15)
            data = r.json()
        except (requests.RequestException, ValueError) as e:
            # 오류 내용(e)에는 키가 든 주소가 섞일 수 있어 종류만 보여 준다
            raise SaraminError(f"'{keyword}' 요청 실패 ({type(e).__name__})")
        if "jobs" not in data:
            raise SaraminError(f"'{keyword}' API 오류 응답: {data}")

        for job in data["jobs"].get("job", []):
            row = flatten(job)
            row["keyword"] = keyword
            rows.append(row)

        total = int(data["jobs"].get("total", 0))
        if (page + 1) * config.COUNT >= total:   # 마지막 페이지면 그만
            break
        time.sleep(0.5)                           # 서버에 부담을 주지 않도록 잠깐 쉼
    return rows


def fetch_all():
    """config.KEYWORDS를 모두 검색하고 공고번호로 중복을 제거한다."""
    key = get_key()
    found = {}
    for kw in config.KEYWORDS:
        for row in fetch_keyword(kw, key):
            if row["job_id"] in found:
                found[row["job_id"]]["keyword"] += f", {kw}"   # 여러 키워드에 걸린 공고
            else:
                found[row["job_id"]] = row
        time.sleep(0.5)
    return list(found.values())

def to_deadline(text, today=None):
    """'~ 12/21(월)' → '2026-12-21'. '채용시' 같은 글자는 그대로 둔다."""
    today = today or date.today()
    text = text.strip()
    if "오늘마감" in text:
        return today.isoformat()
    if "내일마감" in text:
        return (today + timedelta(days=1)).isoformat()
    m = re.search(r"(\d{1,2})/(\d{1,2})", text)
    if not m:
        return text
    month, day = int(m.group(1)), int(m.group(2))
    year = today.year + (1 if month < today.month else 0)   # 12월에 본 1월 마감은 내년
    return f"{year}-{month:02d}-{day:02d}"


def parse_search_html(html_text):
    """사람인 검색 결과 화면(HTML)에서 공고 목록을 뽑는다. 광고 영역은 읽지 않는다."""
    soup = BeautifulSoup(html_text, "html.parser")
    m = re.search(r"searchword=([^&\"']+)", html_text)       # 검색어
    keyword = unquote(m.group(1)) if m else ""
    rows = []
    for item in soup.select("#recruit_info_list div.item_recruit"):
        job_id = item.get("value", "")
        link = item.select_one("h2.job_tit a")
        corp = item.select_one(".corp_name a")
        conds = [s.get_text(" ", strip=True) for s in item.select(".job_condition > span")]
        dday = item.select_one(".job_date .date")
        if not (job_id and link and corp):
            continue
        rows.append({
            "job_id": job_id,
            "company": corp.get_text(strip=True),
            "title": link.get("title", "").strip(),
            "location": conds[0] if len(conds) > 0 else "",
            "experience": conds[1] if len(conds) > 1 else "",
            "salary": next((c for c in conds if "만원" in c), ""),
            "posted": "",
            "deadline": to_deadline(dday.get_text()) if dday else "",
            "apply_cnt": "",
            "url": f"https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx={job_id}",
            "keyword": keyword,
        })
    return rows