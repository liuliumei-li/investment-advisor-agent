# 项目进度

> 最后更新：2026-12-06
> 项目路径：`D:\PythonProject\PythonProject\A18_Project`
> 远程仓库：https://github.com/liuliumei-li/investment-advisor-agent

## 一句话现状

数据层、单智能体（含结构化输出）、用户画像的问卷与持久化都已跑通；**下一步是把画像注入对话，让同一问题对不同风险等级给出不同建议**。

## 当前阶段

**阶段 3（进行中）— 用户画像：3a / 3b 已完成，3c 待做**

---

## 已完成

### 阶段 0：工程地基 ✅

- Python 3.14.8 + `.venv`
- 依赖：langchain 1.5.2 / langgraph 1.2.24 / langchain-openai 1.8.5 / fastapi 0.165.0 / pydantic 2.14.4 / uvicorn 0.54.0 / httpx 0.28.1
- 目录：`app/ agents/ tools/ rag/ memory/ tests/ data/`
- `.env`（密钥，已忽略）/ `.env.example`（模板，已提交）
- `.gitignore`：`.venv/ .env __pycache__/ *.pyc .tmp/ .idea/ data/ ~$*`
- Git：已推送 GitHub 私有仓库；**git 走代理时需 `http.sslBackend=openssl`**

### 阶段 1：扶摇数据层 ✅

`tools/fuyao.py`（约 150 行）

| 组件 | 作用 |
|---|---|
| `_get()` | 所有请求唯一出口：`X-api-key`、20 秒超时、`code != 0` 转异常 |
| `_d()` | 毫秒时间戳 → `2026-11-20` |
| `resolve_thscode` | 名称/代码 → 标准 thscode（行情接口前置） |
| `get_price_snapshot` | 实时行情快照 |
| `get_price_history` | 近 N 日日 K，压缩成摘要 |

真实数据验证通过：`600519.SH`，1436.79 / 1513.00（不同日期）

### 阶段 2：单智能体投顾 ✅

- `agents/schemas.py`：`Advice` 结构化输出（conclusion / stance / action / reasons / risks / confidence / data_sources）
- `agents/trader.py`：`create_agent` + DeepSeek + 3 工具 + 6 条行为规则 + `InMemorySaver` + `response_format=Advice`
- `app/main.py`：
  - `GET /health`
  - `GET /api/quote?name=`（绕过模型，直接测数据层）
  - `POST /api/chat`（返回 `advice` + `tools_called`，已过滤隐形工具 `Advice`）

已验证：模型自主完成 消歧 → 快照 → 历史K线，输出结构化且不编数字；记忆（同 thread_id 追问）与边界（多候选追问、拒绝预测）均通过

### 阶段 3a：画像问卷与评分 ✅

`memory/profile.py`

- 8 道风险测评题（`QUESTIONS`），选项 1~4 分
- 加权：`capital_ratio` 与 `max_drawdown` 各 ×2
- 归一化 0~1 → 五档：保守 / 稳健 / 平衡 / 进取 / 激进
- `UserProfile`（Pydantic）、`calc_risk_level()`、`build_profile()`
- 自测通过：全选 1 → 保守(0.0)；全选 4 → 激进(1.0)

### 阶段 3b：持久化与接口 ✅

`memory/store.py`（SQLite 单表、整份画像存 JSON、upsert）

- 库文件：`data/profiles.db`（已被 `.gitignore` 忽略）
- `GET /api/profile/questions`
- `POST /api/profile`（缺题/越界 → 400）
- `GET /api/profile/{user_id}`（无画像 → 404）

已验证：`u_conservative`（保守，0.0）、`u_aggressive`（激进，0.8667），重启服务后仍可读取

---

## 待办（下次从这里开始）

- [ ] **阶段 3c：画像注入对话**
  - `agents/trader.py` 增加 `UserContext`（dataclass）+ `@dynamic_prompt` 中间件 + `context_schema`
  - `ChatIn` 增加 `user_id`
  - `chat()` 里 `load_profile` → 拼 `profile_text` → `invoke(..., context=UserContext(...))`
  - 返回体加 `profile` 字段便于核对
- [ ] 验收：同一问题换 `user_id`，保守型应得 `观察/回避`、激进型可得 `分批买入/持有`
- [ ] 阶段 4：多智能体（Supervisor + 3 子图并行 + 汇总校验）
- [ ] 阶段 5：`SqliteSaver` 持久化会话 + SSE 流式
- [ ] 阶段 6：可视化（画像雷达 / K线 / 建议卡片）

## 后续路线（概览）

| # | 阶段 | 状态 |
|---|---|---|
| 0 | 工程地基 | ✅ |
| 1 | 扶摇数据层 | ✅ |
| 2 | 单智能体投顾 | ✅ |
| 3 | 用户画像 | 🔄 3a/3b 完成，3c 待做 |
| 4 | 多智能体 | ⬜ |
| 5 | 会话持久化 + 流式 | ⬜ |
| 6 | 可视化 | ⬜ |
| 7 | 知识库 RAG | ⬜ |
| 8 | 工程化 | ⬜ |

---

## 踩过的坑（重要，别再踩）

1. **鉴权头**：扶摇用 `X-api-key`，不是 `Authorization: Bearer`（那是问财 SkillHub 的）
2. **HTTP 200 ≠ 成功**：业务错误在 `code` 字段（缺 Key = `2001`），必须判断 `code != 0`
3. **必须先消歧**：行情接口只认 `600519.SH`，传"贵州茅台"返回空
4. **环境变量名**：`HITHINK_FINANCE_API_KEY`，不是 `IWENCAI_API_KEY`
5. **快照接口只服务 A 股个股**：传指数/ETF 返回空 `item`
6. **`@tool` 后不能直接调用**：必须 `xxx.invoke({"参数名": 值})`
7. **`codes[0]` 只取第一个候选**：靠 SYSTEM_PROMPT 第 5 条让模型追问
8. **结构化输出会多一次模型调用**：框架用隐形工具 `Advice` 交卷；`messages[-1].content` 会变成 `Returning structured response: ...`，不能当回复用
9. **同路径路由先注册先匹配**：改接口时要整段替换旧函数，否则旧逻辑仍生效
10. **`response_format` 结果在 `result["structured_response"]`**，不是 messages 里
11. **git push 报 `schannel: failed to receive handshake`**：走代理时换 TLS 实现 → `git config --global http.sslBackend openssl`
12. **git 代理配置是持久的**：代理关了但 `http.proxy` 还在，会一直 `Could not connect`
13. **PowerShell 中文乱码**：终端编码问题，加 `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`
14. **uvicorn 不加 `--reload`**：改代码不生效
15. **Word 锁文件**：`~$*` 已加入 `.gitignore`

## 技术选型备忘

| 项 | 选择 | 原因 |
|---|---|---|
| 数据源 | 同花顺扶摇 REST | 官方、免费不限次数、文档全 |
| 模型 | DeepSeek `deepseek-chat` | 中文强、便宜、OpenAI 兼容 |
| Web | FastAPI + uvicorn | 异步、自动文档、Pydantic 校验 |
| 编排 | LangChain 1.x `create_agent` + LangGraph | 返回编译好的图，可直接接 checkpointer |
| 结构化 | `response_format=Advice` | 结果在 `structured_response` |
| 画像 | 规则评分 + SQLite JSON | 可解释、可测试、加字段不改表 |
| 记忆 | `InMemorySaver`（现在）→ `SqliteSaver`（阶段 5） | 内存版重启即丢 |

## 常用命令

```bash
# 启动服务
uvicorn app.main:app --reload --port 8000

# 交互式测工具层（不需要起服务）
python
>>> from tools.fuyao import resolve_thscode
>>> resolve_thscode.invoke({"keyword": "茅台"})

# 画像自测
python memory\profile.py

# 提交
git add -A
git status --short        # 确认没有 .env
git commit -m "xxx"
git push

# 检查密钥没被跟踪
git ls-files | findstr env      # 只应输出 .env.example

# git 推送故障（走代理时 schannel 握手失败）
git -c http.sslBackend=openssl push
```
