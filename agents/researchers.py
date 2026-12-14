"""三个专业子 Agent：技术面 / 基本面 / 资讯面。

设计原则：
- 每个只绑定自己需要的工具，工具越少越不容易调错
- 只接收 thscode（消歧由编排层统一做一次）
- 输出统一的 AgentView，方便汇总节点合并
"""
import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI

from agents.schemas import AgentView
from tools.fuyao import (
    get_financial_indicators,
    get_price_history,
    get_price_snapshot,
    get_stock_news,
    get_valuations,
)

load_dotenv()


def _model(temperature: float = 0.2) -> ChatOpenAI:
    """分析类任务用低温度，减少发挥。"""
    return ChatOpenAI(
        model="deepseek-chat",
        api_key=os.getenv("DEEPSEEK_API_KEY"),
        base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
        temperature=temperature,
        timeout=60,
    )


TECH_PROMPT = """你是技术面分析师。只根据行情数据判断价格趋势和位置。

规则：
1. 必须调用 get_price_snapshot 和 get_price_history，不要凭印象。
2. 只看价格、成交量、区间位置、短期趋势。不要谈财务、估值、新闻。
3. 每个结论后面注明数据来源，例如"（扶摇行情快照）"。
4. agent 字段填"技术面"。
"""

FUND_PROMPT = """你是基本面分析师。只根据财务和估值数据判断公司质地与估值水平。

规则：
1. 必须调用 get_financial_indicators 和 get_valuations。
2. 关注 ROE、毛利率、净利率、资产负债率、净利润增速，以及 PE/PB 水平。
3. 注意：估值只有最新快照，没有历史分位，不得声称"处于历史低位"。
4. 每个结论后面注明数据来源。agent 字段填"基本面"。
"""

NEWS_PROMPT = """你是资讯分析员。只根据近期新闻判断消息面。

规则：
1. 必须调用 get_stock_news。
2. 关注是否有突发利空、业绩预告、监管问询、机构调研、大额订单等。
3. 只有标题和摘要，不要推测新闻全文内容；没有实质消息就说"近期无重大消息"。
4. 每个结论后面注明数据来源。agent 字段填"资讯面"。
"""

tech_agent = create_agent(
    model=_model(),
    tools=[get_price_snapshot, get_price_history],
    system_prompt=TECH_PROMPT,
    response_format=AgentView,
)

fund_agent = create_agent(
    model=_model(),
    tools=[get_financial_indicators, get_valuations],
    system_prompt=FUND_PROMPT,
    response_format=AgentView,
)

news_agent = create_agent(
    model=_model(),
    tools=[get_stock_news],
    system_prompt=NEWS_PROMPT,
    response_format=AgentView,
)

ALL_AGENTS = {
    "技术面": tech_agent,
    "基本面": fund_agent,
    "资讯面": news_agent,
}