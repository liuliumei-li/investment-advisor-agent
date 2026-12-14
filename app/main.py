"""FastAPI 服务入口：行情、投顾对话、用户画像三类接口。

接口一览：
- GET  /health                  健康检查
- GET  /api/quote?name=         绕过大模型，直接查行情（调试用）
- POST /api/chat                多智能体投顾对话（消歧 -> 三子Agent并行 -> 汇总 -> 校验）
- GET  /api/profile/questions   获取风险测评问卷
- POST /api/profile             提交问卷，生成并保存画像
- GET  /api/profile/{user_id}   查询某个用户的画像
"""
import json

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from agents.orchestrator import run_research
from memory.profile import QUESTIONS, build_profile
from memory.store import load_profile, save_profile
from tools.fuyao import get_price_snapshot, resolve_thscode

app = FastAPI(title="A18 个性化证券投顾智能体", version="0.2.0")


@app.get("/health")
def health():
    """健康检查：只说明服务在跑，不检查外部依赖。"""
    return {"status": "ok"}


@app.get("/api/quote")
def quote(name: str = "贵州茅台"):
    """按名称查行情：先消歧成 thscode，再取快照。

    这个接口不经过大模型，用来单独验证数据层是否正常。
    """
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
    """对话请求体。"""

    message: str               # 用户的问题
    target: str = "贵州茅台"    # 标的名称或代码，编排层靠它消歧
    user_id: str = "demo"      # 用哪个用户的画像
    thread_id: str = "demo"    # 先保留字段，当前编排图不带会话记忆


@app.post("/api/chat")
def chat(body: ChatIn) -> dict:
    """多智能体投顾：一次提问跑完整条编排链。

    返回：
        thscode / name  消歧结果
        advice          最终投顾建议（Advice 结构）
        views           三个子 Agent 各自的结论
    """
    try:
        return run_research(
            user_id=body.user_id,
            question=body.message,
            target=body.target,
        )
    except ValueError as exc:
        msg = str(exc)
        # 用户不存在：404；其他参数/标的错误：400
        status = 404 if "还没有画像" in msg else 400
        raise HTTPException(status_code=status, detail=msg) from exc


class ProfileIn(BaseModel):
    """提交风险测评问卷的请求体。"""

    user_id: str
    answers: dict[str, int]          # 题 id -> 1~4 分


@app.get("/api/profile/questions")
def profile_questions():
    """返回问卷题目（含每档分值，供前端渲染）。"""
    return [
        {
            "id": q["id"],
            "question": q["question"],
            "options": [
                {"label": o["label"], "score": o["score"]}
                for o in q["options"]
            ],
        }
        for q in QUESTIONS
    ]


@app.post("/api/profile")
def create_profile(body: ProfileIn):
    """提交问卷 -> 算风险等级 -> 存库 -> 返回画像。"""
    try:
        profile = build_profile(body.user_id, body.answers)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    save_profile(profile)
    return profile


@app.get("/api/profile/{user_id}")
def get_profile(user_id: str):
    """查询某个列表的用户画像；没有则 404。"""
    profile = load_profile(user_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="该用户还没有画像")
    return profile