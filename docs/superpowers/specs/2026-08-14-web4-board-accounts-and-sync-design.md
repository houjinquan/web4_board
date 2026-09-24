# Web4 Board — 账户系统、公开读取与本地同步设计

**日期:** 2026-08-14  
**状态:** 已确认（grilling 2026-08-14）  
**仓库路径:** `web4_project/web4_board`  
**前置规格:** `docs/superpowers/specs/2026-08-10-web4-board-design.md`、`2026-08-12-web4-board-ui-polish-design.md`

## 1. 目标与非目标

### 1.1 目标

- **匿名可读**：打开页面不再弹 HTTP Basic；看板、详情、只读 API 全部公开。
- **账户预留**：邮箱注册 / 登录 / 登出 / 忘记密码；JWT 会话；为后续收藏、告警、小程序绑定占位。
- **刷新特权**：仅 `role=admin` 可触发 `POST /api/refresh`。
- **生产抓数策略**：阿里云不打 Yahoo。真抓数在本机；`data/cache` + `data/parquet` 用脚本同步到服务器。服务器上的刷新按钮只根据已有 parquet **重建 cache**。
- **注册发信**：v1 **不接 SMTP**（D1）。邮箱字段保留，`email_verified` 恒为可登录。SMTP 作为后续增量。

### 1.2 非目标

- OAuth / 微信 / 手机号。
- Refresh token、多设备吊销列表。
- 真实发信（注册验证信、重置信）。SMTP 配置项可预留但不实现发送。
- 用户收藏、告警、评论。
- 更换 Yahoo 以外的美股/亚太数据源。
- 前端框架；仍为静态 HTML + `app.js`。
- Nginx `auth_basic`。

## 2. 已确认决策

| 项 | 选择 |
|---|---|
| 账户目的 | 为后续功能预留（B） |
| 读 API | 匿名开放 |
| 刷新 | 仅 admin（P2） |
| 注册 | 邮箱+密码；v1 不发验证信（D1）；未验证可登录 |
| 忘记密码 | 要；无 SMTP 时用令牌表 + 本地可暴露令牌 / 生产用 CLI 应急 |
| 存储 | SQLite + JWT |
| 登录名 | 邮箱唯一 |
| Token | `Authorization: Bearer` + `localStorage`；7 天；无 refresh token |
| 密码 | 最短 8 位 |
| 注册冲突 | 明确返回「邮箱已注册」 |
| UI | 页头右上角；登录/注册/忘记密码均为弹层 |
| 公网刷新按钮 | **B**：按钮保留；admin 点击后**不打外网**，只 rebuild cache |
| 服务器 timer | **停掉** `web4-board-asia.timer` / `web4-board-us.timer` |
| 同步 | `data/cache` + `data/parquet`；`scripts/sync_to_aliyun.py` |

### 2.1 grilling 未写死、本规格锁定的缺口

| 缺口 | 锁定 |
|---|---|
| 无 SMTP 如何完成忘记密码 | 见 §5.4：重置令牌写入 SQLite；仅当 `WEB4_BOARD_EXPOSE_RESET_TOKEN=1` 时响应带回明文 token（本地测流）。生产默认不回传。应急：`python -m scripts.set_password`。 |
| 本机 vs 服务器刷新语义 | `WEB4_BOARD_REFRESH_INGEST=1`（本机默认）走现有 ingest；`=0`（阿里云）只 `markets_cache_rebuild`。 |
| 谁是 admin | 环境变量 `WEB4_BOARD_ADMIN_EMAIL`；该邮箱注册时 `role=admin`，或启动时若用户已存在则提升。 |
| JWT 密钥 | `WEB4_BOARD_JWT_SECRET`（必填，生产放 `/etc/web4-board.env`）。 |

## 3. 认证模型

### 3.1 去掉 HTTP Basic

删除（或停用）`api/auth.py` 的 `verify_basic`。所有 `GET /api/*` 与 `GET /api/refresh/status` **不再** `Depends(verify_basic)`。

Nginx 示例去掉 `auth_basic`。`/etc/web4-board.env` 不再需要 `WEB4_BOARD_USER` / `WEB4_BOARD_PASSWORD`。

### 3.2 用户表（SQLite）

路径：`data/auth.sqlite`（gitignore；测试用 tmp）。

```
users
  id            INTEGER PK
  email         TEXT UNIQUE NOT NULL   -- 存小写
  password_hash TEXT NOT NULL          -- bcrypt
  role          TEXT NOT NULL          -- 'user' | 'admin'
  email_verified INTEGER NOT NULL DEFAULT 0
  created_at    TEXT NOT NULL          -- UTC ISO

password_reset_tokens
  id         INTEGER PK
  user_id    INTEGER NOT NULL
  token_hash TEXT NOT NULL             -- sha256(token)
  expires_at TEXT NOT NULL             -- UTC ISO，默认 +1h
  used_at    TEXT NULL
```

依赖：`bcrypt`、`PyJWT`。密码哈希用 bcrypt；不在日志打印密码或明文 JWT。

### 3.3 JWT

- Header：`Authorization: Bearer <jwt>`
- Payload：`sub` = user id（字符串）、`email`、`role`、`exp`（7 天）、`iat`
- 算法：HS256
- 前端：`localStorage` key `web4_board_token`
- 缺密钥：进程启动失败（生产）或测试里 monkeypatch

无 refresh token：过期后弹层重新登录。

## 4. 账户 API

前缀 `/api/auth`。全部 `Cache-Control: no-store`（已有中间件覆盖 `/api/`）。

| Method | Path | 鉴权 | 说明 |
|---|---|---|---|
| `POST` | `/api/auth/register` | 无 | 注册 |
| `POST` | `/api/auth/login` | 无 | 登录 |
| `GET` | `/api/auth/me` | Bearer | 当前用户 |
| `POST` | `/api/auth/forgot` | 无 | 申请重置 |
| `POST` | `/api/auth/reset` | 无 | 持 token 设新密码 |

### 4.1 `POST /api/auth/register`

```json
{ "email": "a@b.com", "password": "xxxxxxxx" }
```

校验：邮箱格式；密码长度 ≥ 8。邮箱规范化为小写 trim。

- 邮箱已存在 → **409** `{ "detail": "邮箱已注册" }`
- 成功 → **201** `{ "token": "<jwt>", "user": { "email", "role", "email_verified" } }`
- 若 `email == WEB4_BOARD_ADMIN_EMAIL`（大小写不敏感）→ `role=admin`，否则 `user`
- `email_verified=false`

### 4.2 `POST /api/auth/login`

```json
{ "email": "a@b.com", "password": "xxxxxxxx" }
```

失败（邮箱不存在或密码错）→ **401** `{ "detail": "邮箱或密码错误" }`（不暴露哪个错）。  
成功 → **200** 同注册的 `{ token, user }`。

### 4.3 `GET /api/auth/me`

无/坏 token → **401**。  
成功 → `{ "email", "role", "email_verified" }`。

### 4.4 忘记密码

`POST /api/auth/forgot` `{ "email": "a@b.com" }`

- 无论邮箱是否存在，**一律 200** `{ "ok": true }`（防枚举；与注册的明确 409 不同）。
- 若用户存在：作废该用户未使用的旧 token，写入新 token（明文 32 字节 urlsafe，库中只存 hash），1 小时过期。
- 若 `WEB4_BOARD_EXPOSE_RESET_TOKEN=1`：**额外**返回 `"reset_token": "..."`，仅供本机把流程跑通。
- 生产不设该变量；不发信。UI 文案：邮件未启用时提示用管理员重置。

`POST /api/auth/reset`

```json
{ "email": "a@b.com", "token": "...", "password": "newpassword" }
```

- token 无效/过期/已用 → **400**
- 成功 → **200** `{ "ok": true }`，`used_at` 置当前时间；**不**自动登录（清前端 token，请重新登录）

应急 CLI：

```bash
python -m scripts.set_password --email a@b.com --password 'newpass'
```

只改 hash，不发 JWT。

## 5. 刷新权限与语义

### 5.1 谁能刷新

| 端点 | 匿名 | 已登录 user | admin |
|---|---|---|---|
| `GET /api/summary` 等读接口 | ✓ | ✓ | ✓ |
| `GET /api/refresh/status` | ✓ | ✓ | ✓ |
| `POST /api/refresh` | 401 | 403 | 202 / 409 |

依赖：`verify_admin`（解析 Bearer，`role==admin`）。

前端：未登录或非 admin **隐藏**页头 / 卡片 / 详情上的 ↻。访客看不到刷新入口。

### 5.2 ingest vs rebuild

`WEB4_BOARD_REFRESH_INGEST`：

| 值 | 环境 | `POST /api/refresh` 后台任务 |
|---|---|---|
| `1` / 未设 | 本机开发 | 维持现状：`refresh_market(..., mode="intraday")` 打外网 |
| `0` | 阿里云 | **禁止 ingest**。`scope=all`：对每个 market `rebuild_market_cache` + summary；`scope=market`：单市场 rebuild + summary |

失败时仍写 `refresh_status.json` 的 `failed` / `error`，并释放 `RefreshLock`。

阿里云 systemd 去掉（disable + stop）asia/us timer，避免定时打 Yahoo。API 服务保留。

## 6. 前端（右上角弹层）

`header-actions` 在语言选择左侧或右侧增加账户区（语言 select 与刷新按钮仍在）：

- 未登录：按钮「登录」；点开弹层，可切到「注册」「忘记密码」。
- 已登录：显示邮箱（过长截断）+ 下拉「登出」。admin 另可见刷新按钮。

弹层字段：

- 登录：邮箱、密码、提交、链到注册 / 忘记密码
- 注册：邮箱、密码、提交
- 忘记密码：邮箱 → 成功提示；若响应含 `reset_token` 则在弹层展示并切到重置表单（token 预填）
- 重置：邮箱、token、新密码

`api()` / `postRefresh` 在已有 token 时带 `Authorization: Bearer`。  
401/403 刷新：toast「需要管理员登录」。  
登出：删 `web4_board_token`，不调后端。

i18n：`zh-CN` / `zh-TW` / `en` / `ja` / `ko` 增加 `auth.*` 键。

不新增路由页（无 `#/login`）。

## 7. 同步脚本

`scripts/sync_to_aliyun.py`

1. 本机先自己刷新（脚本**不**负责抓数；只同步已有文件）。
2. `scp`/`rsync` 同步：
   - `data/cache/` → `aliyun:/opt/projects/web4_board/data/cache/`
   - `data/parquet/` → `aliyun:/opt/projects/web4_board/data/parquet/`
3. SSH 目标默认 host `aliyun`，远程根目录默认 `/opt/projects/web4_board`，可用参数覆盖。
4. 排除 `__pycache__`、`*.tmp`、sqlite 锁文件。
5. **不同步** `data/auth.sqlite`（账户库留在服务器）。
6. 同步 cache json 时依赖现有 atomic write 的最终文件；脚本按目录覆盖即可，不强制停 API。
7. Windows：通过已配置的 `ssh`/`scp`（OpenSSH）。优先 `scp -r`；若本机有 rsync 再用 rsync。

推荐工作流：

```text
本机：页面刷新或 python -m jobs.*  →  python -m scripts.sync_to_aliyun
服务器：只 serve；admin 点刷新 = 用刚同步的 parquet 重建 cache（一般不必点）
```

## 8. 测试

- 读 API：无 Authorization 返回 200（替换 `test_summary_requires_auth`）。
- 注册 201、重复邮箱 409「邮箱已注册」、短密码 422。
- 登录成功发 JWT；错密 401。
- `/api/auth/me` 无 token 401；有 token 200。
- 普通用户 `POST /api/refresh` → 403；admin → 202。
- `REFRESH_INGEST=0` 时 refresh 不调用 yahoo（mock ingest 断言未调用）。
- forgot：不存在的邮箱也 200；expose 时返回 token，reset 后可登录新密码。
- 不把 Basic 残留在测试里。

## 9. 部署变更清单（阿里云）

1. 更新代码后 `pip install -r requirements.txt`（PyJWT、bcrypt）。
2. `/etc/web4-board.env`：`WEB4_BOARD_JWT_SECRET`、`WEB4_BOARD_ADMIN_EMAIL`、`WEB4_BOARD_REFRESH_INGEST=0`；删 Basic 账号。
3. `systemctl stop/disable web4-board-asia.timer web4-board-us.timer`
4. `systemctl restart web4-board-api`
5. Nginx 确认无 `auth_basic`
6. 用本机 admin 邮箱在公网注册一次（或 CLI 建用户后提升 role）

## 10. 明确不做（防范围膨胀）

- 登录限流 / 验证码 / 2FA
- Cookie 会话、CSRF（Bearer 不走 Cookie）
- 邮箱改密前再确认旧密码以外的「改邮箱」
- Playwright / Yahoo 代理 / 新数据源
