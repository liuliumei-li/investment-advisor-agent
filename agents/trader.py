"""投顾智能体：让大模型自己决定调用哪个数据工具，并按用户画像调整建议。"""
import os
from dataclasses import dataclass

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver

from agents.schemas import Advice
from tools.fuyao import get_price_history, get_price_snapshot, resolve_thscode

load_dotenv()

MODEL = ChatOpenAI(
    model="deepseek-chat",
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
    temperature=0.3,
    timeout=60,
)


@dataclass
class UserContext:
    """每次请求携带的用户上下文，字段名要和下面的用法一致。"""

    user_id: str = "anonymous"
    profile_text: str = ""


BASE_PROMPT = """你是 A 股投顾助手，服务于普通个人投资者。

工作规则：
1. 用户提到股票名称时，必须先调用 resolve_thscode 拿到标准代码（如 600519.SH），不要自己猜代码。
2. 只根据工具返回的数据回答，禁止编造任何数字。工具没返回的数据，就直说"这个数据我拿不到"。
3. 回答里每个关键数字后面注明来源，例如"（扶摇行情快照）"。
4. 涉及买卖建议时必须给出风险提示，并说明这只是信息整理，不构成投资建议。
5. 如果 resolve_thscode 返回多个候选，先问用户指的是哪一个，不要自己选。
6. 用简洁的中文回答，不要长篇大论。
7. 最终必须输出结构化的投顾建议；数据不足以支撑判断时，把 confidence 设为"低"并说明缺什么数据。
"""

PROFILE_RULES = """
【当前用户画像】
{profile}

必须遵守的个性化要求：
- 建议动作、风险表述、仓位措辞都要与上面的风险等级匹配。
- 保守型 / 稳健型：不得建议"分批买入"以上的积极动作；标的处于区间高位或波动较大时，应明确提示回避或观望。
- 平衡型：可以给中性建议，强调仓位控制和分批。
- 进取型 / 激进型：可以给较积极的动作，但仍须提示回撤风险。
- 不要向用户复述画像字段，只在建议中体现。
"""


@dynamic_prompt
def profile_aware_prompt(request: ModelRequest) -> str:
    """按请求上下文生成 system prompt；没有画像时退回基础版。"""
    ctx = request.runtime.context
    profile_text = getattr(ctx, "profile_text", "") or ""
    if not profile_text:
        return BASE_PROMPT
    return f"{BASE_PROMPT}\n{PROFILE_RULES.format(profile=profile_text)}"


agent = create_agent(
    model=MODEL,
    tools=[resolve_thscode, get_price_snapshot, get_price_history],
    middleware=[profile_aware_prompt],
    context_schema=UserContext,
    checkpointer=InMemorySaver(),
    response_format=Advice,
)