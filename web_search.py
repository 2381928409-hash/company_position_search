"""
网络实时搜索模块 v3
搜索源：Bing API > 百度百科 > Bing HTML > DDG（自动降级）
"""
import json
import os
import hashlib
import threading
from datetime import datetime, timedelta
from typing import Optional

# ── 新搜索源模块 ──────────────────────────────────────────────────
from search_sources import smart_search as _smart_search

# ── Cache ─────────────────────────────────────────────────────────
CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge_base")
CACHE_FILE = os.path.join(CACHE_DIR, "web_cache.json")
CACHE_TTL_HOURS = 24
os.makedirs(CACHE_DIR, exist_ok=True)

_cache_lock = threading.Lock()


def _load_cache():
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            now = datetime.now()
            expired = [k for k, v in data.items()
                       if now - datetime.fromisoformat(v.get("cached_at", "2000-01-01T00:00:00")) > timedelta(hours=CACHE_TTL_HOURS)]
            for k in expired:
                del data[k]
            return data
        except (json.JSONDecodeError, KeyError):
            return {}
    return {}


def _save_cache(data):
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_cache(key: str) -> Optional[dict]:
    with _cache_lock:
        cache = _load_cache()
        entry = cache.get(key)
        if entry:
            cached_at = datetime.fromisoformat(entry.get("cached_at", "2000-01-01T00:00:00"))
            if datetime.now() - cached_at < timedelta(hours=CACHE_TTL_HOURS):
                return entry.get("data")
    return None


def set_cache(key: str, data: dict):
    with _cache_lock:
        cache = _load_cache()
        cache[key] = {"cached_at": datetime.now().isoformat(), "data": data}
        _save_cache(cache)


# ── 统一搜索入口（向后兼容）───────────────────────────────────────

def _multi_search(query: str, max_results: int = 5) -> list[dict]:
    """多源搜索，自动降级（向后兼容旧接口）"""
    return _smart_search(query, max_results)


def _search_wiki(company_name: str, lang: str = "zh") -> Optional[dict]:
    """Wikipedia 百科查询（可能需要代理）"""
    from urllib.parse import quote
    import requests as req
    for attempt_lang in [lang, "en"] if lang == "zh" else [lang]:
        try:
            search_url = f"https://{attempt_lang}.wikipedia.org/w/api.php"
            resp = req.get(search_url, params={
                "action": "query", "list": "search", "srsearch": company_name,
                "format": "json", "srlimit": 3,
            }, timeout=8, headers={"User-Agent": "CompanyIntel/1.0"})
            pages = resp.json().get("query", {}).get("search", [])
            if not pages:
                continue
            page_id = pages[0]["pageid"]
            title = pages[0]["title"]
            resp = req.get(search_url, params={
                "action": "query", "prop": "extracts", "exintro": 1,
                "explaintext": 1, "pageids": page_id, "format": "json",
            }, timeout=8, headers={"User-Agent": "CompanyIntel/1.0"})
            page = resp.json().get("query", {}).get("pages", {}).get(str(page_id), {})
            summary = page.get("extract", "")
            return {
                "title": title,
                "summary": summary[:1500] if summary else "",
                "url": f"https://{attempt_lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}",
                "page_id": page_id, "lang": attempt_lang,
            }
        except Exception as e:
            print(f"[Wiki/{attempt_lang}] Error: {e}")
            continue
    return None


def web_intel_search(company: str, position: str = "") -> dict:
    """
    综合网络搜索：对公司+岗位进行多维度搜索。
    结果自动缓存 24 小时。
    """
    cache_key = hashlib.md5(f"{company}|{position}".encode()).hexdigest()
    cached = get_cache(cache_key)
    if cached:
        cached["_from_cache"] = True
        return cached

    result = {
        "_from_cache": False,
        "_searched_at": datetime.now().isoformat(),
        "company": company,
        "position": position,
        "wikipedia": None,
        "web_overview": [],
        "web_news": [],
        "web_reputation": [],
        "web_salary": [],
        "web_interview": [],
        "sources": [],
    }

    # ── 1. Wikipedia ───────────────────────────────
    wiki = _search_wiki(company)
    if wiki:
        result["wikipedia"] = wiki
        result["sources"].append({"name": "Wikipedia", "url": wiki["url"]})

    # ── 2. 并行多引擎搜索 ────────────────────────
    # 引号精确匹配公司全名，避免分词
    search_tasks = [
        (f'"{company}" 公司 业务 简介 主营业务', "web_overview"),
        (f'"{company}" 融资 上市 最新动态 2026', "web_news"),
        (f'"{company}" 员工 评价 口碑 工作体验 怎么样', "web_reputation"),
    ]
    if position:
        search_tasks += [
            (f'"{company}" {position} 薪资 待遇 月薪 2026', "web_salary"),
            (f'"{company}" {position} 面试 面经 面试题', "web_interview"),
        ]

    threads = []
    for query, key in search_tasks:
        t = threading.Thread(target=lambda q=query, k=key: result.update({k: _multi_search(q)}))
        t.start()
        threads.append(t)

    for t in threads:
        t.join(timeout=25)

    # ── 3. 引号搜索不够 → 去掉引号兜底 ────────
    fallback_map = {
        "web_overview": f"{company} 公司 业务 简介",
        "web_news": f"{company} 融资 动态 2026",
        "web_reputation": f"{company} 员工 评价 口碑",
    }
    if position:
        fallback_map["web_salary"] = f"{company} {position} 薪资 待遇"
        fallback_map["web_interview"] = f"{company} {position} 面试 面经"

    for key, query in fallback_map.items():
        if len(result.get(key, [])) < 2:
            try:
                extra = _multi_search(query, 3)
                result[key].extend(extra)
            except Exception:
                pass

    # ── 4. 补充英文搜索（如中文结果少） ────────
    if position and len(result.get("web_salary", [])) < 2:
        try:
            en_query = f"{company} {position} salary 2026"
            result["web_salary"].extend(_multi_search(en_query, 3))
        except Exception:
            pass

    if position and len(result.get("web_interview", [])) < 2:
        try:
            en_query = f"{company} {position} interview questions"
            result["web_interview"].extend(_multi_search(en_query, 3))
        except Exception:
            pass

    # 去重 sources
    seen = set()
    unique_sources = []
    for key in ["web_overview", "web_news", "web_reputation", "web_salary", "web_interview"]:
        for item in result.get(key, []):
            url = item.get("url", "")
            if url and url not in seen:
                seen.add(url)
                unique_sources.append({"name": item.get("title", ""), "url": url})
    result["sources"] = unique_sources[:20]

    # ── 5. LLM 智能提取（如有配置）─────────────────
    try:
        from llm_client import is_available, extract_company_info, parse_llm_output
        if is_available():
            # 把所有维度的搜索结果都传给 LLM
            all_web_results = (
                result.get("web_overview", []) +
                result.get("web_news", []) +
                result.get("web_reputation", []) +
                result.get("web_salary", []) +
                result.get("web_interview", [])
            )
            if all_web_results:
                llm_text = extract_company_info(company, all_web_results[:10])
                if llm_text:
                    parsed = parse_llm_output(llm_text)
                    if parsed.get("relevant"):
                        result["llm_summary"] = parsed.get("summary", "")
                        result["llm_industry"] = parsed.get("industry", "")
                        result["llm_news"] = parsed.get("recent_news", [])
                        result["llm_reputation"] = parsed.get("reputation", {})
                        result["llm_salary"] = parsed.get("salary", "")
                        result["llm_interview"] = parsed.get("interview_questions", [])
                        result["llm_confidence"] = parsed.get("confidence", "low")
                        print(f"[WebIntel] LLM enhanced: confidence={result['llm_confidence']}")
    except Exception as e:
        print(f"[WebIntel] LLM enhancement failed: {e}")

    # 写入缓存
    set_cache(cache_key, result)
    return result


# ── 快速测试 ─────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    company = sys.argv[1] if len(sys.argv) > 1 else "阿里巴巴"
    position = sys.argv[2] if len(sys.argv) > 2 else "软件工程师"

    print(f"搜索: {company} + {position}")
    print("=" * 60)
    result = web_intel_search(company, position)

    if result.get("wikipedia"):
        w = result["wikipedia"]
        print(f"\n📚 Wikipedia ({w.get('lang','')}): {w['title']}")
        print(f"   {w['summary'][:200]}...")

    for key, label in [
        ("web_overview", "📊 业务速览"),
        ("web_news", "📰 最新动态"),
        ("web_reputation", "💬 口碑"),
        ("web_salary", "💰 薪资"),
        ("web_interview", "🎯 面试"),
    ]:
        items = result.get(key, [])
        if items:
            print(f"\n{label} ({len(items)}条):")
            for item in items[:3]:
                print(f"   • {item['title']}")
                print(f"     {item['snippet'][:120]}...")

    print(f"\n📎 来源: {len(result['sources'])} 个唯一链接")
    print(f"💾 缓存: {'命中' if result['_from_cache'] else '新增'}")
