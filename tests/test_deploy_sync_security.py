from pathlib import Path
import re


SCRIPT_PATH = Path(__file__).parents[1] / "deploy" / "sync.sh"


def test_sync_script_requires_external_server_configuration():
    script = SCRIPT_PATH.read_text(encoding="utf-8")

    assert ': "${DEPLOY_SERVER:?' in script
    assert 'SERVER="$DEPLOY_SERVER"' in script
    assert not re.search(r'\broot@(?:\d{1,3}\.){3}\d{1,3}\b', script)
