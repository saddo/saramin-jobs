"""지원이력 업체 목록을 읽고, 공고의 회사명과 대조한다."""
import re
from pathlib import Path

LIST_PATH = Path("applied_companies.txt")


def normalize(name):
    """비교용 회사명: (주)·㈜·주식회사·공백을 지우고 소문자로."""
    name = re.sub(r"\(주\)|㈜|주식회사|\(유\)|유한회사", "", name)
    return re.sub(r"\s+", "", name).lower()


def load_applied():
    """목록 파일을 읽어 정리된 회사명 집합(set)으로 돌려준다."""
    if not LIST_PATH.exists():
        return set()
    lines = LIST_PATH.read_text(encoding="utf-8").splitlines()
    return {normalize(x) for x in lines if x.strip() and not x.startswith("#")}
EXCLUDE_PATH = Path("excluded_words.txt")


def load_excluded():
    """제외어 목록. 공고 제목에 이 단어가 있으면 자동 DROP"""
    if not EXCLUDE_PATH.exists():
        return []
    lines = EXCLUDE_PATH.read_text(encoding="utf-8").splitlines()
    return [w.strip() for w in lines if w.strip() and not w.strip().startswith("#")]