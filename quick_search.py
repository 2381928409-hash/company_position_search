"""
划词查询模块 — 文本选中 → 联网搜索 → LLM智能提取 / 启发式兜底
"""
import re
import json
import hashlib
from datetime import datetime
from typing import Optional

from web_search import _multi_search, _search_wiki, get_cache, set_cache

# 污染检测词（标题含这些词说明搜到了非公司内容）
POLLUTION_WORDS = [
    '汉字', '拼音', '笔顺', '部首', '笔画', '繁体', '异体', '说文解字',
    '农历', '月亮', '月球', '月相', '月食', '月色',
    '歌词', '歌曲', '小说', '电影', '电视剧', '角色', '演员',
    '星座', '运势', '风水', '算命',
]

# LLM 客户端（可选）
try:
    from llm_client import is_available as llm_available, extract_company_info, parse_llm_output, _get_effective_config as _llm_config
    LLM_IMPORTED = True
except ImportError:
    LLM_IMPORTED = False
    def llm_available(): return False
    def _llm_config(): return ("", "", "")
    def extract_company_info(*a): return ""
    def parse_llm_output(*a): return {}


# ── 启发式关键词库 ────────────────────────────────────────────────

# 主营业务关键词 → 行业标签
INDUSTRY_PATTERNS = [
    (r"电商|电子商务|网购|淘宝|天猫|京东|拼多多|美团", "电子商务"),
    (r"社交|即时通讯|微信|QQ|聊天|社区|内容平台|短视频|抖音|快手|小红书", "社交媒体/内容平台"),
    (r"游戏|网游|手游|电竞|娱乐|网易|腾讯游戏|米哈游", "游戏/互动娱乐"),
    (r"云计算|云服务|SaaS|PaaS|IaaS|阿里云|腾讯云|华为云|AWS|Azure", "云计算/企业服务"),
    (r"人工智能|AI|大模型|机器学习|深度学习|NLP|CV|自动驾驶|智能", "人工智能"),
    (r"金融|支付|银行|保险|证券|理财|蚂蚁|微众|京东金融", "金融科技"),
    (r"芯片|半导体|集成电路|处理器|GPU|NPU|海思|寒武纪", "芯片/半导体"),
    (r"新能源|电池|光伏|储能|风电|电动车|汽车|比亚迪|蔚来|理想|小鹏", "新能源/智能汽车"),
    (r"物流|快递|配送|仓储|供应链|菜鸟|顺丰|京东物流", "物流/供应链"),
    (r"医疗|医药|医院|健康|生物|药明|恒瑞|百济", "医疗健康"),
    (r"教育|培训|在线教育|K12|职业|好未来|新东方|网易有道", "教育"),
    (r"搜索|搜索引擎|百度|信息流|广告|数字营销", "搜索引擎/数字广告"),
    (r"硬件|手机|通信|5G|设备|终端|华为|小米|OPPO|vivo", "硬件/通信设备"),
    (r"视频|直播|音乐|影视|内容|IP|爱奇艺|优酷|腾讯视频|B站|哔哩", "数字内容/流媒体"),
    (r"本地生活|外卖|餐饮|酒店|旅游|出行|打车|共享", "本地生活服务"),
    (r"安全|网络安全|信息安全|防火墙|VPN|奇安信|深信服", "网络安全"),
    (r"大数据|数据分析|数据平台|数据湖|数据仓库", "大数据/数据服务"),
]

# 融资/上市关键词
FUNDING_KEYWORDS = [
    r"融资|估值|IPO|上市|A轮|B轮|C轮|D轮|E轮|Pre-IPO|天使轮|种子轮",
    r"战略投资|收购|并购|合并|投资方|红杉|IDG|腾讯投资|阿里投资|高瓴",
    r"美元|亿元|亿美元|估值|市值|港交所|纳斯达克|纽交所|科创板|创业板",
]

# 口碑情感词典
POSITIVE_WORDS = [
    "福利好", "待遇好", "发展快", "技术强", "氛围好", "扁平化", "自由",
    "成长快", "晋升快", "年终奖", "股票", "期权", "弹性工作", "远程",
    "大牛多", "培训好", "文化好", "不加班", "人性化", "WLB", "work life balance",
    "团队好", "领导好", "前景好", "稳定", "靠谱", "推荐", "好评",
]
NEGATIVE_WORDS = [
    "加班", "996", "内卷", "PUA", "压力大", "工资低", "抠门", "裁员",
    "年终奖少", "晋升慢", "管理混乱", "政治斗争", "站队", "画饼",
    "福利差", "抠", "卷", "累", "坑", "差评", "避雷", "不推荐",
    "末尾淘汰", "361", "优化", "降薪", "欠薪", "倒闭", "暴雷",
]

# 面试相关关键词
INTERVIEW_KEYWORDS = [
    r"面试|面经|面试题|笔试|算法题|系统设计|behavior|HR面|技术面|群面|AC面",
    r"八股|八股文|leetcode|刷题|offer|谈薪|薪资|package|总包",
]


def _extract_industry(text: str) -> str:
    """从文本中提取行业标签"""
    scores = {}
    for pattern, industry in INDUSTRY_PATTERNS:
        matches = re.findall(pattern, text, re.IGNORECASE)
        if matches:
            scores[industry] = scores.get(industry, 0) + len(matches)
    if scores:
        return max(scores, key=scores.get)
    return "未识别"


def _extract_funding_news(snippets: list[str]) -> list[str]:
    """从搜索片段中提取融资/动态信息"""
    news = []
    for s in snippets:
        s_clean = re.sub(r'\s+', ' ', s).strip()
        if not s_clean or len(s_clean) < 15:
            continue
        for kw in FUNDING_KEYWORDS:
            if re.search(kw, s_clean, re.IGNORECASE):
                # 截取相关的1-2句
                sentences = re.split(r'[。！；\n]', s_clean)
                for sent in sentences:
                    if re.search(kw, sent, re.IGNORECASE) and len(sent) > 10:
                        news.append(sent.strip()[:200])
                        break
                break
    # 去重相似项
    seen = set()
    unique = []
    for n in news:
        key = n[:30]
        if key not in seen:
            seen.add(key)
            unique.append(n)
    return unique[:5]


def _extract_reputation(snippets: list[str]) -> dict:
    """从搜索片段中提取口碑关键词"""
    pos = []
    neg = []
    all_text = " ".join(snippets)

    for w in POSITIVE_WORDS:
        if w.lower() in all_text.lower():
            pos.append(w)
    for w in NEGATIVE_WORDS:
        if w.lower() in all_text.lower():
            neg.append(w)

    return {
        "positive": list(set(pos))[:8],
        "negative": list(set(neg))[:8],
        "sentiment": "偏正面" if len(pos) > len(neg) * 1.5 else (
            "偏负面" if len(neg) > len(pos) * 1.5 else "中性/混合"
        ),
    }


def _extract_interview(snippets: list[str]) -> list[str]:
    """从搜索片段中提取面试相关内容"""
    questions = []
    for s in snippets:
        s_clean = re.sub(r'\s+', ' ', s).strip()
        if not s_clean or len(s_clean) < 15:
            continue
        for kw in INTERVIEW_KEYWORDS:
            if re.search(kw, s_clean, re.IGNORECASE):
                sentences = re.split(r'[。？！\n]', s_clean)
                for sent in sentences:
                    if len(sent) > 15 and len(sent) < 300:
                        questions.append(sent.strip())
                        break
                break
    # 去重 + 取 top 5
    seen = set()
    unique = []
    for q in questions:
        key = q[:25]
        if key not in seen:
            seen.add(key)
            unique.append(q)
    return unique[:5]


# ── 主入口 ─────────────────────────────────────────────────────────

def quick_search(selected_text: str) -> dict:
    """
    划词查询：输入选中的文本（公司名称），返回结构化公司摘要。

    返回格式：
    {
        "query": str,
        "relevant": bool,          # 是否找到相关内容
        "summary": str,            # 公司简介（一句话）
        "industry": str,           # 主营业务/行业
        "recent_news": [str, ...], # 近期动态
        "reputation": {...},       # 口碑关键词
        "interview_questions": [str, ...], # 常见面试问题
        "sources": [...],          # 信息来源
        "note": str,               # 附加说明
    }
    """
    # 缓存（LLM 可用时跳过缓存，确保每次都获得智能结果）
    cache_key = hashlib.md5(f"quick|{selected_text.strip()}".encode()).hexdigest()
    use_llm = LLM_IMPORTED and llm_available()
    if not use_llm:
        cached = get_cache(cache_key)
        if cached:
            cached["_from_cache"] = True
            return cached

    text = selected_text.strip()
    result = {
        "_from_cache": False,
        "confidence": "none",
        "query": text,
        "relevant": False,
        "summary": "",
        "industry": "",
        "recent_news": [],
        "reputation": {"positive": [], "negative": [], "sentiment": ""},
        "interview_questions": [],
        "sources": [],
        "note": "",
    }

    if not text or len(text) < 2:
        result["note"] = "输入文本过短，请选择完整的公司名称"
        return result

    # ── 智能搜索（精确匹配 + 污染检测 + 自动纠偏）──
    def smart_search(query_base, dimension_hint=""):
        """精确搜索公司，检测污染后自动追加纠偏词"""
        # 第一轮：引号精确匹配 + 维度提示
        results = _multi_search(f'"{query_base}" {dimension_hint}', 5)
        # 检测是否被污染
        if results:
            polluted = sum(
                1 for r in results
                if any(w in r.get('title', '') for w in POLLUTION_WORDS)
            )
            if polluted >= len(results) * 0.5 or len(results) < 2:
                # 第二轮：去引号 + 业务纠偏词 + 排除污染词
                exclude = ' -' + ' -'.join(POLLUTION_WORDS[:8])
                extra = _multi_search(f'{query_base} AI 科技 公司 企业 融资{exclude}', 5)
                if extra:
                    results = extra if len(extra) > len(results) else results + extra
        return results

    overview_results = smart_search(text, "公司 简介 业务")
    reputation_results = smart_search(text, "员工 评价 怎么样")
    misc_results = smart_search(text, "融资 面试 招聘")

    all_results = overview_results + reputation_results + misc_results
    all_snippets = [r.get("snippet", "") for r in all_results]
    all_titles = [r.get("title", "") for r in all_results]
    all_text = " ".join(all_titles + all_snippets)

    # ── 污染检测 ──────────────────────────────
    polluted_count = sum(
        1 for r in all_results
        if any(w in r.get('title', '') for w in POLLUTION_WORDS)
    )
    is_polluted = len(all_results) > 0 and polluted_count >= len(all_results) * 0.4

    sources = []
    seen_urls = set()
    for r in all_results:
        url = r.get("url", "")
        if url and url not in seen_urls:
            seen_urls.add(url)
            sources.append({"title": r.get("title", ""), "url": url, "snippet": r.get("snippet", "")[:100]})
    result["sources"] = sources[:5]

    # ── 相关性判断 ──────────────────────────────
    # 如果搜索结果的标题/片段中频繁出现查询词，则认为相关
    query_chars = re.sub(r'\s+', '', text)
    match_count = len(re.findall(re.escape(query_chars), all_text, re.IGNORECASE))
    # 也检查部分匹配（如"字节跳动"匹配"字节"）
    if len(query_chars) >= 3:
        partial = query_chars[:3]
        partial_count = len(re.findall(re.escape(partial), all_text, re.IGNORECASE))
    else:
        partial_count = 0

    # 排除词：个人、非公司实体
    exclude_patterns = [
        r"电影|电视剧|小说|歌曲|专辑|游戏角色|演员|明星|艺人",
        r"个人博客|个人主页|微博|抖音号|小红书号",
        r"非营利|基金会|慈善|公益组织|政府|事业单位",
    ]
    is_excluded = any(re.search(p, all_text, re.IGNORECASE) for p in exclude_patterns)

    # 污染严重 → 强制降级
    if is_polluted and len([r for r in all_results if not any(w in r.get('title', '') for w in POLLUTION_WORDS)]) < 2:
        is_relevant = False
    else:
        is_relevant = (match_count >= 2 or partial_count >= 4) and not is_excluded and len(all_results) >= 2

    # ── 置信度判定 ──────────────────────────────
    if is_polluted:
        confidence = "none"  # 污染严重，即使部分匹配也不可信
    elif match_count >= 5 and not is_excluded and len(all_results) >= 3:
        confidence = "high"
    elif is_relevant:
        confidence = "low"
    else:
        confidence = "none"

    result["confidence"] = confidence

    # ── LLM 智能提取（优先）──────────────────
    if not LLM_IMPORTED:
        print("[QuickSearch] LLM not imported (llm_client.py missing)")
    elif not use_llm:
        key, _, _, _, _ = _llm_config()
        print(f"[QuickSearch] LLM not available (key={'yes' if key else 'no'}, len={len(key) if key else 0})")

    if use_llm and len(all_results) >= 1:
        llm_text = ""
        for attempt in range(2):  # 最多重试一次（LLM 可能非确定性判 none）
            try:
                print(f"[QuickSearch] Calling LLM for: {text} (attempt {attempt+1})")
                llm_text = extract_company_info(text, all_results)
                if llm_text:
                    parsed = parse_llm_output(llm_text)
                    if parsed.get("confidence") != "none" or attempt == 1:
                        break  # 拿到非 none 结果，或已是最后一次
                    print("[QuickSearch] LLM returned none, retrying...")
                else:
                    print("[QuickSearch] LLM returned empty text")
                    break
            except Exception as e:
                import traceback
                print(f"[QuickSearch] LLM failed: {e}")
                traceback.print_exc()
                result["note"] = f"LLM 调用失败: {str(e)[:80]}，已回退启发式"
                break

        if llm_text:
            parsed = parse_llm_output(llm_text)
            result["confidence"] = parsed.get("confidence", "low")
            result["relevant"] = parsed.get("relevant", False)
            result["summary"] = parsed.get("summary", "")[:500]
            result["industry"] = parsed.get("industry", "")
            result["recent_news"] = parsed.get("recent_news", [])[:5]
            result["reputation"] = parsed.get("reputation", {})
            result["interview_questions"] = parsed.get("interview_questions", [])[:5]
            result["note"] = "🧠 LLM 智能提取"
            result["llm_used"] = True
            print(f"[QuickSearch] LLM done: confidence={result['confidence']}")

            if result["confidence"] == "none":
                result["summary"] = f"未能找到与「{text}」直接相关的公司信息。"
                result["note"] = "可能原因：① 该公司名称不准确或过于冷门；② 搜索内容不包含公开企业信息。建议尝试更完整的公司全称。"

            set_cache(cache_key, result)
            return result

    # ── 启发式提取（兜底）─────────────────────
    result["llm_used"] = False

    if not is_relevant:
        result["relevant"] = False
        result["summary"] = f"未能找到与「{text}」直接相关的公司信息。"
        if is_polluted:
            result["note"] = "搜索结果被无关内容污染（如同名汉字释义）。建议：① 配置 LLM API Key 获得语义理解能力；② 使用更完整的公司全称（如加上'有限公司'、'科技'等后缀）。"
        else:
            result["note"] = "可能原因：① 该公司名称不准确或过于冷门；② 搜索内容不包含公开企业信息。建议尝试更完整的公司全称。"
        set_cache(cache_key, result)
        return result

    result["relevant"] = True

    # 1. 公司简介（一句话）：取排名第一的相关搜索结果的 snippet
    best_snippet = ""
    for r in all_results:
        s = r.get("snippet", "")
        if len(s) > 30 and re.search(re.escape(query_chars[:min(len(query_chars), 4)]), s, re.IGNORECASE):
            best_snippet = re.sub(r'\s+', ' ', s).strip()
            break
    if best_snippet and len(best_snippet) > 200:
        sentences = re.split(r'[。；]', best_snippet)
        best_snippet = "。".join(sentences[:2]) + "。"
    result["summary"] = best_snippet or f"关于「{text}」的公开企业信息有限，建议查阅工商信息平台。"
    result["summary"] = result["summary"][:500]

    # 2. 行业
    result["industry"] = _extract_industry(all_text)

    # 3. 近期动态
    result["recent_news"] = _extract_funding_news(all_snippets)

    # 4. 口碑关键词
    result["reputation"] = _extract_reputation(all_snippets)

    # 5. 面试问题（如有）
    result["interview_questions"] = _extract_interview(all_snippets)

    # 附加说明
    parts = ["⚠️ 启发式提取（准确度有限，建议配置 LLM API Key）"]
    if not result["summary"] or len(result["summary"]) < 30:
        parts.append("公司简介信息有限")
    if not result["recent_news"]:
        parts.append("未提取到近期融资/动态")
    if not result["interview_questions"]:
        parts.append("未找到面试相关信息")
    result["note"] = "；".join(parts)

    # 写入缓存
    set_cache(cache_key, result)
    return result


# ── 测试 ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    query = sys.argv[1] if len(sys.argv) > 1 else "字节跳动"
    print(f"划词查询: {query}")
    print("=" * 60)
    r = quick_search(query)
    print(f"相关: {r['relevant']}")
    print(f"行业: {r['industry']}")
    print(f"简介: {r['summary'][:200]}...")
    print(f"动态 ({len(r['recent_news'])}):")
    for n in r["recent_news"][:3]:
        print(f"  • {n[:100]}...")
    print(f"口碑: {r['reputation']['sentiment']}")
    print(f"  正面: {', '.join(r['reputation']['positive'][:5])}")
    print(f"  负面: {', '.join(r['reputation']['negative'][:5])}")
    print(f"面试 ({len(r['interview_questions'])}):")
    for q in r["interview_questions"][:3]:
        print(f"  • {q[:100]}...")
    print(f"来源: {len(r['sources'])}")
    print(f"备注: {r['note']}")
