import shutil
import subprocess
from pathlib import Path

import pytest

CHECK = Path(__file__).parent / "js" / "mannequin_check.js"


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_mannequin_renderer():
    r = subprocess.run(["node", str(CHECK)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
    assert "mannequin ok" in r.stdout
