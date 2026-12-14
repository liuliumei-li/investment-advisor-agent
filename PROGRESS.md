# 项目进度

> 最后更新：2026-12-14
> 项目路径：`D:\PythonProject\PythonProject\A18_Project`
> 远程仓库：https://github.com/liuliumei-li/investment-advisor-agent

## 一句话现状

数据层（6 个工具）、单智能体、用户画像、**多智能体并行编排**全部跑通；`/api/chat` 已接入编排图，同一问题下保守型与激进型得到不同建议。**下一步：阶段 5（会话持久化 + 流式）。**

## 当前阶段

**阶段 4 已完成 — 下一步阶段 5**

---

## 已完成

### 阶段 0：工程地基 ✅

- Python 3.14.8 + `.venv`
- 依赖：langchain 1.5.2 / langgraph 1.2.24 / langchain-openai 1.8.5 / fastapi 0.165.0 / pydantic 2.14.4 / uvicorn 0.54.0 / httpx 0.28.1
- 目录：`app/ agents/ tools/ rag/ memory/ tests/ data/`
- `.env`（密钥，已忽略）/ `.env.example`（模板，已提交）
- `.gitignore`：`.venv/ .env __pycache__/ *.pyc .tmp/ .idea/ data/ ~$*`
- Git：GitHub 仓库；走代理推送需 `http.sslBackend=openssl`

### 阶段 1：扶摇数据层 ✅

`tools/fuyao.py`

- `_get()`：唯一请求出口（`X-api-key`、20 秒超时、`code != 0` 转异常）
- `resolve_thscode` / `get_price_snapshot` / `get_price_history`

### 阶段 2：单智能体投顾 ✅

- `agents/schemas.py`：`Advice`（7 字段）
- `agents/trader.py`：`create_agent` + DeepSeek + `InMemorySaver` + `response_format=Advice`
- 已验证：模型自主 消歧 → 快照 → 历史K线；记忆与边界测试通过

### 阶段 3：用户画像 ✅

- `memory/profile.py`：8 题问卷、加权、归一化五档；自测通过（0.0 保守 / 1.0 激进）
- `memory/store.py`：SQLite（`data/profiles.db`），整份画像存 JSON，upsert
- 接口：`GET /api/profile/questions`、`POST /api/profile`、`GET /api/profile/{user_id}`
- 画像注入：`UserContext` + `@dynamic_prompt` + `context_schema`
- 已验证：同一问题，保守型与激进型拿到不同 `advice.action`

### 阶段 4a：数据工具补齐 ✅

`tools/fuyao.py` 新增：

| 工具 | 用途 |
|---|---|
| `get_financial_indicators` | 五类财务指标，含中文名映射、空值过滤、`calculate_` 前缀兼容 |
| `get_valuations` | PE(TTM/MRQ)、PB、PS、PCF 快照（无历史分位） |
| `get_stock_news` | 个股近期新闻（标题/来源/日期/摘要截断 80 字） |
| `_latest_report()` | 按披露节奏估算最近报告期 |

### 阶段 4b：多智能体编排 ✅

- `agents/schemas.py`：`AgentView`（agent / stance / summary / points / confidence）
- `agents/researchers.py`：`tech_agent`、`fund_agent`、`news_agent`（工具隔离）
- `agents/orchestrator.py`：LangGraph 编排
  - `resolve_node` 消歧一次
  - `fan_out` 用 `Send` 并行扇出三个子 Agent
  - `aggregate_node` 按画像汇总成 `Advice`
  - `validate_node` 规则校验（看多/看空并存时写分歧）
- `app/main.py`：`/api/chat` 改走 `run_research`
- 已验收：`views` 3 条、advice 7 字段、保守型 `观察` / 激进型 `分批买入`

---

## 待办（下次从这里开始）

### 阶段 5：会话持久化 + 流式

- [ ] 用 `SqliteSaver` 替换内存 checkpointer，持久化会话
- [ ] `thread_id` 真正生效，重启后继续多轮对话
- [ ] SSE 流式输出（`astream_events` + 前端/接口）
- [ ] 把编排接回多轮对话（目前编排图无状态，追问不会记住上下文）

### 阶段 6：可视化

- [ ] 画像雷达图、K线、建议卡片

### 阶段 7：知识库 RAG

- [ ] 资讯/公告正文语料 + 向量检索

### 阶段 8：工程化

- [ ] 缓存、限流、日志、测试

## 后续路线（概览）

| # | 阶段 | 状态 |
|---|---|---|
| 0 | 工程地基 | ✅ |
| 1 | 扶摇数据层 | ✅ |
| 2 | 单智能体投顾 | ✅ |
| 3 | 用户画像 | ✅ |
| 4 | 多智能体编排 | ✅ |
| 5 | 会话持久化 + 流式 | ⬜ |
| 6 | 可视化 | ⬜ |
| 7 | 知识库 RAG | ⬜ |
| 8 | 工程化 | ⬜ |

---

## 踩过的坑（重要，别再踩）

1. **鉴权头**：扶摇用 `X-api-key`，不是 `Authorization: Bearer`
2. **HTTP 200 ≠ 成功**：业务错误在 `code` 字段（缺 Key = `2001`）
3. **必须先消歧**：行情接口只认 `600519.SH`
4. **环境变量名**：`HITHINK_FINANCE_API_KEY`
5. **快照接口只服务 A 股个股**：传指数/ETF 返回空
6. **`@tool` 后必须 `.invoke({"参数名": 值})`**
7. **`codes[0]` 只取第一个候选**：靠 prompt 让模型追问
8. **结构化输出多一次模型调用**：`messages[-1].content` 是 `Returning structured response: ...`，结果在 `structured_response`
9. **同路径路由先注册先匹配**：改接口要整段替换旧函数
10. **git push 走代理报 schannel**：`git config --global http.sslBackend openssl`
11. **git 代理配置持久**：代理关了但 `http.proxy` 还在 → `Could not connect`
12. **PowerShell 中文乱码**：`[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`
13. **uvicorn 不加 `--reload`**：改代码不生效
14. **交互式 python 有模块缓存**：改完代码要 `exit()` 重进；用脚本文件跑没这问题
15. **粘贴代码别带 `>>>`**：那是提示符，会 `SyntaxError`
16. **`index_id` 实际带 `calculate_` 前缀**：查表要 `removeprefix("calculate_")` 兜底
17. **新闻摘要含字面量 `\u3000`**：`replace("\\u3000", " ")` 清掉
18. **.tmp 脚本导入 agents**：要加 `sys.path.insert(0, str(Path(__file__).resolve().parents[1]))`
19. **Word 锁文件 `~$*`**：已加入 `.gitignore`

## 技术选型备忘

| 项 | 选择 | 原因 |
|---|---|---|
| 数据源 | 同花顺扶摇 REST | 官方、免费不限次数、文档全 |
| 模型 | DeepSeek `deepseek-chat` | 中文强、便宜、OpenAI 兼容 |
| Web | FastAPI + uvicorn | 异步、自动文档、Pydantic 校验 |
| 编排 | LangChain 1.x `create_agent` + LangGraph | 返回编译好的图，可接 checkpointer |
| 结构化 | `response_format=Advice` | 结果在 `structured_response` |
| 画像 | 规则评分 + SQLite JSON | 可解释、可测试、加字段不改表 |
| 注入 | `@dynamic_prompt` + `context_schema` | 按请求生成 system prompt，不用重建 agent |
| 多智能体 | `StateGraph` + `Send` + reducer | 三子 Agent 并行，汇总按画像裁剪 |
| 记忆 | `InMemorySaver`（现在）→ `SqliteSaver`（阶段 5） | 内存版重启即丢 |

## 常用命令

```bash
# 启动服务
uvicorn app.main:app --reload --port 8000

# 跑测试脚本（比交互模式可靠）
python .tmp\test_tools.py
python .tmp\test_agents.py
python .tmp\test_orchestrator.py

# 画像自测
python memory\profile.py

# 提交
git add -A
git status --short        # 确认没有 .env
git commit -m "xxx"
git push

# 检查密钥没被跟踪
git ls-files | findstr env      # 只应输出 .env.example

# git 推送故障（走代理时）
git -c http.sslBackend=openssl push
```
