"""Run the 25 final reader regression scripts from the repository root."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

CASES = ["final_flyout",
    "preferences",
    "reader_tools",
    "cards",
    "identity",
    "read_memo",
    "sender_side",
    "photo_text_mentions",
    "chat_ja",
    "toolbar_guard_position",
    "background_layout",
    "history_recovery",
    "viewport_images",
    "photo_capture",
    "motion",
    "gesture",
    "stream",
    "tile",
    "resize",
    "follow",
    "cursor",
    "merge_checks",
    "dispatch",
    "selection",
    "koto_media"]
if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    failed = []
    with tempfile.TemporaryDirectory(prefix='koto-tests-') as profile:
        for case in CASES:
            print('TEST', case, flush=True)
            res = subprocess.run([sys.executable, '-B', '-I', f'work/test_{case}.py'],
                                 cwd=root, env=dict(os.environ, LOCALAPPDATA=profile))
            if res.returncode:
                failed.append(case)
    print(f'{len(CASES) - len(failed)}/{len(CASES)} passed', failed)
    sys.exit(int(bool(failed)))
