"""智能体输出的数据契约（Pydantic 模型）。"""
from typing import Literal

from pydantic import BaseModel, Field


class Advice(BaseModel):
    """一条投顾建议。"""

    conclusion: str = Field(description="一句话结论，不超过 60 字")
    stance: Literal["看多", "中性", "看空"] = Field(description="对该标的的整体判断")
    action: Literal["观察", "分批买入", "持有", "减仓", "回避"] = Field(
        description="建议动作，只能从给定选项里选"
    )
    reasons: list[str] = Field(
        description="支撑结论的依据，每条一句话，必须能对应到具体数据"
    )
    risks: list[str] = Field(description="风险提示，至少一条")
    confidence: Literal["低", "中", "高"] = Field(
        description="结论的把握程度；数据不全或只是行情快照时给低"
    )
    data_sources: list[str] = Field(description="用到的数据出处，例如「扶摇行情快照」")

class AgentView(BaseModel):
    """单个专业子 Agent 的分析结论。"""

    agent: Literal["技术面", "基本面", "资讯面"] = Field(description="你自己的角色名")
    stance: Literal["看多", "中性", "看空"] = Field(description="你的判断")
    summary: str = Field(description="一句话结论，不超过 50 字")
    points: list[str] = Field(description="2~4 条依据，每条必须注明数据来源")
    confidence: Literal["低", "中", "高"] = Field(description="把握程度，数据不足给低")