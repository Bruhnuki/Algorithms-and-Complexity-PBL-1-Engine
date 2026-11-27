"""Every front-end script must parse as an ES module: a single bad character stops the whole page from loading."""
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "src" / "fixit" / "web"


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
@pytest.mark.parametrize("js", sorted(p.name for p in WEB.glob("*.js")))
def test_WEB1_script_parses_as_a_module(js):
    r = subprocess.run(["node", "--input-type=module", "--check"], input=(WEB / js).read_bytes(), capture_output=True)
    assert r.returncode == 0, r.stderr.decode()[:300]
