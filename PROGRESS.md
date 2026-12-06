# 项目进度

> 最后更新：2026-12-02
> 项目路径：`D:\PythonProject\PythonProject\A18_Project`
> 远程仓库：https://github.com/liuliumei-li/investment-advisor-agent

## 一句话现状

数据层已跑通真实行情，单智能体接口已返回 200，**卡在验证「模型是否真的自己调了工具」这一步**。

## 当前阶段

**阶段 2（进行中）— 投顾智能体：接 DeepSeek 让模型自己调工具**

---

## 已完成

### 阶段 0：工程地基 ✅

- Python 3.14.8 + `.venv` 虚拟环境
- 依赖：langchain 1.5.2 / langgraph 1.2.24 / langchain-openai 1.8.5 / fastapi 0.165.0 / pydantic 2.14.4 / uvicorn 0.54.0 / httpx 0.28.1
- 目录结构：`app/ agents/ tools/ rag/ memory/ tests/ data/`
- `.env`（密钥，已忽略）/ `.env.example`（模板，已提交）
- `.gitignore`：`.venv/ .env __pycache__/ *.pyc .tmp/ .idea/ data/ ~$*`
- Git：2 次提交，已推送 GitHub 私有仓库

### 阶段 1：扶摇数据层 ✅

`tools/fuyao.py`（约 150 行）

| 组件 | 作用 |
|---|---|
| `_get()` | 所有请求的唯一出口：加 `X-api-key`、20 秒超时、`code != 0` 转异常 |
| `_d()` | 毫秒时间戳 → `2026-11-20` |
| `resolve_thscode` | 名称/代码 → 标准 thscode（行情接口的前置步骤） |
| `get_price_snapshot` | 实时行情快照（最新价、涨跌幅、成交量等） |
| `get_price_history` | 近 N 日日 K 线，压缩成摘要（区间涨跌 + 最高最低 + 最后 5 根） |

**已用真实数据验证**：`600519.SH` 贵州茅台，1436.79 元，-3.30%（2026-11-23）

### 阶段 2 前半段：接口层 ✅（部分）

- `app/main.py`
  - `GET /health` — 健康检查
  - `GET /api/quote?name=` — 名称 → 消歧 → 快照（绕过模型，直接测工具层）
  - `POST /api/chat` — 调 agent，返回 `reply` + `tools_called`
- `agents/trader.py`
  - `ChatOpenAI(model="deepseek-chat", base_url=DEEPSEEK_BASE_URL)`
  - `create_agent(model, tools, system_prompt, checkpointer=InMemorySaver())`
  - SYSTEM_PROMPT 6 条规则（先消歧、禁编数字、标来源、风险提示、多候选要追问、简洁）

**已验证**：`/health` 200、`/api/quote` 返回真实数据、`/api/chat` 返回 200

---

## 待办（下次从这里开始）

- [ ] 用 `/docs` 测 `POST /api/chat`，确认 `tools_called` 里有
      `resolve_thscode` + `get_price_snapshot` 两条记录
- [ ] 确认 `reply` 里的价格与实时值一致（没有编造）
- [ ] 同一 `thread_id` 追问"比昨天涨了还是跌了"，确认上下文记忆生效
- [ ] 若 `tools_called` 为空：检查 SYSTEM_PROMPT、工具 docstring、模型是否支持 tool calling
- [ ] 阶段 2 后半段：`Advice` 结构化输出（Pydantic）+ 用户画像
- [ ] 阶段 3：风险测评问卷 + 画像存储（SQLite）+ 注入 prompt

## 后续路线（概览）

| # | 阶段 | 状态 |
|---|---|---|
| 0 | 工程地基 | ✅ |
| 1 | 扶摇数据层 | ✅ |
| 2 | 单智能体投顾 | 🔄 进行中 |
| 3 | 用户画像 | ⬜ |
| 4 | 多智能体（Supervisor + 3 子图并行 + 汇总校验） | ⬜ |
| 5 | 会话持久化（SqliteSaver）+ SSE 流式 | ⬜ |
| 6 | 可视化（画像雷达 / K线 / 建议卡片） | ⬜ |
| 7 | 知识库 RAG（资讯、公告解读） | ⬜ |
| 8 | 工程化（缓存、限流、日志、测试） | ⬜ |

---

## 踩过的坑（重要，别再踩）

1. **鉴权头**：扶摇用 `X-api-key`，不是 `Authorization: Bearer`（那是问财 SkillHub 的）
2. **HTTP 200 ≠ 成功**：扶摇业务错误在响应体 `code` 字段（缺 Key = `2001`），必须判断 `code != 0`
3. **必须先消歧**：行情接口只认 `600519.SH` 这种标准代码，传"贵州茅台"会返回空
4. **环境变量名**：`HITHINK_FINANCE_API_KEY`，不是 `IWENCAI_API_KEY`
5. **快照接口只服务 A 股个股**：传指数/ETF 会返回空 `item`
6. **`@tool` 之后不能直接调用**：必须 `xxx.invoke({"参数名": 值})`，参数名要和函数签名一致
7. **`codes[0]` 只取第一个候选**：搜"平安"会拿到中国平安或平安银行，"只取第一个"是隐患，阶段 2 让模型追问
8. **PowerShell 中文乱码**：终端编码问题，不是数据问题；加 `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8` 可解决
9. **uvicorn 不加 `--reload`**：改代码不生效，开发期务必带上
10. **Word 锁文件**：`~$*` 会在打开文档时出现在 `Project_Title/`，已加入 `.gitignore`

## 技术选型备忘

| 项 | 选择 | 原因 |
|---|---|---|
| 数据源 | 同花顺扶摇 REST（`fuyao.aicubes.cn`） | 官方、免费不限次数、文档全、原生 MCP |
| 模型 | DeepSeek `deepseek-chat` | 中文强、便宜、OpenAI 兼容 |
| Web | FastAPI + uvicorn | 异步、自动文档、Pydantic 校验 |
| 编排 | LangChain 1.x `create_agent` + LangGraph | 1.x 的 `create_agent` 返回编译好的图，可直接接 checkpointer |
| 记忆 | `InMemorySaver`（现在）→ `SqliteSaver`（阶段 5） | 内存版重启即丢 |

## 常用命令

```bash
# 启动服务（开发期带热重载）
uvicorn app.main:app --reload --port 8000

# 交互式测工具层（不需要起服务）
python
>>> from tools.fuyao import resolve_thscode
>>> resolve_thscode.invoke({"keyword": "茅台"})

# 提交
git add -A
git status --short        # 确认没有 .env
git commit -m "xxx"
git push

# 检查密钥没被跟踪
git ls-files | findstr env      # 只应输出 .env.example
```
