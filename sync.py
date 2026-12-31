"""jobs.db와 개인 목록 파일을 Z: 드라이브와 주고받는다 (여러 PC에서 같은 내용 보기)

사용법:
  python sync.py start   # 잠금 확인·설정 → Z:가 더 최신인 파일만 가져오기
  python sync.py push    # 내 PC → Z: 저장
  python sync.py stop    # 저장 후 잠금 해제
"""
import shutil
import socket
import sys
from datetime import datetime
from pathlib import Path

REMOTE = Path(r"Z:\dev\saramin-jobs")   # Z: 쪽 보관 폴더
FILES = ["jobs.db", "applied_companies.txt", "excluded_words.txt"]
LOCK = REMOTE / "LOCK.txt"
ME = socket.gethostname()   # 이 PC 이름


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def remote_ok():
    """Z: 보관 폴더에 닿는지 확인 (없으면 만든다)"""
    try:
        REMOTE.mkdir(parents=True, exist_ok=True)
        return True
    except OSError:
        return False


def lock_owner():
    """잠금이 있으면 (PC 이름, 시각), 없으면 None"""
    if not LOCK.exists():
        return None
    parts = LOCK.read_text(encoding="utf-8").strip().split("|")
    return parts[0], (parts[1] if len(parts) > 1 else "")


def set_lock():
    LOCK.write_text(f"{ME}|{now()}", encoding="utf-8")


def release():
    """내 PC가 건 잠금만 푼다"""
    owner = lock_owner()
    if owner and owner[0] == ME:
        LOCK.unlink()


def pull():
    """Z:가 더 최신인 파일만 가져온다. 덮기 전 내 파일은 backup 폴더에 날짜 붙여 보관"""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    for name in FILES:
        src, dst = REMOTE / name, Path(name)
        if not src.exists():
            print(f"  {name}: Z:에 없음 — 건너뜀")
            continue
        if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
            print(f"  {name}: 이 PC가 같거나 더 최신 — 그대로 둠")
            continue
        if dst.exists():
            keep = Path("backup") / f"{dst.stem}_{stamp}{dst.suffix}"
            keep.parent.mkdir(exist_ok=True)
            shutil.copy2(dst, keep)
        shutil.copy2(src, dst)
        print(f"  {name}: Z:에서 가져옴")


def push():
    """이 PC 파일을 Z:에 저장. 성공하면 True
    목록 파일(.txt)은 이 PC 것이 더 새것일 때만 올린다 (다른 PC의 예전 목록이 새 목록을 덮지 않게).
    jobs.db는 복원(매뉴얼 6-2) 때문에 늘 올린다."""
    if not remote_ok():
        return False
    for name in FILES:
        src, dst = Path(name), REMOTE / name
        if not src.exists():
            continue
        if name.endswith(".txt") and dst.exists() and dst.stat().st_mtime > src.stat().st_mtime:
            continue   # Z: 쪽 목록이 더 새것 → 덮지 않는다
        shutil.copy2(src, dst)
    return True


def start():
    if not remote_ok():
        print("Z: 드라이브에 닿지 않습니다. 이 PC 파일로 시작합니다.")
        return
    owner = lock_owner()
    if owner and owner[0] != ME:
        print(f"[주의] {owner[0]} PC에서 {owner[1]}부터 사용 중으로 표시되어 있습니다.")
        print("그 PC에서 [작업 종료]를 누르지 않고 닫았을 수 있습니다.")
        if input("그래도 이 PC에서 시작할까요? (Y/N) ").strip().upper() != "Y":
            sys.exit(1)
    pull()
    set_lock()
    print(f"잠금 설정: {ME}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "start":
        start()
    elif cmd == "push":
        print("Z:에 저장했습니다." if push() else "Z:에 닿지 않아 저장하지 못했습니다.")
    elif cmd == "stop":
        push()
        release()
        print("저장 후 잠금을 풀었습니다.")
    else:
        print(__doc__)