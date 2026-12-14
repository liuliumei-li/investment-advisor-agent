"""多智能体编排图：消歧 -> 三个子 Agent 并行分析 -> 汇总 -> 校验。

这张图做的事，用一句话说：
    用户问“茅台能买吗”
    -> 先把“茅台”解析成 600519.SH（只解析一次）
    -> 同时让技术面/基本面/资讯面三个分析师各自查数据
    -> 汇总节点按用户画像给最终 Advice
    -> 校验节点检查三个分析师是否互相矛盾，有矛盾就写进 risks
"""
import json
import operator
import os
from typing import Annotated, TypedDict

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from agents.researchers import fund_agent, news_agent, tech_agent
from agents.schemas import Advice
from memory.store import load_profile
from tools.fuyao import resolve_thscode

load_dotenv()

# 汇总节点用的模型。
# temperature=0.2：汇总要稳定，不要自由发挥
MODEL = ChatOpenAI(
    model="deepseek-chat",
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
    temperature=0.2,
    timeout=60,
)

# 汇总节点的系统提示词。
# 重点：①只能基于三份子结论写 ②有分歧要写出来 ③必须按画像裁剪
AGG_PROMPT_TEMPLATE = """你是首席投顾分析师。请综合下面三位专业分析师（技术面、基本面、资讯面）的结论，形成最终投顾建议。

要求：
1. 输出符合 Advice 结构（conclusion、stance、action、reasons、risks、confidence、data_sources）。
2. 每条依据必须注明数据来源，不得编造三位分析师结论中没有的数字。
3. 若三位分析师观点存在分歧，必须在 risks 里明确指出分歧点。
4. 所有结论必须基于下面提供的三份分析，不能自行补充数据。

【用户画像】
{profile}

个性化要求：
- 保守型/稳健型：不得给比"分批买入"更激进的动作；标的处于区间高位或波动较大时，应明确提示回避或观望。
- 平衡型：可给中性建议，强调仓位控制和分批。
- 进取型/激进型：可给较积极动作，但仍须提示回撤风险。
- 不要向用户复述画像字段，只在建议中体现。
"""


class ResearchState(TypedDict, total=False):
    """图里流转的状态（所有节点共享这一份）。

    total=False 表示所有字段都不是必填，节点只需要返回自己要改的字段。

    views 字段里有 Annotated[list, operator.add]：
    这是 LangGraph 的“合并规则”（reducer）。三个子 Agent 会同时往 views 写结果，
    如果没有 reducer，后写的会把先写的覆盖掉。
    有了 operator.add，三个分支的 list 会自动拼接成 [技术面, 基本面, 资讯面]。
    """
    question: str      # 用户原始问题
    target: str        # 用户说的标的（可能是“茅台”，也可能是“600519.SH”）
    thscode: str       # 消歧后的标准代码，例如 600519.SH
    name: str          # 标的中文名
    profile_text: str  # 画像压缩成的一段文本
    views: Annotated[list[dict], operator.add]  # 三个子 Agent 的结论（并行写入，自动拼接）
    final: dict        # 汇总节点的最终 Advice（dict 形式）


def resolve_node(state: ResearchState) -> dict:
    """节点①：消歧。把“茅台”变成 600519.SH。

    这个节点只做一次，把结果写进 state，后面三个子 Agent 都直接用 thscode，
    避免每个子 Agent 自己再解析一次（浪费 3 次请求，还可能解析出不同的结果）。
    """
    target = state["target"]
    # resolve_thscode 是 @tool 包装过的工具，必须用 .invoke(dict) 调用
    candidates = json.loads(resolve_thscode.invoke({"keyword": target}))

    # 优先选 A 股个股，避免拿到同名基金/指数
    stock = next((c for c in candidates if c.get("asset_type") == "a-share"), None)
    if stock is None:
        raise ValueError(f"找不到 A 股标的：{target}")
    return {"thscode": stock["thscode"], "name": stock["name"]}


def fan_out(state: ResearchState):
    """路由函数：从 resolve 节点出来后，决定去哪些节点。

    返回三个 Send 对象 = 同时把这个状态发给 tech/fund/news 三个节点，
    它们会并行执行。这就是赛题说的“并行扇出”。
    """
    base = {
        "thscode": state["thscode"],
        "name": state.get("name", ""),
        "question": state.get("question", ""),
        "profile_text": state.get("profile_text", ""),
    }
    return [
        Send("tech", {**base}),
        Send("fund", {**base}),
        Send("news", {**base}),
    ]


def _run_sub(agent, state: ResearchState, role: str) -> dict:
    """跑一个子 Agent，返回它写进 state 的数据。

    子 Agent 的返回值里 structured_response 是 AgentView 对象（Pydantic）。
    我们要用 model_dump() 转成 dict 再放进图的状态里（图状态最好存可序列化的数据）。
    """
    prompt = (
        f"请分析 {state['thscode']}（{state.get('name', '')}）的{role}。"
        f"用户问题：{state.get('question', '')}"
    )
    result = agent.invoke({"messages": [{"role": "user", "content": prompt}]})
    view = result.get("structured_response")
    if view is None:
        raise RuntimeError(f"{role} 子 Agent 未产出结构化结果")
    return {"views": [view.model_dump()]}


# 三个并行节点，分别调用对应子 Agent。
def tech_node(state: ResearchState) -> dict:
    return _run_sub(tech_agent, state, "技术面")


def fund_node(state: ResearchState) -> dict:
    return _run_sub(fund_agent, state, "基本面")


def news_node(state: ResearchState) -> dict:
    return _run_sub(news_agent, state, "资讯面")


def aggregate_node(state: ResearchState) -> dict:
    """汇总节点：把三份分析 + 用户画像交给模型，产出最终 Advice。

    三份 views 会作为文本塞进 user 消息里，画像塞进 system prompt。
    """
    views_text = json.dumps(state.get("views", []), ensure_ascii=False, indent=2)
    profile = state.get("profile_text") or "（未提供画像）"
    messages = [
        {"role": "system", "content": AGG_PROMPT_TEMPLATE.format(profile=profile)},
        {
            "role": "user",
            "content": f"用户问题：{state.get('question', '')}\n\n三位分析师结论：\n{views_text}",
        },
    ]

    # with_structured_output 让模型直接返回 Advice 对象。
    # method="function_calling"：用工具调用方式做结构化输出，
    # DeepSeek 对 function calling 兼容最好；默认的 json_schema 有些模型不支持。
    advice = MODEL.with_structured_output(Advice, method="function_calling").invoke(messages)
    return {"final": advice.model_dump()}


def validate_node(state: ResearchState) -> dict:
    """校验节点：纯规则检查，不调用大模型。

    如果同时存在“看多”和“看空”的分析师，说明三个子 Agent 结论有分歧，
    就在最终 Advice 的 risks 里追加一条“存在分歧”。
    """
    views = state.get("views", [])
    final = dict(state.get("final") or {})  # 复制一份，避免修改原对象
    stances = {v.get("agent"): v.get("stance") for v in views}

    bullish = [a for a, s in stances.items() if s == "看多"]
    bearish = [a for a, s in stances.items() if s == "看空"]

    risks = list(final.get("risks") or [])
    if bullish and bearish:
        note = f"分析师观点存在分歧：{'、'.join(bullish)}看多，{'、'.join(bearish)}看空"
        risks.append(note)

    final["risks"] = risks
    return {"final": final}


def build_graph():
    """搭图：声明有哪些节点、节点之间怎么连。"""
    graph = StateGraph(ResearchState)

    # 注册 6 个节点（名字要和 Send 里的节点名、add_edge 里的名称一致）
    graph.add_node("resolve", resolve_node)
    graph.add_node("tech", tech_node)
    graph.add_node("fund", fund_node)
    graph.add_node("news", news_node)
    graph.add_node("aggregate", aggregate_node)
    graph.add_node("validate", validate_node)

    # START -> resolve
    graph.add_edge(START, "resolve")

    # resolve 出来后走条件路由：fan_out 返回 3 个 Send -> 三个节点并行
    graph.add_conditional_edges("resolve", fan_out)

    # 三个并行分支都指向 aggregate。
    # LangGraph 会在三个分支全部完成后才调度 aggregate（fan-in 屏障）。
    graph.add_edge("tech", "aggregate")
    graph.add_edge("fund", "aggregate")
    graph.add_edge("news", "aggregate")

    # aggregate -> validate -> END
    graph.add_edge("aggregate", "validate")
    graph.add_edge("validate", END)

    # compile() 把定义好的图变成可执行对象
    return graph.compile()


# 图编译一次即可，后面反复 invoke 都复用这个对象
research_graph = build_graph()


def run_research(user_id: str, question: str, target: str) -> dict:
    """给路由层调用的入口：加载画像 -> 跑图 -> 返回对外结果。"""
    # 从 SQLite 读用户画像；没有就报错（和 3c 的 /api/chat 行为一致）
    profile = load_profile(user_id)
    if profile is None:
        raise ValueError(f"用户 {user_id} 还没有画像")

    # 把画像对象压成一段文本，后面塞进 aggregate 的 system prompt
    profile_text = (
        f"风险等级：{profile.risk_level}（风险分 {profile.score_ratio:.0%}）；"
        f"投资期限：{profile.horizon}；"
        f"可接受最大回撤：{profile.max_drawdown_pct}；"
        f"投资经验：{profile.experience}；"
        f"投资资金占可支配资产：{profile.capital_ratio}"
    )

    # invoke 的入参就是初始 state；views 先给空列表，后面三条分支往里追加
    state = research_graph.invoke(
        {
            "question": question,
            "target": target,
            "profile_text": profile_text,
            "views": [],
        }
    )

    # 只把外部关心的字段挑出来返回，不把整个 state 原样吐出去
    return {
        "thscode": state.get("thscode"),
        "name": state.get("name"),
        "advice": state.get("final"),
        "views": state.get("views", []),
    }