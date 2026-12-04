"""공고·상태를 SQLite(jobs.db)에 저장하고 읽는 모듈"""
import sqlite3
from datetime import datetime

import pandas as pd

DB_PATH = "jobs.db"


def connect():
    return sqlite3.connect(DB_PATH)


def init_db():
    """테이블이 없으면 만들고, 빠진 칸(검색어·유형)은 추가한다."""
    conn = connect()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY,
            company TEXT, title TEXT, location TEXT, experience TEXT,
            salary TEXT, posted TEXT, deadline TEXT, apply_cnt TEXT,
            url TEXT, first_seen TEXT, last_seen TEXT
        )""")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS status (
            job_id TEXT PRIMARY KEY,
            state TEXT DEFAULT '신규',
            chance TEXT DEFAULT '',
            memo TEXT DEFAULT '',
            updated_at TEXT
        )""")
    job_cols = [r[1] for r in conn.execute("PRAGMA table_info(jobs)")]
    if "keyword" not in job_cols:
        conn.execute("ALTER TABLE jobs ADD COLUMN keyword TEXT")
    conn.commit()
    conn.close()
    ensure_jobtype()


def save_jobs(rows):
    """공고를 저장하고 새 공고 수를 돌려준다. 내 상태·메모는 건드리지 않는다."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = connect()
    new_count = 0
    for r in rows:
        r = {"keyword": "", **r, "now": now}
        cur = conn.execute(
            "INSERT OR IGNORE INTO status (job_id, updated_at) VALUES (:job_id, :now)", r
        )
        new_count += cur.rowcount
        conn.execute("""
            INSERT INTO jobs (job_id, company, title, location, experience, salary,
                              posted, deadline, apply_cnt, url, keyword, first_seen, last_seen)
            VALUES (:job_id, :company, :title, :location, :experience, :salary,
                    :posted, :deadline, :apply_cnt, :url, :keyword, :now, :now)
            ON CONFLICT(job_id) DO UPDATE SET
                title     = excluded.title,
                deadline  = excluded.deadline,
                apply_cnt = excluded.apply_cnt,
                keyword   = CASE
                    WHEN COALESCE(jobs.keyword, '') = '' THEN excluded.keyword
                    WHEN excluded.keyword = ''
                         OR instr(jobs.keyword, excluded.keyword) > 0 THEN jobs.keyword
                    ELSE jobs.keyword || ', ' || excluded.keyword
                END,
                last_seen = excluded.last_seen
        """, r)
    conn.commit()
    conn.close()
    return new_count


def load_jobs():
    """공고와 내 상태를 합쳐 읽는다. 최근 수집일 → 마감일 빠른 순."""
    conn = connect()
    df = pd.read_sql_query("""
        SELECT j.job_id, s.state, s.chance, s.jobtype, j.company, j.title, j.location,
               j.experience, j.salary, j.posted, j.deadline, j.apply_cnt,
               j.keyword, j.url, s.memo, j.first_seen
        FROM jobs j
        JOIN status s ON j.job_id = s.job_id
        ORDER BY substr(j.first_seen, 1, 10) DESC, j.deadline
    """, conn)
    conn.close()
    df["apply_cnt"] = pd.to_numeric(df["apply_cnt"], errors="coerce")
    return df


def update_status(changes):
    """상태·가능성·메모를 저장한다. changes: [{'job_id', 'state', 'chance', 'memo'}]"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = connect()
    for c in changes:
        conn.execute("""
            UPDATE status
            SET state = :state, chance = :chance, memo = :memo, updated_at = :now
            WHERE job_id = :job_id
        """, {**c, "now": now})
    conn.commit()
    conn.close()


def auto_drop(words):
    """제목에 제외어가 있는 '신규' 공고를 DROP으로 바꾸고, 걸린 단어를 메모에 남긴다."""
    if not words:
        return 0
    conn = connect()
    count = 0
    for w in words:
        cur = conn.execute(
            """UPDATE status
               SET state = 'DROP', memo = '제외어: ' || ?,
                   updated_at = datetime('now', 'localtime')
               WHERE state = '신규' AND COALESCE(memo, '') = ''
                 AND job_id IN (SELECT job_id FROM jobs WHERE instr(title, ?) > 0)""",
            (w, w),
        )
        count += cur.rowcount
    conn.commit()
    conn.close()
    return count


def ensure_jobtype():
    """status 테이블에 '유형' 칸(jobtype)이 없으면 추가한다."""
    conn = connect()
    cols = [r[1] for r in conn.execute("PRAGMA table_info(status)")]
    if "jobtype" not in cols:
        conn.execute("ALTER TABLE status ADD COLUMN jobtype TEXT DEFAULT ''")
        conn.commit()
    conn.close()


def update_jobtype(records):
    """자동 저장 때 유형을 저장한다. records: [{'job_id': ..., 'jobtype': ...}]"""
    conn = connect()
    conn.executemany("UPDATE status SET jobtype = :jobtype WHERE job_id = :job_id", records)
    conn.commit()
    conn.close()