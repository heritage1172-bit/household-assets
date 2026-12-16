# Public History Reset Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将公开 GitHub 仓库重置为一个不含已知秘密的新根提交，并在仓库外保留完整、可验证且不会被默认推送的本地历史备份。

**Architecture:** 先用 Git bundle 备份全部本地引用，再通过测试驱动移除当前快照的数据库凭据并匿名化真实测试用户名。验证清理后的文件树后，用 `git commit-tree` 从该树创建无父提交的新根提交，带 lease 强制替换远程 `main`，删除其他远程分支，并把默认 push refspec 固定为 `main`。

**Tech Stack:** Git、GitHub CLI、Python 3.11、pytest、mysql-connector-python、Shell

---

## 文件结构

- Modify: `.gitignore` — 阻止 bundle 和校验文件被误提交。
- Modify: `scripts/add_indexes.py` — 删除数据库配置回退值，提供可测试的严格环境变量读取函数。
- Create: `tests/test_add_indexes.py` — 验证数据库配置完整性检查和环境变量映射。
- Modify: 当前受版本控制的文档和测试文件 — 将真实测试用户名改为 `test_admin`，将用户绝对路径改为 `~/`。
- Existing: `docs/superpowers/specs/2026-12-16-public-history-reset-design.md` — 已批准设计。
- Create: `docs/superpowers/plans/2026-12-16-public-history-reset.md` — 本执行计划。
- Create outside repository: `~/Projects/household-assets-history-before-public-reset-20261216.bundle` — 完整旧历史备份。
- Create outside repository: `~/Projects/household-assets-history-before-public-reset-20261216.bundle.sha256` — 备份校验值。

### Task 1: 创建并验证本地历史备份

**Files:**
- Create outside repository: `~/Projects/household-assets-history-before-public-reset-20261216.bundle`
- Create outside repository: `~/Projects/household-assets-history-before-public-reset-20261216.bundle.sha256`

- [ ] **Step 1: 确认目标文件不存在且位于仓库外**

```bash
backup="$HOME/Projects/household-assets-history-before-public-reset-20261216.bundle"
test ! -e "$backup"
test ! -e "$backup.sha256"
case "$backup" in "$PWD"/*) exit 1 ;; esac
```

Expected: exit 0，无输出。

- [ ] **Step 2: 创建包含所有引用的 bundle**

```bash
git bundle create "$backup" --all
chmod 600 "$backup"
```

Expected: bundle 创建成功，权限仅允许当前用户读写。

- [ ] **Step 3: 验证 bundle 并生成校验值**

```bash
git bundle verify "$backup"
shasum -a 256 "$backup" > "$backup.sha256"
chmod 600 "$backup.sha256"
```

Expected: `git bundle verify` 报告 bundle 完整；两个文件权限均为 `600`。

- [ ] **Step 4: 验证可从 bundle 读取当前提交**

```bash
git bundle list-heads "$backup"
```

Expected: 输出包含 `security/public-history-reset`、`main` 及旧本地引用；不执行任何 push。

### Task 2: 以测试驱动方式移除数据库硬编码凭据

**Files:**
- Create: `tests/test_add_indexes.py`
- Modify: `scripts/add_indexes.py:4-14,58-73,117-126`

- [ ] **Step 1: 为严格配置读取编写失败测试**

Create `tests/test_add_indexes.py`:

```python
import importlib.util
from pathlib import Path

import pytest


SCRIPT_PATH = Path(__file__).parents[1] / "scripts" / "add_indexes.py"
REQUIRED_ENV = {
    "Web_DB_HOST": "db.example.internal",
    "Web_DB_USER": "indexer",
    "Web_DB_PASS": "test-only-password",
    "Web_DB_NAME": "household_assets_test",
}


def load_script_module():
    spec = importlib.util.spec_from_file_location("add_indexes", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_get_db_config_returns_environment_values(monkeypatch):
    module = load_script_module()
    for name, value in REQUIRED_ENV.items():
        monkeypatch.setenv(name, value)

    assert module.get_db_config() == {
        "host": REQUIRED_ENV["Web_DB_HOST"],
        "user": REQUIRED_ENV["Web_DB_USER"],
        "password": REQUIRED_ENV["Web_DB_PASS"],
        "database": REQUIRED_ENV["Web_DB_NAME"],
    }


@pytest.mark.parametrize("missing_name", REQUIRED_ENV)
def test_get_db_config_rejects_missing_environment_variable(monkeypatch, missing_name):
    module = load_script_module()
    for name, value in REQUIRED_ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv(missing_name)

    with pytest.raises(RuntimeError, match=missing_name):
        module.get_db_config()
```

- [ ] **Step 2: 运行测试并确认失败**

Run:

```bash
./backend/venv/bin/python -m pytest tests/test_add_indexes.py -q
```

Expected: FAIL，原因是模块没有 `get_db_config`。

- [ ] **Step 3: 实现严格环境变量配置**

Replace the module-level `DB_CONFIG` in `scripts/add_indexes.py` with:

```python
REQUIRED_DB_ENV_VARS = {
    "host": "Web_DB_HOST",
    "user": "Web_DB_USER",
    "password": "Web_DB_PASS",
    "database": "Web_DB_NAME",
}


def get_db_config():
    """从环境变量读取数据库配置，缺少任一项时拒绝继续。"""
    missing = [
        env_name
        for env_name in REQUIRED_DB_ENV_VARS.values()
        if not os.environ.get(env_name)
    ]
    if missing:
        raise RuntimeError(f"缺少必需环境变量: {', '.join(missing)}")
    return {
        key: os.environ[env_name]
        for key, env_name in REQUIRED_DB_ENV_VARS.items()
    }
```

Change `check_existing_indexes` to receive `database`:

```python
def check_existing_indexes(cursor, database, table, index_name):
    """检查索引是否已存在"""
    cursor.execute(
        "SELECT COUNT(*) FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND INDEX_NAME = %s",
        (database, table, index_name)
    )
    return cursor.fetchone()[0] > 0
```

At the start of `main`, resolve configuration before connecting:

```python
def main():
    conn = None
    cursor = None
    try:
        db_config = get_db_config()
        conn = mysql.connector.connect(**db_config)
        cursor = conn.cursor()
        print(f"已连接数据库: {db_config['database']}@{db_config['host']}")
```

Call the helper and final verification query with the resolved database name:

```python
            if check_existing_indexes(
                cursor, db_config["database"], table, index_name
            ):
                existing.add((table, index_name))
```

```python
                (db_config["database"], table)
```

Catch `RuntimeError` before the MySQL exception, and only close `cursor` when it exists:

```python
    except RuntimeError as exc:
        print(f"配置错误: {exc}", file=sys.stderr)
        sys.exit(1)
    except mysql.connector.Error as exc:
        print(f"数据库错误: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()
            print("\n连接已关闭。")
```

- [ ] **Step 4: 运行专项测试并确认通过**

```bash
./backend/venv/bin/python -m pytest tests/test_add_indexes.py -q
```

Expected: 5 passed。

### Task 3: 匿名化当前公开快照并保护备份文件

**Files:**
- Modify: `.gitignore`
- Modify: all tracked UTF-8 text files containing the current `TEST_USERNAME`

- [ ] **Step 1: 为 bundle 添加忽略规则**

Append to `.gitignore`:

```gitignore

# Local Git history backups
*.bundle
*.bundle.sha256
```

- [ ] **Step 2: 用本地 `.env` 值定位并替换真实用户名**

Run a Python script that reads `TEST_USERNAME` without printing it, replaces standalone occurrences with `test_admin`, and normalizes resulting `~/` paths to `~/`:

```bash
./backend/venv/bin/python -I - <<'PY'
from pathlib import Path
import re
import subprocess

repo = Path.cwd()
username = None
for raw in (repo / ".env").read_text(encoding="utf-8").splitlines():
    if raw.strip().startswith("TEST_USERNAME="):
        username = raw.split("=", 1)[1].strip().strip("\"'")
        break
if not username:
    raise SystemExit("TEST_USERNAME 未配置")

pattern = re.compile(rf"(?<![A-Za-z0-9_-]){re.escape(username)}(?![A-Za-z0-9_-])")
tracked = subprocess.run(
    ["git", "ls-files", "-z"], check=True, stdout=subprocess.PIPE
).stdout.split(b"\0")
for raw_path in tracked:
    if not raw_path:
        continue
    path = Path(raw_path.decode("utf-8", errors="surrogateescape"))
    try:
        original = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    updated = pattern.sub("test_admin", original).replace("~/", "~/")
    if updated != original:
        path.write_text(updated, encoding="utf-8")
PY
```

- [ ] **Step 3: 验证当前 `.env` 的真实用户名不再出现于受控文件**

Run a scanner that exits non-zero on any exact match but never prints the value:

```bash
./backend/venv/bin/python -I - <<'PY'
from pathlib import Path
import subprocess

repo = Path.cwd()
username = next(
    raw.split("=", 1)[1].strip().strip("\"'")
    for raw in (repo / ".env").read_text(encoding="utf-8").splitlines()
    if raw.strip().startswith("TEST_USERNAME=")
)
matches = []
for raw_path in subprocess.run(
    ["git", "ls-files", "-z"], check=True, stdout=subprocess.PIPE
).stdout.split(b"\0"):
    if not raw_path:
        continue
    path = Path(raw_path.decode("utf-8", errors="surrogateescape"))
    try:
        if username in path.read_text(encoding="utf-8"):
            matches.append(str(path))
    except (UnicodeDecodeError, OSError):
        pass
if matches:
    raise SystemExit("真实测试用户名仍存在于: " + ", ".join(matches))
print("受控文件中未发现真实测试用户名")
PY
```

Expected: `受控文件中未发现真实测试用户名`。

### Task 4: 验证清理后的文件树

**Files:**
- Test: `tests/test_add_indexes.py`
- Test: existing `tests/` and `backend/tests/`

- [ ] **Step 1: 运行 Python 语法检查**

```bash
./backend/venv/bin/python -m py_compile scripts/add_indexes.py tests/test_add_indexes.py
```

Expected: exit 0。

- [ ] **Step 2: 运行完整测试集**

```bash
./backend/venv/bin/python -m pytest -q
```

Expected: 全部通过，0 failures。

- [ ] **Step 3: 检查当前受控文件不含本地敏感值**

运行脱敏扫描：读取 `.env` 中名称包含 `PASS`、`SECRET`、`TOKEN`、`KEY`、`USER`、`DATABASE_URL` 或 `DB_URL` 的值，只报告匹配的环境变量名和文件名，不打印值。允许列表为空；任何匹配均阻止继续。

Expected: 0 matches。

- [ ] **Step 4: 检查常见秘密格式和 Git diff**

扫描私钥头、GitHub/AWS/Anthropic/OpenAI/Google/Slack Token 格式，然后运行：

```bash
git diff --check
git status --short
```

Expected: 无秘密格式命中；仅显示本次预期文件修改和未跟踪的 `.claude/worktrees/`。

### Task 5: 提交清理后的旧历史末端

**Files:**
- Modify/Create: all files from Tasks 2–3

- [ ] **Step 1: 仅暂存受控修改和新测试**

```bash
git add -u
git add -- tests/test_add_indexes.py
```

Expected: `.claude/worktrees/`、`.env` 和 bundle 均不在暂存区。

- [ ] **Step 2: 检查暂存内容并提交**

```bash
git diff --cached --check
git diff --cached --stat
git commit -m "security: 清理公开快照中的敏感信息" \
  -m "Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

Expected: 提交成功，作者与提交者使用 GitHub noreply 邮箱。

### Task 6: 创建并验证单提交新根历史

**Files:**
- Git refs only; no file content changes

- [ ] **Step 1: 记录远程旧 SHA 和清理后文件树**

```bash
old_remote_main=$(git rev-parse origin/main)
clean_tree=$(git rev-parse HEAD^{tree})
printf '%s\n' "$old_remote_main" > "$(git rev-parse --git-dir)/public-reset-old-main"
```

Expected: 两个 SHA 均为 40 位对象 ID；旧 SHA 只写入 `.git` 内部。

- [ ] **Step 2: 创建带 noreply 身份的无父根提交**

```bash
root_commit=$(printf '%s\n\n%s\n' \
  'chore: 初始化公开版本' \
  'Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>' |
  git commit-tree "$clean_tree")
git branch public-root "$root_commit"
```

Expected: `public-root` 创建成功。

- [ ] **Step 3: 验证根提交结构和身份**

```bash
test "$(git rev-list --count public-root)" -eq 1
test "$(git show -s --format=%P public-root)" = ""
test "$(git show -s --format=%ae public-root)" = "272241716+heritage1172-bit@users.noreply.github.com"
test "$(git show -s --format=%ce public-root)" = "272241716+heritage1172-bit@users.noreply.github.com"
test "$(git rev-parse public-root^{tree})" = "$clean_tree"
```

Expected: 所有断言通过。

- [ ] **Step 4: 将本地 main 切换到新根并限制默认推送目标**

```bash
git branch -f main public-root
git switch main
git config --local remote.origin.push refs/heads/main:refs/heads/main
```

Expected: `main` 只有一个提交；普通 `git push` 只会推送 `main`，不会推送本地历史分支或 bundle。

### Task 7: 替换远程历史并删除旧远程分支

**Files:**
- GitHub refs only

- [ ] **Step 1: 使用精确 lease 强制替换远程 main**

```bash
old_remote_main=$(<"$(git rev-parse --git-dir)/public-reset-old-main")
git push --force-with-lease="main:$old_remote_main" origin main
```

Expected: GitHub `main` 更新为新根提交；若远程在执行期间有新提交则安全失败。

- [ ] **Step 2: 删除两个旧远程分支**

```bash
git push origin --delete backup/main-20260516 worktree-admin-trades-table-alignment
```

Expected: 两个远程分支删除成功。

- [ ] **Step 3: 刷新并验证远程引用**

```bash
git fetch --prune origin
test "$(git ls-remote --heads origin | wc -l | tr -d ' ')" -eq 1
test "$(git rev-list --count origin/main)" -eq 1
test "$(git rev-parse main)" = "$(git rev-parse origin/main)"
```

Expected: 远程仅有 `main`，`main` 只有一个提交，本地与远程一致。

- [ ] **Step 4: 验证 GitHub 页面元数据**

```bash
gh api repos/heritage1172-bit/household-assets --jq '{default_branch, forks_count, license: .license.spdx_id}'
```

Expected: `default_branch` 为 `main`，许可证为 `MIT`。

### Task 8: 最终安全核验与恢复说明

**Files:**
- No additional tracked changes

- [ ] **Step 1: 从远程新根重新扫描当前文件树**

使用与 Task 4 相同的 `.env` 精确匹配和秘密格式扫描，目标为 `origin/main` 的全部 blob。

Expected: 0 个真实密码、Token、Key、数据库账号或真实测试用户名匹配。

- [ ] **Step 2: 验证备份仍在仓库外且不可被 Git 跟踪**

```bash
backup="$HOME/Projects/household-assets-history-before-public-reset-20261216.bundle"
test -f "$backup"
test "$(stat -f '%Lp' "$backup")" = "600"
case "$backup" in "$PWD"/*) exit 1 ;; esac
git check-ignore --no-index test.bundle test.bundle.sha256
```

Expected: bundle 存在于仓库外、权限为 `600`，忽略规则生效。

- [ ] **Step 3: 报告必须由用户完成的凭据轮换**

明确列出：

1. 轮换 MySQL 用户名/密码并限制网络访问。
2. 轮换 Tushare Token。
3. 联系 GitHub Support 请求清理 PR #1 和缓存中的敏感旧对象。
4. 不将本地 bundle 上传或推送。
