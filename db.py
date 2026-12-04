"""SQLite 저장 모듈 — 공고(jobs)와 내 판단(status)을 따로 보관한다."""
import sqlite3
from datetime import datetime

import pandas as pd

DB_PATH = "jobs.db"


def connect():
    return sqlite3.connect(DB_PATH)


def init_db():
    """테이블이 없으면 만든다. 이미 있으면 아무것도 하지 않는다."""
    with connect() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                job_id     TEXT PRIMARY KEY,
                company    TEXT,
                title      TEXT,
                location   TEXT,
                experience TEXT,
                salary     TEXT,
                posted     TEXT,
                deadline   TEXT,
                apply_cnt  TEXT,
                url        TEXT,
                first_seen TEXT,
                last_seen  TEXT
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS status (
                job_id     TEXT PRIMARY KEY,
                state      TEXT DEFAULT '신규',
                chance     TEXT DEFAULT '',
                memo       TEXT DEFAULT '',
                updated_at TEXT
            )
        """)
        # ★ 기존 DB에 검색어 열이 없으면 추가한다 (DB를 지우지 않고 구조만 바꾸기)
        cols = [row[1] for row in con.execute("PRAGMA table_info(jobs)")]
        if "keyword" not in cols:
            con.execute("ALTER TABLE jobs ADD COLUMN keyword TEXT")


def save_jobs(rows):
    """공고를 저장하고, 새로 추가된 건수를 돌려준다.
    이미 있는 공고는 내용만 갱신하고 status는 건드리지 않는다."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    new_count = 0
    with connect() as con:
        for r in rows:
            r = {"keyword": "", **r, "now": now}   # ★ 검색어가 없으면 빈칸
            # 상태 행은 처음 본 공고일 때만 만든다 (있으면 무시)
            cur = con.execute(
                "INSERT OR IGNORE INTO status (job_id) VALUES (:job_id)", r
            )
            new_count += cur.rowcount   # 새 공고면 1, 이미 있으면 0
            # 공고는 없으면 추가, 있으면 바뀔 수 있는 항목만 갱신
            con.execute("""
                INSERT INTO jobs (job_id, company, title, location, experience,
                                  salary, posted, deadline, apply_cnt, url,
                                  first_seen, last_seen, keyword)
                VALUES (:job_id, :company, :title, :location, :experience,
                        :salary, :posted, :deadline, :apply_cnt, :url,
                        :now, :now, :keyword)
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
    return new_count


def load_jobs():
    """공고와 상태를 합쳐 표(DataFrame)로 돌려준다."""
    with connect() as con:
        df = pd.read_sql_query("""
            SELECT j.job_id, s.state, s.chance, j.company, j.title,
                   j.location, j.experience, j.salary, j.posted,
                   j.deadline, j.apply_cnt, j.keyword, j.url, s.memo,
                   j.first_seen
            FROM jobs j
            JOIN status s ON s.job_id = j.job_id
            ORDER BY substr(j.first_seen, 1, 10) DESC, j.deadline
        """, con)
    # ★ 지원자수를 숫자로 (엑셀에서 숫자 정렬이 되도록)
    df["apply_cnt"] = pd.to_numeric(df["apply_cnt"], errors="coerce")
    return df


def update_status(changes):
    """화면에서 고친 상태·가능성·메모를 저장한다.
    changes: [{"job_id": ..., "state": ..., "chance": ..., "memo": ...}, ...]"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with connect() as con:
        for c in changes:
            con.execute("""
                UPDATE status
                SET state = :state, chance = :chance, memo = :memo,
                    updated_at = :now
                WHERE job_id = :job_id
            """, {**c, "now": now})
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