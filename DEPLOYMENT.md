# Deployment Guide

## Environment Setup

### Required Environment Variables

Set all variables before starting the application:

| Variable | Required | Example | Description |
|----------|----------|---------|-------------|
| `JWT_SECRET_KEY` | Yes | `openssl rand -hex 32` | JWT signing secret |
| `Web_DB_HOST` | Yes | `127.0.0.1` | MySQL host |
| `Web_DB_USER` | Yes | `household_user` | MySQL username |
| `Web_DB_PASS` | Yes | — | MySQL password |
| `Web_DB_NAME` | Yes | `household_assets` | MySQL database name |
| `API_HOST` | No | `0.0.0.0` | Bind address |
| `API_PORT` | No | `8000` | Server port |
| `API_RELOAD` | No | `false` | Auto-reload (dev only) |
| `API_WORKERS` | No | `2` | Uvicorn workers |

Generate a secure JWT secret:

```bash
openssl rand -hex 32
```

## Database Preparation

1. Create the MySQL database and user:

```sql
CREATE DATABASE household_assets CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'household_user'@'%' IDENTIFIED BY 'your_secure_password';
GRANT ALL PRIVILEGES ON household_assets.* TO 'household_user'@'%';
FLUSH PRIVILEGES;
```

2. Import the existing schema (tables: `daily_asset_snapshots`, `daily_asset_snapshots_rmb`, `investment_records`, `net_value`, `trade_date`, `access_users`).

## Application Launch

### Option A: Direct Uvicorn

```bash
cd backend
python main.py
```

### Option B: Uvicorn CLI

```bash
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

### Option C: systemd Service

Create `/etc/systemd/system/household-assets.service`:

```ini
[Unit]
Description=Household Assets API
After=network.target

[Service]
Type=simple
User=www-data
WorkingDirectory=/opt/household_assets/backend
Environment=JWT_SECRET_KEY=your-secret-key
Environment=Web_DB_HOST=127.0.0.1
Environment=Web_DB_USER=household_user
Environment=Web_DB_PASS=your-db-password
Environment=Web_DB_NAME=household_assets
Environment=API_HOST=0.0.0.0
Environment=API_PORT=8000
Environment=API_WORKERS=2
ExecStart=/opt/household_assets/venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Enable and start:

```bash
sudo systemctl daemon-reload
sudo systemctl enable household-assets
sudo systemctl start household-assets
```

## Reverse Proxy (nginx)

```nginx
server {
    listen 80;
    server_name your-domain.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;

    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

## SSL/TLS (Let's Encrypt)

```bash
sudo apt install certbot python3-certbot-nginx
sudo certbot --nginx -d your-domain.com
```

## Health Checks

The `/health` endpoint returns:

```json
{
  "success": true,
  "code": 200,
  "message": "服务运行正常",
  "data": {
    "status": "healthy",
    "database": "正常",
    "version": "1.0.0"
  }
}
```

Use this for load balancer health checks or monitoring (e.g., Uptime Kuma, Pingdom).

## Log Rotation

Configure logrotate for application logs:

```bash
sudo tee /etc/logrotate.d/household-assets << 'EOF'
/opt/household_assets/logs/*.log {
    daily
    rotate 30
    compress
    delaycompress
    missingok
    notifempty
    create 644 www-data www-data
}
EOF
```

## Backup Strategy

### Database Backup

```bash
# Daily backup cron job
0 2 * * * mysqldump -u household_user -p'your_password' household_assets > /backups/household_assets_$(date +\%Y\%m\%d).sql
```

### Application Backup

```bash
# Backup code and env
tar czf /backups/household_assets_app_$(date +%Y%m%d).tar.gz /opt/household_assets --exclude='__pycache__' --exclude='*.pyc'
```

## Troubleshooting

### "数据库认证失败"

Check `Web_DB_HOST`, `Web_DB_USER`, `Web_DB_PASS`, `Web_DB_NAME` environment variables.

### "服务器配置错误：JWT密钥未设置"

Set `JWT_SECRET_KEY` environment variable.

### "数据库服务器无法连接"

Verify MySQL is running and accessible from the application server:

```bash
mysql -h $Web_DB_HOST -u $Web_DB_USER -p -e "SELECT 1"
```

### Tests fail in CI

Ensure `pytest.ini` has `JWT_SECRET_KEY` set and `pythonpath = backend`.

## Security Checklist

- [ ] JWT secret is strong (≥32 hex chars) and stored securely
- [ ] MySQL user has minimal privileges (not root)
- [ ] HTTPS is enforced in production (nginx + certbot)
- [ ] Rate limiting is active (enabled by default via slowapi)
- [ ] Security headers are present (CSP, HSTS, X-Frame-Options)
- [ ] `.env` file is in `.gitignore` and never committed
- [ ] Production logs do not contain passwords or tokens
