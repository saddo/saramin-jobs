"""사람인 공고를 가져와 정리하는 모듈"""
import json


def flatten(job):
    """API의 중첩된 공고 1건을 평평한 dict로 바꾼다."""
    pos = job["position"]
    return {
        "job_id": job["id"],
        "company": job["company"]["detail"]["name"],
        "title": pos["title"],
        "location": pos["location"]["name"],
        "experience": pos["experience-level"]["name"],
        "salary": job["salary"]["name"],
        "posted": job.get("posting-date", "")[:10],
        "deadline": job.get("expiration-date", "")[:10],
        "apply_cnt": job.get("apply-cnt", ""),
        "url": job["url"],
    }


def load_sample(path="sample_jobs.json"):
    """가짜 데이터를 읽어 공고 목록으로 돌려준다. (8단계에서 API 호출로 교체)"""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return [flatten(job) for job in data["jobs"]["job"]]