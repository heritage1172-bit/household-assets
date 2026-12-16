# 公开仓库历史重置设计

## 目标

将 GitHub 公开仓库重置为一个经过秘密清理的新根提交，同时在本机仓库外保留可恢复的完整旧历史备份。公开仓库保留原 URL、Issue、Star、License 和仓库设置。

## 已确认选择

- 公开历史：只保留一个新根提交
- 旧历史备份：明文 Git bundle，文件权限 `600`
- Git 身份：GitHub noreply 邮箱
- 远程分支：最终仅保留 `main`

## 本地备份

备份文件位于仓库外：

```text
~/Projects/household-assets-history-before-public-reset-20261216.bundle
```

执行要求：

1. 使用 `git bundle create ... --all` 收录全部本地引用。
2. 使用 `git bundle verify` 验证完整性。
3. 将权限设置为 `600`。
4. 生成 SHA-256 校验文件。
5. 在 `.gitignore` 中加入 `*.bundle` 和 `*.bundle.sha256`，降低误复制回仓库后被提交的概率。
6. 不将 bundle 放入仓库目录、Git 索引或任何推送命令。

该备份包含已经泄露的历史凭据，不应上传到网盘、公共 NAS 或其他 Git 仓库。

## 公开快照清理

创建新根提交前：

1. 删除 `scripts/add_indexes.py` 中数据库主机、用户名、密码和库名的硬编码回退值。
2. 改为强制读取 `Web_DB_HOST`、`Web_DB_USER`、`Web_DB_PASS`、`Web_DB_NAME`，缺失时明确终止。
3. 将当前受版本控制文件中的真实测试登录用户名替换为虚构测试用户名，不修改本地 `.env`。
4. 保证 `.env`、`.claude/settings.local.json`、`.claude/worktrees/` 和 bundle 不进入提交。
5. 保留 MIT License。

## 验证

清理后执行：

- Python 语法与导入静态检查
- 相关测试及完整 pytest 测试集
- 当前文件秘密格式扫描
- 当前 `.env` 敏感值与待公开文件的精确匹配检查，结果不得包含密码、Token、Key 或真实数据库账号
- `git diff --check`

不启动 Uvicorn 或其他后台服务。

## 历史重建与远程发布

1. 从清理后的完整文件树创建无父提交的新根提交。
2. 作者与提交者使用：
   - `heritage1172-bit`
   - `272241716+heritage1172-bit@users.noreply.github.com`
3. 将本地 `main` 指向新根提交。
4. 使用带预期旧 SHA 校验的强制推送替换 `origin/main`。
5. 删除远程分支：
   - `backup/main-20260516`
   - `worktree-admin-trades-table-alignment`
6. 拉取并核验远程仅保留 `main`，且 `main` 只有一个可达提交。

## 风险与限制

- 数据库密码和 Tushare Token 必须在各自服务中轮换；历史重置不能使已暴露值恢复安全。
- 已合并的 PR #1、GitHub 缓存、fork、ZIP 下载和既有克隆可能继续保存旧对象。
- GitHub 当前显示 0 个 fork，但最近 14 天克隆统计为 3 次、1 个独立克隆者；该独立克隆者可能是仓库所有者本人，也可能是其他人，GitHub 不提供身份。
- 全部旧提交的公开活跃时间线将消失，Codex 申请只会看到新的单提交历史。
- 旧克隆在重置后需要重新克隆或显式重置。

## 恢复方式

如需恢复旧历史，可从本地 bundle 克隆：

```bash
git clone ~/Projects/household-assets-history-before-public-reset-20261216.bundle household-assets-history-restored
```

恢复操作只在本地进行，不应将旧引用重新推送到公开仓库。
