from pathlib import Path
import shutil
import subprocess

import pytest


def test_превью_и_параметры():
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node.js не установлен')
    script = Path(__file__).with_name('web_ui.mjs')
    result = subprocess.run([node, str(script)], capture_output=True, encoding='utf-8', timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
