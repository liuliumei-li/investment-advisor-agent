"""同花顺金融数据服务（扶摇）工具封装。

文档：https://fuyao.aicubes.cn/docs/api-reference/overview/
鉴权：请求头 X-api-key；HTTP 状态码恒为 200，业务结果看响应信封里的 code（0 = 成功）。
"""
import json
import os
import time
from datetime import datetime, timedelta, timezone

import httpx
from dotenv import load_dotenv
from langchain_core.tools import tool

load_dotenv()

BASE_URL = "https://fuyao.aicubes.cn"
API_KEY = os.getenv("HITHINK_FINANCE_API_KEY", "").strip()
USE_MOCK = not API_KEY

CST = timezone(timedelta(hours=8))


def _d(ms: int) -> str:
    """毫秒时间戳转 Asia/Shanghai 日期字符串。"""
    return datetime.fromtimestamp(ms / 1000, CST).strftime("%Y-%m-%d")

def _latest_report() -> str:
    """按披露节奏估算最近一个已披露的报告期，格式 yyyy-N。

    N：1 一季报 / 2 中报 / 3 三季报 / 4 年报。
    这是估算，不是权威：4 月底前用上年年报，8 月底前用一季报，以此类推。
    """
    today = datetime.now(CST)
    y, m = today.year, today.month
    if m >= 11:
        return f"{y}-3"          # 三季报（10 月底披露完）
    if m >= 9:
        return f"{y}-2"          # 中报（8 月底披露完）
    if m >= 5:
        return f"{y}-1"          # 一季报（4 月底披露完）
    return f"{y - 1}-4"          # 年报（4 月底前只有上年年报）


INDICATOR_NAMES = {
    # 成长能力
    "total_assets_growth_ratio": "总资产增长率",
    "net_profit_yoy_growth_ratio": "净利润同比增长率",
    "operating_income_yoy_growth_ratio": "营业收入同比增长率",
    "operating_profit_yoy_growth_ratio": "营业利润同比增长率",
    # 盈利能力
    "sale_gross_margin": "销售毛利率",
    "sale_net_interest_ratio": "销售净利率",
    "total_assets_net_ratio": "总资产收益率",
    "index_deduct_weighted_avg_roe": "扣非加权净资产收益率",
    "index_weighted_avg_roe": "净资产收益率",
    # 偿债能力
    "current_ratio": "流动比率",
    "quick_ratio": "速动比率",
    "assets_debt_ratio": "资产负债率",
    "cash_ratio": "现金比率",
    "earned_interest_multiple": "已获利息倍数",
    # 营运能力
    "long_term_debt_equity_ratio": "长期负债权益比率",
    "total_assets_turnover_ratio": "总资产周转率",
    "inventory_turnover_ratio": "存货周转率",
    "current_assets_turnover_ratio": "流动资产周转率",
    "receive_account_turnover_ratio": "应收账款周转率",
    # 现金流
    "cash_operating_index": "现金营运指数",
    "operating_cash_flow_net_divide_income": "销售现金比率",
    "net_profit_cash_content": "净利润现金含量",
    "operating_cash_net_yoy_growth_ratio": "现金流量净额增长率",
    "cash_meet_invest_ratio": "现金满足投资比率",
}



def _get(path: str, params: dict) -> dict:
    """统一请求出口：加鉴权头、超时、把业务错误转成异常。"""
    # resp是发送请求后接受结果的变量，先httpx.get去取结果，再resp接受结果，程序会在这里阻塞
    resp = httpx.get(
        f"{BASE_URL}{path}",
        params=params,
        headers={"X-api-key": API_KEY},
        timeout=20,
    )
    resp.raise_for_status()
    payload = resp.json()
    if payload.get("code") != 0:
        raise RuntimeError(
            f"扶摇接口报错 code={payload.get('code')} message={payload.get('message')}"
        )
    return payload.get("data") or {}

# 接下来再看
@tool
def resolve_thscode(keyword: str, limit: int = 5) -> str:
    """把股票名称或代码解析成同花顺标准代码 thscode。

    查询行情、财务等接口之前必须先调用本工具，因为那些接口只认标准代码
    （如 600519.SH），不认"贵州茅台"。

    Args:
        keyword: 股票名称、简称或代码片段，例如"贵州茅台"、"600519"、"平安"
        limit: 最多返回几条候选，默认 5
    """
    if USE_MOCK:
        return json.dumps(
            [{"thscode": "600519.SH", "name": "贵州茅台", "asset_type": "a-share"}],
            ensure_ascii=False,
        )

    data = _get("/api/meta/tickers/search", {"q": keyword, "limit": limit})
    items = [
        {
            "thscode": it.get("thscode"),
            "name": it.get("name"),
            "asset_type": it.get("asset_type"),
        }
        for it in data.get("item", [])
    ]
    return json.dumps(items, ensure_ascii=False)


@tool
def get_price_snapshot(thscodes: str) -> str:
    """查询 A 股实时行情快照：最新价、涨跌额、涨跌幅、开盘、最高、最低、成交量、成交额。

    Args:
        thscodes: 英文逗号分隔的标准代码，最多 10 个，例如 "600519.SH,000001.SZ"
    """
    if USE_MOCK:
        return json.dumps(
            [{"thscode": "600519.SH", "ticker": "600519", "last_price": 1580.5,
              "price_change": 19.2, "price_change_ratio_pct": 1.23,
              "open_price": 1565.0, "high_price": 1585.0, "low_price": 1560.0,
              "prev_price": 1561.3, "volume": 3098875, "turnover": 3937375200}],
            ensure_ascii=False,
        )

    data = _get("/api/a-share/prices/snapshot", {"thscodes": thscodes})
    return json.dumps(data.get("item", []), ensure_ascii=False)


@tool
def get_price_history(thscode: str, days: int = 60) -> str:
    """查询单只 A 股最近若干自然日的日 K 线（前复权），用于判断趋势和区间涨跌。

    返回压缩后的摘要（区间涨跌幅、最高/最低、最后 5 根 K 线），不是完整序列。

    Args:
        thscode: 标准代码，例如 "600519.SH"
        days: 回溯的自然日数，默认 60，范围 5 到 3650
    """
    if USE_MOCK:
        return json.dumps(
            {"thscode": thscode, "count": 42, "start_date": "2026-10-01",
             "end_date": "2026-11-20", "window_change_pct": 5.2,
             "highest": 1620.0, "lowest": 1480.0, "last_close": 1580.5, "recent": []},
            ensure_ascii=False,
        )

    days = max(5, min(days, 3650))
    end_ms = int(time.time() * 1000)
    start_ms = end_ms - days * 86400 * 1000

    data = _get(
        "/api/a-share/prices/historical",
        {
            "thscode": thscode,
            "interval": "1d",
            "start": start_ms,
            "end": end_ms,
            "adjust": "forward",
        },
    )
    bars = data.get("item", [])
    if not bars:
        return json.dumps(
            {"thscode": thscode, "count": 0, "message": "该区间无行情记录（停牌或代码有误）"},
            ensure_ascii=False,
        )

    closes = [b["close_price"] for b in bars]
    first, last = closes[0], closes[-1]
    summary = {
        "thscode": thscode,
        "count": len(bars),
        "start_date": _d(bars[0]["date_ms"]),
        "end_date": _d(bars[-1]["date_ms"]),
        "window_change_pct": round((last - first) / first * 100, 2) if first else None,
        "highest": max(b["high_price"] for b in bars),
        "lowest": min(b["low_price"] for b in bars),
        "last_close": last,
        "recent": [
            {"date": _d(b["date_ms"]), "close": b["close_price"], "volume": b["volume"]}
            for b in bars[-5:]
        ],
    }
    return json.dumps(summary, ensure_ascii=False)


@tool
def get_financial_indicators(thscode: str, report: str = "") -> str:
    """查询单只 A 股的财务指标，覆盖成长、盈利、偿债、营运、现金流五类。

    适合判断公司质地：ROE、毛利率、净利率、资产负债率、净利润增速等。
    只返回有值的指标，空值已过滤。

    Args:
        thscode: 标准代码，例如 "600519.SH"
        report: 报告期，格式 "2025-3"（3 = 三季报）。留空则自动取最近已披露的报告期。
    """
    if USE_MOCK:
        return json.dumps(
            {"thscode": thscode, "report": report or "2025-3",
             "indicators": {"净资产收益率": "31.2", "销售毛利率": "91.5", "资产负债率": "21.3"}},
            ensure_ascii=False,
        )

    if not report:
        report = _latest_report()

    data = _get(
        "/api/a-share/financials/indicators",
        {"thscode": thscode, "report": report},
    )

    # 原始结构是 5 个能力块 × 若干指标，压平成"中文名: 值"，并丢掉空值
    flat: dict[str, str] = {}
    for block in data.get("abilities", []):
        for ind in block.get("indicators", []):
            value = ind.get("value")
            if value is None:
                continue
            raw_id = ind.get("index_id") or ""
            # 实际返回的 id 有时带 calculate_ 前缀（文档里没写），三级兜底
            name = (
                    INDICATOR_NAMES.get(raw_id)
                    or INDICATOR_NAMES.get(raw_id.removeprefix("calculate_"))
                    or raw_id
            )
            flat[name] = value

    return json.dumps(
        {"thscode": thscode, "report": data.get("report", report), "indicators": flat},
        ensure_ascii=False,
    )


@tool
def get_valuations(thscodes: str) -> str:
    """查询 A 股最新估值快照：市盈率 TTM/MRQ、市净率、市销率、市现率。

    适合判断"贵不贵"：PE 高说明市场给了高预期，PB 低可能被低估（也可能资产质量差）。
    注意：只有最新快照，没有历史分位，不能直接说"处于历史低位"。

    Args:
        thscodes: 英文逗号分隔的标准代码，最多 100 个，例如 "600519.SH,000001.SZ"
    """
    if USE_MOCK:
        return json.dumps(
            [{"thscode": "600519.SH", "name": "贵州茅台",
              "pe_ttm": 21.35, "pe_mrq": 20.88, "pb_mrq": 7.15,
              "ps_ttm": 10.32, "pcf_ttm": 19.77}],
            ensure_ascii=False,
        )

    data = _get("/api/a-share/valuations/snapshot", {"thscodes": thscodes})
    return json.dumps(data.get("item", []), ensure_ascii=False)


@tool
def get_stock_news(thscode: str, size: int = 8) -> str:
    """查询某只 A 股的近期新闻标题、来源、时间和摘要。

    用于判断消息面：是否有突发利空、机构调研、业绩预告、监管问询等。
    只返回标题和摘要，不含全文。

    Args:
        thscode: 标准代码，例如 "600519.SH"
        size: 返回条数，1~100，默认 8
    """
    if USE_MOCK:
        return json.dumps(
            {"thscode": thscode, "count": 1,
             "items": [{"date": "2026-12-05", "title": "示例新闻标题",
                        "source": "示例来源", "summary": "示例摘要"}]},
            ensure_ascii=False,
        )

    size = max(1, min(size, 100))
    data = _get(
        "/api/news/stock/timeline-list",
        {"thscode": thscode, "offset": "first", "size": size},
    )

    items = []
    for it in data.get("items", []):
        ts = it.get("publish_time_ms")
        items.append(
            {
                "date": _d(ts) if ts else None,
                "title": it.get("title"),
                "source": it.get("source"),
                "summary": (it.get("summary") or "")[:80],
            }
        )

    return json.dumps(
        {"thscode": thscode, "count": len(items), "items": items},
        ensure_ascii=False,
    )
