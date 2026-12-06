"""用户画像：风险测评问卷 + 评分规则。

设计原则：等级用规则算，不交给大模型。
- 可解释：能告诉用户"你为什么是稳健型"
- 可测试：同样答案永远同样结果
- 可复现：换模型、换版本都不影响判定
"""
from typing import Literal

from pydantic import BaseModel, Field

RiskLevel = Literal["保守", "稳健", "平衡", "进取", "激进"]

# 选项分值 1~4，从低风险到高风险
QUESTIONS: list[dict] = [
    {
        "id": "capital_ratio",
        "question": "这笔投资资金占你可支配资产的比例？",
        "options": [
            {"label": "10% 以下", "score": 1},
            {"label": "10%~30%", "score": 2},
            {"label": "30%~50%", "score": 3},
            {"label": "50% 以上", "score": 4},
        ],
    },
    {
        "id": "horizon",
        "question": "这笔钱多久内可能要用？",
        "options": [
            {"label": "1 年以内", "score": 1},
            {"label": "1~3 年", "score": 2},
            {"label": "3~5 年", "score": 3},
            {"label": "5 年以上", "score": 4},
        ],
    },
    {
        "id": "drawdown_reaction",
        "question": "如果持仓一个月内跌了 20%，你会？",
        "options": [
            {"label": "立刻全部卖出", "score": 1},
            {"label": "卖出一部分", "score": 2},
            {"label": "继续持有", "score": 3},
            {"label": "加仓摊薄成本", "score": 4},
        ],
    },
    {
        "id": "experience",
        "question": "你的股票或基金投资经验？",
        "options": [
            {"label": "没有", "score": 1},
            {"label": "1 年以内", "score": 2},
            {"label": "1~3 年", "score": 3},
            {"label": "3 年以上", "score": 4},
        ],
    },
    {
        "id": "preference",
        "question": "你更看重什么？",
        "options": [
            {"label": "保本，不亏就行", "score": 1},
            {"label": "稳定收益，小幅波动可接受", "score": 2},
            {"label": "收益与风险平衡", "score": 3},
            {"label": "高收益，能承受大波动", "score": 4},
        ],
    },
    {
        "id": "max_drawdown",
        "question": "你能接受的最大回撤是多少？",
        "options": [
            {"label": "5% 以内", "score": 1},
            {"label": "5%~15%", "score": 2},
            {"label": "15%~30%", "score": 3},
            {"label": "30% 以上", "score": 4},
        ],
    },
    {
        "id": "complex_product",
        "question": "遇到看不懂的复杂产品（可转债、期权等），你会？",
        "options": [
            {"label": "坚决不碰", "score": 1},
            {"label": "少量尝试", "score": 2},
            {"label": "研究清楚后再参与", "score": 3},
            {"label": "愿意重仓", "score": 4},
        ],
    },
    {
        "id": "income",
        "question": "你的收入稳定性？",
        "options": [
            {"label": "不稳定", "score": 1},
            {"label": "一般", "score": 2},
            {"label": "稳定", "score": 3},
            {"label": "稳定且有较多结余", "score": 4},
        ],
    },
]

# 权重：资金占比与回撤容忍更能反映真实承受力
WEIGHTS: dict[str, float] = {
    "capital_ratio": 2.0,
    "max_drawdown": 2.0,
}

# 归一化后的分档阈值（0 = 全选最低，1 = 全选最高）
LEVEL_THRESHOLDS: list[tuple[float, RiskLevel]] = [
    (0.25, "保守"),
    (0.45, "稳健"),
    (0.62, "平衡"),
    (0.80, "进取"),
    (1.01, "激进"),
]


class UserProfile(BaseModel):
    """用户画像。等级由问卷算出，其余字段供 Agent 调整措辞和仓位建议。"""

    user_id: str
    risk_level: RiskLevel
    score_ratio: float = Field(description="归一化风险分，0~1")
    horizon: str = Field(description="投资期限")
    max_drawdown_pct: str = Field(description="可接受的最大回撤区间")
    experience: str = Field(description="投资经验")
    capital_ratio: str = Field(description="投资资金占可支配资产比例")
    focus: list[str] = Field(default_factory=list, description="关注的行业或主题")


def calc_risk_level(answers: dict[str, int]) -> tuple[RiskLevel, float]:
    """根据答案（题 id → 1~4 分）算出风险等级和归一化分数。

    归一化：最低分（全选 1）为 0，最高分（全选 4）为 1，
    这样即使后续调整权重，阈值也不用改。
    """
    total = 0.0
    weight_sum = 0.0
    for q in QUESTIONS:
        qid = q["id"]
        if qid not in answers:
            raise ValueError(f"缺少题目答案：{qid}")
        score = answers[qid]
        if score not in (1, 2, 3, 4):
            raise ValueError(f"{qid} 的答案必须是 1~4，收到 {score}")
        weight = WEIGHTS.get(qid, 1.0)
        total += score * weight
        weight_sum += weight

    ratio = round((total - weight_sum) / (3 * weight_sum), 4)

    for threshold, level in LEVEL_THRESHOLDS:
        if ratio < threshold:
            return level, ratio
    return "激进", ratio


def _label(question_id: str, score: int) -> str:
    """把分数还原成人类可读的选项文字。"""
    for q in QUESTIONS:
        if q["id"] == question_id:
            for opt in q["options"]:
                if opt["score"] == score:
                    return opt["label"]
    return str(score)


def build_profile(
    user_id: str, answers: dict[str, int], focus: list[str] | None = None
) -> UserProfile:
    """问卷答案 → 完整画像。"""
    risk_level, ratio = calc_risk_level(answers)
    return UserProfile(
        user_id=user_id,
        risk_level=risk_level,
        score_ratio=ratio,
        horizon=_label("horizon", answers["horizon"]),
        max_drawdown_pct=_label("max_drawdown", answers["max_drawdown"]),
        experience=_label("experience", answers["experience"]),
        capital_ratio=_label("capital_ratio", answers["capital_ratio"]),
        focus=focus or [],
    )


if __name__ == "__main__":
    # 自测：两套极端答案，应该分别落到"保守"和"激进"
    low = {q["id"]: 1 for q in QUESTIONS}
    high = {q["id"]: 4 for q in QUESTIONS}

    for name, ans in (("全部选最低", low), ("全部选最高", high)):
        profile = build_profile("test", ans)
        print(f"{name}: {profile.risk_level}  归一化分数={profile.score_ratio}")
        print(f"  期限={profile.horizon} 回撤={profile.max_drawdown_pct} 资金占比={profile.capital_ratio}")