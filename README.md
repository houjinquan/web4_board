# Web4 Board

全球恐慌 / 风险偏好 Regime 看板（7 对指数 ↔ 波动率指数）。

## Setup

```bash
conda activate web4_vi
pip install -r requirements.txt
```

## 首次回填

需要外网访问 Yahoo / AKShare 等数据源：

```bash
conda run -n web4_vi python -m jobs.backfill_all
```

## 定时刷新

```bash
conda run -n web4_vi python -m jobs.asia_refresh   # 亚盘窗口内每 5 分钟 cron
conda run -n web4_vi python -m jobs.us_refresh     # 美盘窗口内每 30 分钟 cron
```

## 本地 API

```bash
set WEB4_BOARD_USER=admin
set WEB4_BOARD_PASSWORD=admin
conda run -n web4_vi uvicorn api.main:app --host 127.0.0.1 --port 8080 --workers 1
```

```bash
cd c:\Users\13127\PycharmProjects\web4_project\web4_board
conda activate web4_vi
set WEB4_BOARD_USER=admin
set WEB4_BOARD_PASSWORD=admin
uvicorn api.main:app --host 127.0.0.1 --port 8080 --workers 1
```

浏览器访问 `http://127.0.0.1:8080`（Basic 认证）。

- 首页：`#/`（美国 / 亚太分组入口）
- 详情：`#/m/{id}`（仪表盘、分区间统计、主副图、两张日 K）
- 语言：页头切换简体 / 繁體 / EN / 日本語 / 한국어（记在浏览器 localStorage）
- 后端字段变更后重建 cache（不打外网，需已有 parquet）：

```bash
conda run -n web4_vi python -m scripts.rebuild_cache
```

补历史 OHLC 需再跑 `python -m jobs.backfill_all`。页脚免责声明随语言变化。

## 测试

```bash
conda run -n web4_vi pytest tests/ -v
```

## Excel 导出

```bash
conda run -n web4_vi python -m storage.export_xlsx --market all
```

## VPS 部署（2C2G）

- `uvicorn` **1 worker**
- 参考 `deploy/` 下 systemd timer 与 Nginx 示例
- Basic 凭据放 `/etc/web4-board.env`，勿提交 git

## 市场对

| id | 标的 | Vol | 主数据源 |
|---|---|---|---|
| us_spx_vix | SPX | VIX | Yahoo |
| us_ndx_vxn | NDX | VXN | Yahoo |
| jp_n225_jniv | 日经225 | JNIV | Yahoo 标的 + Investing API（Yahoo 无 JNIV） |
| hk_hsi_vhsi | HSI | VHSI | Yahoo 标的 + Investing HK API |
| hk_hscei_vhscei | HSCEI | VHSCEI | Yahoo 标的 + Investing HK API |
| cn_50etf_qvix | 510050 | 50ETF QVIX | AKShare（ETF：东财→新浪→Yahoo） |
| cn_300etf_qvix | 510300 | 300ETF QVIX | 同上 |

亚洲波动率指数（JNIV/VHSI/VHSCEI）优先走 Investing historical API；失败时 Playwright 渲染页/下载 CSV 兜底。

页脚：个人研究，不构成投资建议。

## 前端刷新

浏览器内点击页头「刷新全部」、卡片 ↻ 或详情主图 ↻ 会调用 `POST /api/refresh`，后台从外部数据源抓取最新数据并重建 cache。进度通过 `GET /api/refresh/status` 轮询（约 2 秒一次）。与 cron 定时刷新共用文件锁，并发时返回 409。

```json
{ "scope": "all" }
{ "scope": "market", "market_id": "us_spx_vix" }
```
