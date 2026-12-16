from pathlib import Path
import re


SCRIPT_PATH = Path(__file__).parents[1] / "deploy" / "sync.sh"


def test_sync_script_requires_external_server_configuration():
    script = SCRIPT_PATH.read_text(encoding="utf-8")

    assert ': "${DEPLOY_SERVER:?' in script
    assert 'SERVER="$DEPLOY_SERVER"' in script
    assert not re.search(r'\broot@(?:\d{1,3}\.){3}\d{1,3}\b', script)


def test_sync_script_syncs_env_separately_with_restricted_permissions():
    script = SCRIPT_PATH.read_text(encoding="utf-8")

    assert "--exclude '.env'" in script
    assert "\"$LOCAL_DIR/\"" in script
    assert 'rsync -avz --chmod=F600 "$ENV_FILE" "$SERVER:$REMOTE_DIR/.env"' in script
    assert "chmod 600 '$REMOTE_DIR/.env'" in script
    assert 'git -C "$LOCAL_DIR" check-ignore -q .env' in script
    assert 'git -C "$LOCAL_DIR" ls-files --error-unmatch .env' in script


def test_sync_script_loads_deploy_config_outside_repository():
    script = SCRIPT_PATH.read_text(encoding="utf-8")

    assert 'DEPLOY_CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/household-assets/deploy.env"' in script
    assert 'source "$DEPLOY_CONFIG"' in script
    assert script.index('source "$DEPLOY_CONFIG"') < script.index(': "${DEPLOY_SERVER:?')
