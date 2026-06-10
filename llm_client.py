"""
LLM 智能提取客户端
支持：DeepSeek（默认，国内直连，便宜）、OpenAI 兼容接口
配置优先级：环境变量 > config.json > 默认值
"""
import os
import json
import hashlib
from datetime import datetime
from typing import Optional

import requests

# ── 配置文件路径 ──────────────────────────────────────────────────
CONFIG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge_base")
CONFIG_FILE = os.path.join(CONFIG_DIR, "llm_config.json")
os.makedirs(CONFIG_DIR, exist_ok=True)

# ── 默认值 ────────────────────────────────────────────────────────
DEFAULT_API_BASE = "https://api.deepseek.com/v1"
DEFAULT_MODEL = "deepseek-chat"


def _load_config() -> dict:
    """从配置文件加载 LLM 设置"""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, KeyError):
            pass
    return {}


def save_config(api_key: str, api_base: str = "", model: str = ""):
    """保存 LLM 配置到文件"""
    cfg = _load_config()
    if api_key:
        cfg["api_key"] = api_key
    if api_base:
        cfg["api_base"] = api_base
    if model:
        cfg["model"] = model
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    # 重置缓存
    global _checked, _available
    _checked = False
    _available = False


def get_config() -> dict:
    """获取当前配置（隐藏 key 的大部分）"""
    cfg = _load_config()
    env_key = os.environ.get("LLM_API_KEY", "")
    key = env_key or cfg.get("api_key", "")
    base = os.environ.get("LLM_API_BASE", "") or cfg.get("api_base", DEFAULT_API_BASE)
    model = os.environ.get("LLM_MODEL", "") or cfg.get("model", DEFAULT_MODEL)
    return {
        "has_key": bool(key),
        "key_preview": (key[:8] + "****" + key[-4:]) if len(key) > 12 else ("****" if key else ""),
        "api_base": base,
        "model": model,
        "source": "env" if env_key else ("config" if cfg.get("api_key") else "none"),
    }


def _get_effective_config():
    """获取生效的配置（环境变量优先）"""
    cfg = _load_config()
    key = os.environ.get("LLM_API_KEY", "") or cfg.get("api_key", "")
    base = (os.environ.get("LLM_API_BASE", "") or cfg.get("api_base", DEFAULT_API_BASE)).rstrip("/")
    model = os.environ.get("LLM_MODEL", "") or cfg.get("model", DEFAULT_MODEL)
    max_tokens = int(os.environ.get("LLM_MAX_TOKENS", "1200"))
    temperature = float(os.environ.get("LLM_TEMPERATURE", "0.1"))
    return key, base, model, max_tokens, temperature


# 状态缓存
_checked = False
_available = False


def is_available() -> bool:
    """检查 LLM 是否已配置（只检查 Key，不做网络验证）"""
    global _checked, _available
    # 每次都重新读配置（支持运行时配置变更）
    key, _, _, _, _ = _get_effective_config()
    _available = bool(key and len(key) > 10)
    _checked = True
    return _available


# ── 系统提示词（用户提供的完整规范）─────────────────────────────────

SYSTEM_PROMPT = """【角色】
你是一个专业的公司信息助手。你的任务是根据用户划选的文本（通常是公司名称）以及联网搜索返回的片段，提供准确的公司信息。

【输入】
- 用户划选的文本：{selected_text}
- 联网搜索返回的片段（title + snippet + 来源域名）：{search_results}

【处理流程】
第一步：相关性判别
请逐条判断每条搜索结果是否与"用户想要查询的公司"直接相关。
相关性标准：
- 结果中提到的公司名称/品牌名与用户划选的文本高度一致（允许别名、大小写、部分中英文差异）
- 结果内容属于公司介绍、工商信息、招聘评价、融资新闻、产品动态、社交媒体讨论等企业相关范畴
- 排除以下情况：完全同名但实际是个人、产品、非营利组织、地点、影视作品等；或者结果只是偶然包含这个词但主体不相关（例如搜索"月之暗面"但结果全是关于"月"字释义、月亮的科普内容，这属于完全不相关）

第二步：信息提取
情况A：至少一条搜索结果与目标公司直接相关
- 从相关结果中提取，按以下格式输出：
  - 公司简介：一句话，100字以内
  - 主营业务 / 行业
  - 近期动态（如有，每条不超过50字；没有则写"暂无数据"）
  - 薪资范围（如有提及具体数字或范围则提取，否则写"暂无数据"）
  - 口碑关键词：正面：xxx / 负面：xxx（各不超过5个，没有则写"暂无数据"）
  - 常见面试问题（如有提及，最多5条；没有则写"暂无数据"）
- 第一行输出 {"confidence": "high"}，然后换行输出结构化信息。

情况B：搜索结果完全无关，但你根据自己的训练数据认识这家公司
- 基于你的知识（而非搜索结果）输出公司信息，格式同情况A
- 在公司简介末尾标注「（基于模型知识，非实时搜索结果）」
- 第一行输出 {"confidence": "low"}，然后换行输出公司信息。
- 如果薪资、动态、面试等无法从知识中确定，写"暂无数据"即可，不要编造。
- 【重要】只要你能在训练数据中确认这是一家真实存在的公司，即使搜索结果全是噪音，也必须走情况B输出信息，不要走情况C！

情况C：搜索结果完全无关，且你也不认识这家公司
- 输出固定文案：
  "未能找到与「{selected_text}」直接相关的公司信息。可能原因：① 该公司名称不准确或过于冷门；② 搜索内容不包含公开企业信息。建议您手动搜索并尝试更完整的公司全称。"
- 第一行输出 {"confidence": "none"}

【约束】
- 搜索结果是判断的主要依据，训练知识仅在搜索结果完全无关时作为兜底
- 绝对禁止编造不存在的信息。如果搜索结果和训练知识都无法确认，必须走情况C
- 保持中立、客观，不要添加情感色彩或广告用语"""


def extract_company_info(selected_text: str, search_results: list[dict]) -> str:
    """
    调用 LLM 从搜索结果中提取结构化公司信息。

    参数:
        selected_text: 用户选中的文本（公司名称）
        search_results: [{"title":..., "snippet":..., "url":...}, ...]

    返回:
        LLM 的原始文本输出（第一行 JSON置信度 + 结构化信息）
    """
    if not is_available():
        return ""

    key, base, model, max_tokens, temperature = _get_effective_config()

    # 格式化搜索结果为文本
    results_text = ""
    for i, r in enumerate(search_results[:6], 1):
        domain = r.get("url", "").split("/")[2] if "/" in r.get("url", "") else "未知来源"
        results_text += f"[{i}] 标题: {r.get('title', '')}\n"
        results_text += f"    摘要: {r.get('snippet', '')[:300]}\n"
        results_text += f"    来源: {domain}\n\n"

    user_prompt = f"用户划选的文本：{selected_text}\n\n联网搜索返回的片段：\n{results_text}"

    try:
        resp = requests.post(
            f"{base}/chat/completions",
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                "max_tokens": max_tokens,
                "temperature": temperature,
                "stream": False,
            },
            timeout=25,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()
    except Exception as e:
        print(f"[LLM] Error: {e}")
        return ""


# ── 结构化解析 ────────────────────────────────────────────────────

def parse_llm_output(llm_text: str) -> dict:
    """
    解析 LLM 输出文本。兼容多种格式：
    - Markdown: **公司简介** 内容
    - 中文标点: 公司简介：内容
    - 混合格式
    """
    import re

    result = {
        "confidence": "none",
        "relevant": False,
        "summary": "",
        "industry": "",
        "salary": "",
        "recent_news": [],
        "reputation": {"positive": [], "negative": [], "sentiment": ""},
        "interview_questions": [],
        "note": "",
        "raw": llm_text,
    }

    if not llm_text or len(llm_text) < 10:
        return result

    text = llm_text.strip()
    lines = text.split("\n")

    # ── 1. Confidence ──────────────────────────
    first_line = lines[0].strip()
    try:
        conf_match = re.search(r'\{[^}]+\}', first_line)
        if conf_match:
            conf_data = json.loads(conf_match.group())
            result["confidence"] = conf_data.get("confidence", "none")
    except (json.JSONDecodeError, AttributeError):
        if "high" in first_line.lower():
            result["confidence"] = "high"
        elif "low" in first_line.lower():
            result["confidence"] = "low"

    result["relevant"] = result["confidence"] != "none"
    if not result["relevant"]:
        result["summary"] = text.replace(first_line, "").strip()
        result["note"] = "LLM 判定无相关结果"
        return result

    # ── 2. 通用字段提取（简单正则，兼容 LLM 各种输出格式）────
    def extract_field(label_patterns, text, multiline=False):
        """从 LLM 输出中提取字段值。label_patterns 是备选标签列表。"""
        for pat in label_patterns:
            m = re.search(rf'{pat}[：:]\s*(.+)', text)
            if m:
                val = re.sub(r'^[-•*\s]+', '', m.group(1)).strip()
                if val and len(val) > 1:
                    return val
        return ""

    # 公司简介
    result["summary"] = extract_field(
        ['公司简[介介绍]', r'\*?\*?公司简[介介绍]\*?\*?'], text)[:500]

    # 主营业务/行业
    result["industry"] = extract_field(
        [r'主营业务\s*[／/]?\s*[行业]*', r'\*?\*?主营业务[^：:]*\*?\*?'], text)

    # 近期动态
    raw_dynamic = extract_field([r'近期动态', r'\*?\*?近期动态\*?\*?'], text)
    if raw_dynamic:
        for line in raw_dynamic.split("\n"):
            line = re.sub(r'^[\d\-\•\.\*\s]+', '', line).strip()
            if line and len(line) > 6 and not re.search(r'^(暂无|未提及|没有)', line):
                result["recent_news"].append(line)

    # 薪资范围
    result["salary"] = extract_field([r'薪资范围', r'\*?\*?薪资范围\*?\*?'], text)

    # 口碑关键词
    rep_text = extract_field([r'口碑[关键词]*', r'\*?\*?口碑[关键词]*\*?\*?'], text)
    if rep_text:
        pos_m = re.search(r'(?:正面|👍|优点)[：:]\s*(.+?)(?:\s*/\s*(?:负面|👎|缺点|$)|$)', rep_text)
        neg_m = re.search(r'(?:负面|👎|缺点)[：:]\s*(.+?)$', rep_text)
        if pos_m:
            pos_text = pos_m.group(1).strip()
            if pos_text and not re.search(r'^(暂无|未提及|无|没有)', pos_text):
                result["reputation"]["positive"] = [w.strip() for w in re.split(r'[、，,；;]', pos_text) if w.strip() and len(w.strip()) > 1]
        if neg_m:
            neg_text = neg_m.group(1).strip()
            if neg_text and not re.search(r'^(暂无|未提及|无|没有)', neg_text):
                result["reputation"]["negative"] = [w.strip() for w in re.split(r'[、，,；;]', neg_text) if w.strip() and len(w.strip()) > 1]

    # 常见面试问题
    raw_interview = extract_field([r'常见面试[问题题]', r'\*?\*?常见面试[问题题]\*?\*?'], text)
    if raw_interview:
        for line in raw_interview.split("\n"):
            line = re.sub(r'^[\d\-\•\.\*\s]+', '', line).strip()
            if line and len(line) > 6 and not re.search(r'^(暂无|未提及|没有)', line):
                result["interview_questions"].append(line)

    # ── 3. 兜底：如果 summary 为空，取第一段实质性文本 ──
    if not result["summary"]:
        for line in lines[1:]:
            line = line.strip()
            line = re.sub(r'^[-•*\s]+', '', line)
            if line and len(line) > 20:
                result["summary"] = line[:500]
                break

    return result


# ── 快速测试 ─────────────────────────────────────────────────────
if __name__ == "__main__":
    if not is_available():
        print("LLM 未配置。请设置环境变量 LLM_API_KEY")
        print("  DeepSeek: https://platform.deepseek.com/api_keys")
        print("  获取 API Key 后: set LLM_API_KEY=sk-xxxx")
        exit(1)

    print(f"LLM 已就绪: {MODEL} @ {API_BASE}")
    print()
    # 模拟搜索
    mock_results = [
        {"title": "月之暗面（Moonshot AI）- 官方网站", "snippet": "月之暗面（Moonshot AI）成立于2023年，是一家中国人工智能初创公司，专注于大语言模型研发。其产品Kimi智能助手支持200万字长文本输入。", "url": "https://www.moonshot.cn/"},
        {"title": "月之暗面完成超10亿美元融资，估值达33亿美元", "snippet": "2025年，月之暗面完成新一轮融资，由红杉中国领投。公司估值达33亿美元，成为国内大模型独角兽。", "url": "https://example.com/news1"},
        {"title": "月之暗面员工评价-脉脉", "snippet": "技术氛围好，大牛多，发展快。但加班较多，业务方向频繁调整。薪资行业中等偏上。", "url": "https://maimai.cn/..."},
    ]
    output = extract_company_info("月之暗面", mock_results)
    print("LLM 输出:")
    print(output)
    print()
    print("解析结果:")
    parsed = parse_llm_output(output)
    for k, v in parsed.items():
        if k != "raw":
            print(f"  {k}: {v}")
