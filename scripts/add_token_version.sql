-- 添加 token_version 列，用于踢人功能（同一账户新登录时旧会话失效）
-- 执行方式：mysql -u用户名 -p 数据库名 < scripts/add_token_version.sql

ALTER TABLE users ADD COLUMN token_version INT NOT NULL DEFAULT 0;

-- 为已有 token 的用户设置初始版本号（已有会话保持有效）
UPDATE users SET token_version = 1 WHERE token IS NOT NULL AND token != '';
