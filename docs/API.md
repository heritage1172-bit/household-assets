# API Documentation

> Also available as interactive OpenAPI docs at `http://localhost:8000/docs`

## Authentication

All protected endpoints require an `Authorization: Bearer <token>` header.

Obtain a token via `POST /api/login`.

---

## Auth Endpoints

### POST /api/login

Authenticate and receive a JWT token.

**Request:**

```json
{
  "username": "test_admin",
  "password": "yourpassword123"
}
```

**Constraints:** `username` 1-50 chars, `password` 8-128 chars.

**Response (200):**

```json
{
  "success": true,
  "code": 200,
  "message": "登录成功",
  "data": {
    "token": "eyJhbGciOiJIUzI1NiIs...",
    "expires_in": 3600,
    "username": "test_admin",
    "role": "admin",
    "permissions": []
  }
}
```

**Response (401):**

```json
{
  "success": false,
  "code": 401,
  "message": "用户名或密码错误"
}
```

**Rate limit:** 5 requests per minute per IP.

---

### GET /api/me

Get current user information.

**Headers:** `Authorization: Bearer <token>`

**Response (200):**

```json
{
  "success": true,
  "code": 200,
  "message": "获取用户信息成功",
  "data": {
    "username": "test_admin",
    "role": "admin",
    "permissions": []
  }
}
```

---

### POST /api/register

Create a new user (admin only).

**Headers:** `Authorization: Bearer <admin-token>`

**Request:**

```json
{
  "username": "newuser",
  "password": "securepassword123"
}
```

**Response (200):**

```json
{
  "success": true,
  "code": 200,
  "message": "用户注册成功"
}
```

**Response (400):** Username already exists.

**Response (403):** Non-admin user.

---

### POST /api/change-password

Change current user's password.

**Headers:** `Authorization: Bearer <token>`

**Request:**

```json
{
  "old_password": "currentpassword123",
  "new_password": "newpassword12345"
}
```

**Constraints:** Both passwords 8-128 chars.

**Response (200):**

```json
{
  "success": true,
  "code": 200,
  "message": "密码修改成功，请重新登录"
}
```

**Rate limit:** 5 requests per minute per IP.

---

## Investment Data Endpoints

### GET /api/init

Get filter initialization data (accounts, holders, names, portfolio types).

**Headers:** `Authorization: Bearer <token>`

**Response (200):**

```json
{
  "success": true,
  "code": 200,
  "message": "获取成功",
  "data": {
    "accounts": ["富途证券", "华宝证券"],
    "holders": ["胡向方", "张虹"],
    "names": ["腾讯控股", "贵州茅台"],
    "portfolio_types": ["股票", "基金"],
    "max_date": "2024-01-15"
  }
}
```

> Note: Restricted users only see accounts/holders they have permission for.

---

### POST /api/data

Query investment records with filters.

**Headers:** `Authorization: Bearer <token>`

**Request:**

```json
{
  "date": "2024-01-15",
  "account": "富途证券",
  "holder": "胡向方",
  "code": "00700",
  "name": "腾讯控股",
  "portfolioType": "股票"
}
```

All fields are optional. `date` must be `YYYY-MM-DD` format.

**Response (200):**

```json
{
  "success": true,
  "code": 200,
  "message": "查询成功",
  "data": [
    {
      "日期": "2024-01-15",
      "账户": "富途证券",
      "持有人": "胡向方",
      "代码": "00700",
      "名称": "腾讯控股",
      "计算金额": 100000.00,
      "累计收益": 5000.00,
      "日收益": 200.00
    }
  ]
}
```

**Response (400):** Invalid date format.

---

### POST /api/stats

Get aggregated statistics for a date range.

**Headers:** `Authorization: Bearer <token>`

**Request:**

```json
{
  "start_date": "2024-01-01",
  "end_date": "2024-01-31",
  "portfolioType": "股票"
}
```

**Response (200):**

```json
{
  "success": true,
  "code": 200,
  "message": "统计成功",
  "data": {
    "total_records": 150,
    "total_income": 12500.50,
    "by_account": [
      {"account": "富途证券", "income": 8000.00, "amount": 500000.00}
    ]
  }
}
```

---

### GET /api/dates

Get available dates for an account/holder combination.

**Headers:** `Authorization: Bearer <token>`

**Query params:** `account`, `holder`

**Response (200):**

```json
{
  "success": true,
  "code": 200,
  "data": ["2024-01-01", "2024-01-02", "2024-01-03"]
}
```

---

### POST /api/accounts

Get holders for a given account.

**Headers:** `Authorization: Bearer <token>`

**Request:**

```json
{
  "account": "富途证券"
}
```

**Response (200):**

```json
{
  "success": true,
  "code": 200,
  "data": ["胡向方", "张虹"]
}
```

---

### GET /api/portfolio-types

Get all portfolio types.

**Headers:** `Authorization: Bearer <token>`

**Response (200):**

```json
{
  "success": true,
  "code": 200,
  "data": ["股票", "基金", "债券", "现金"]
}
```

---

## Admin Endpoints

All admin endpoints require an admin JWT token.

### GET /api/admin/users

List all users.

**Headers:** `Authorization: Bearer <admin-token>`

**Response (200):**

```json
{
  "success": true,
  "code": 200,
  "data": [
    {"username": "test_admin", "role": "admin", "permissions_count": 0},
    {"username": "huxf", "role": "user", "permissions_count": 2}
  ]
}
```

---

### POST /api/admin/users

Create a new user with role and permissions.

**Headers:** `Authorization: Bearer <admin-token>`

**Request:**

```json
{
  "username": "newuser",
  "password": "securepass123",
  "role": "user",
  "permissions": [
    {"account": "富途证券", "holder": "胡向方", "coefficient": 1.0}
  ]
}
```

**Constraints:** `role` must be `"admin"` or `"user"`. `coefficient` must be 0.0-1.0.

**Response (200):**

```json
{
  "success": true,
  "code": 200,
  "message": "用户创建成功"
}
```

---

### PUT /api/admin/users/{username}

Update a user's password, role, or permissions.

**Headers:** `Authorization: Bearer <admin-token>`

**Request:**

```json
{
  "password": "updatedpass123",
  "role": "admin",
  "permissions": []
}
```

All fields optional. Only provided fields are updated.

**Response (200):**

```json
{
  "success": true,
  "code": 200,
  "message": "用户更新成功"
}
```

**Response (404):** User not found.

---

### DELETE /api/admin/users/{username}

Delete a user (cannot delete self).

**Headers:** `Authorization: Bearer <admin-token>`

**Response (200):**

```json
{
  "success": true,
  "code": 200,
  "message": "用户删除成功"
}
```

**Response (400):** Cannot delete current admin.

**Response (404):** User not found.

---

## Health Check

### GET /health

Check service and database health.

**Auth:** None

**Response (200):**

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

**Response (200, DB error):**

```json
{
  "success": true,
  "code": 200,
  "message": "服务运行正常",
  "data": {
    "status": "healthy",
    "database": "异常：Connection refused",
    "version": "1.0.0"
  }
}
```

---

## Error Response Format

All errors use this envelope:

```json
{
  "success": false,
  "code": 400,
  "message": "错误描述"
}
```

Common status codes:

| Code | Meaning |
|------|---------|
| 400 | Bad Request (validation error) |
| 401 | Unauthorized (missing/invalid token) |
| 403 | Forbidden (insufficient permissions) |
| 404 | Not Found |
| 429 | Too Many Requests (rate limited) |
| 500 | Internal Server Error |
