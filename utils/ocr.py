import subprocess
import shlex
from pathlib import Path
from config.settings import OCR_LANGS

def run_ocrmypdf(src: Path, dst: Path) -> tuple[bool, str]:
    cmd = f"ocrmypdf --optimize 0 --force-ocr -l {OCR_LANGS} {shlex.quote(str(src))} {shlex.quote(str(dst))}"
    try:
        out = subprocess.run(cmd, shell=True, capture_output=True, text=True, check=False)
        ok = (out.returncode == 0)
        log = (out.stdout or "") + "\n" + (out.stderr or "")
        return ok, log
    except Exception as e:
        return False, f"Exception: {e}"