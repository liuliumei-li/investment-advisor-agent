import json

from fastapi import FastAPI, HTTPException

from tools.fuyao import get_price_snapshot, resolve_thscode

from pydantic import BaseModel

from agents.trader import UserContext,agent
from memory.profile import QUESTIONS, build_profile
from memory.store import load_profile, save_profile

app = FastAPI(title="A18 个性化证券投顾智能体", version="0.1.0")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/quote")
def quote(name: str = "贵州茅台"):
    """按名称查行情：先消歧成 thscode，再取快照。"""
    codes = json.loads(resolve_thscode.invoke({"keyword": name}))
    if not codes:
        return {"error": f"没找到标的：{name}"}

    thscode = codes[0]["thscode"]
    snapshot = json.loads(get_price_snapshot.invoke({"thscodes": thscode}))
    return {
        "query": name,
        "resolved": codes[0],
        "snapshot": snapshot[0] if snapshot else None,
    }


class ChatIn(BaseModel):
    message: str
    user_id: str = "demo"
    thread_id: str = "demo"


def _profile_text(profile) -> str:
    """把画像压成一段给模型看的描述。"""
    return (
        f"风险等级：{profile.risk_level}（风险分 {profile.score_ratio:.0%}）；"
        f"投资期限：{profile.horizon}；"
        f"可接受最大回撤：{profile.max_drawdown_pct}；"
        f"投资经验：{profile.experience}；"
        f"投资资金占可支配资产：{profile.capital_ratio}"
    )


@app.post("/api/chat")
def chat(body: ChatIn) -> dict:
    profile = load_profile(body.user_id)
    if profile is None:
        raise HTTPException(
            status_code=404,
            detail=f"用户 {body.user_id} 还没有画像，请先 POST /api/profile 完成风险测评",
        )

    result = agent.invoke(
        {"messages": [{"role": "user", "content": body.message}]},
        config={"configurable": {"thread_id": body.thread_id}},
        context=UserContext(user_id=body.user_id, profile_text=_profile_text(profile)),
    )
    msgs = result["messages"]
    advice = result.get("structured_response")

    tools_called = [
        {"name": tc["name"], "args": tc["args"]}
        for m in msgs
        for tc in (getattr(m, "tool_calls", None) or [])
        if tc["name"] != "Advice"
    ]

    if advice is None:
        return {
            "profile": {"user_id": profile.user_id, "risk_level": profile.risk_level},
            "advice": None,
            "tools_called": tools_called,
            "detail": "模型未产出结构化结果",
        }

    return {
        "profile": {
            "user_id": profile.user_id,
            "risk_level": profile.risk_level,
            "score_ratio": profile.score_ratio,
        },
        "advice": advice.model_dump(),
        "tools_called": tools_called,
    }

class ProfileIn(BaseModel):
    user_id: str
    answers: dict[str, int]          # 题 id → 1~4 分


@app.get("/api/profile/questions")
def profile_questions():
    """返回问卷题目（含每档分值，供前端渲染）。"""
    return [
        {
            "id": q["id"],
            "question": q["question"],
            "options": [{"label": o["label"], "score": o["score"]} for o in q["options"]],
        }
        for q in QUESTIONS
    ]


@app.post("/api/profile")
def create_profile(body: ProfileIn):
    """提交问卷 → 算风险等级 → 存库 → 返回画像。"""
    try:
        profile = build_profile(body.user_id, body.answers)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    save_profile(profile)
    return profile


@app.get("/api/profile/{user_id}")
def get_profile(user_id: str):
    profile = load_profile(user_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="该用户还没有画像")
    return profile

