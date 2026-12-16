-- 为资产账户增加“是否境外”标识，默认 0，由后台账户管理页面维护。
ALTER TABLE asset_accounts
ADD COLUMN 是否境外 TINYINT(1) NOT NULL DEFAULT 0 AFTER 类型;
