"""
搜索源模块 — 可插拔的多搜索源，自动降级
来源优先级: Bing API > 百度百科 API > Bing HTML > DDG > Baidu HTML
"""
import os
import json
import re
import requests
from typing import Optional

# ── 配置文件 ──────────────────────────────────────────────────────
CONFIG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge_base")
SEARCH_CONFIG_FILE = os.path.join(CONFIG_DIR, "search_config.json")
os.makedirs(CONFIG_DIR, exist_ok=True)


def _load_config() -> dict:
    if os.path.exists(SEARCH_CONFIG_FILE):
        try:
            with open(SEARCH_CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, KeyError):
            pass
    return {}


def save_search_config(bing_api_key: str = ""):
    """保存搜索配置"""
    cfg = _load_config()
    if bing_api_key:
        cfg["bing_api_key"] = bing_api_key
    with open(SEARCH_CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def get_search_config() -> dict:
    """获取搜索配置状态"""
    cfg = _load_config()
    env_key = os.environ.get("BING_API_KEY", "")
    key = env_key or cfg.get("bing_api_key", "")
    return {
        "has_bing_api": bool(key),
        "bing_key_preview": (key[:6] + "****" + key[-4:]) if len(key) > 10 else ("****" if key else ""),
        "source": "env" if env_key else ("config" if cfg.get("bing_api_key") else "none"),
    }


def _get_bing_api_key() -> str:
    cfg = _load_config()
    return os.environ.get("BING_API_KEY", "") or cfg.get("bing_api_key", "")


SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
})


# ═══════════════════════════════════════════════════════════════════
#  搜索源 1: Bing Web Search API（首选）
#  免费 1000次/月, 国内直连, 返回结构化 JSON
#  注册: https://portal.azure.com → 创建 Bing Search 资源
# ═══════════════════════════════════════════════════════════════════

def search_bing_api(query: str, max_results: int = 8) -> list[dict]:
    """
    Bing Web Search API v7 — 返回结构化 JSON
    """
    api_key = _get_bing_api_key()
    if not api_key:
        return []

    try:
        resp = SESSION.get(
            "https://api.bing.microsoft.com/v7.0/search",
            params={"q": query, "count": max_results, "mkt": "zh-CN", "setLang": "zh-Hans"},
            headers={"Ocp-Apim-Subscription-Key": api_key},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        results = []
        for page in data.get("webPages", {}).get("value", [])[:max_results]:
            results.append({
                "title": page.get("name", ""),
                "snippet": page.get("snippet", ""),
                "url": page.get("url", ""),
                "source": "bing_api",
            })
        return results
    except Exception as e:
        print(f"[Bing API] Error: {e}")
        return []


# ═══════════════════════════════════════════════════════════════════
#  搜索源 2: 搜狗搜索（国内免费，中文分词好）
# ═══════════════════════════════════════════════════════════════════

def search_sogou(query: str, max_results: int = 5) -> list[dict]:
    """搜狗搜索 — 中文搜索质量好，国内直连"""
    try:
        resp = SESSION.get(
            "https://www.sogou.com/web",
            params={"query": query},
            timeout=10,
        )
        resp.raise_for_status()
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(resp.text, "html.parser")
        results = []
        for item in soup.select(".results .rb, .vrwrap, .result")[:max_results]:
            title_el = item.select_one("h3 a")
            snippet_el = item.select_one(".str-text, .space-txt, .str_info, .fb")
            if title_el:
                results.append({
                    "title": title_el.get_text(strip=True),
                    "snippet": snippet_el.get_text(strip=True) if snippet_el else "",
                    "url": title_el.get("href", ""),
                    "source": "sogou",
                })
        return results
    except Exception as e:
        print(f"[Sogou] Error: {e}")
        return []


# ═══════════════════════════════════════════════════════════════════
#  搜索源 3: 360搜索（国内免费，反爬宽松）
# ═══════════════════════════════════════════════════════════════════

def search_360(query: str, max_results: int = 5) -> list[dict]:
    """360搜索 — 中文搜索，国内直连"""
    try:
        resp = SESSION.get(
            "https://www.so.com/s",
            params={"q": query},
            timeout=10,
        )
        resp.raise_for_status()
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(resp.text, "html.parser")
        results = []
        for item in soup.select(".result, .res-list, li.res")[:max_results]:
            title_el = item.select_one("h3 a")
            snippet_el = item.select_one(".res-desc, .res-summary, .ft-watermark")
            if title_el:
                results.append({
                    "title": title_el.get_text(strip=True),
                    "snippet": snippet_el.get_text(strip=True) if snippet_el else "",
                    "url": title_el.get("href", ""),
                    "source": "360",
                })
        return results
    except Exception as e:
        print(f"[360] Error: {e}")
        return []


# ═══════════════════════════════════════════════════════════════════
#  搜索源 4: Bing HTML 抓取（兜底）
# ═══════════════════════════════════════════════════════════════════

def search_bing_html(query: str, max_results: int = 5) -> list[dict]:
    """Bing cn.bing.com HTML 解析"""
    try:
        resp = SESSION.get(
            "https://cn.bing.com/search",
            params={"q": query, "count": max_results, "setlang": "zh-Hans", "mkt": "zh-CN"},
            timeout=12,
        )
        resp.raise_for_status()
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(resp.text, "html.parser")
        results = []
        for item in soup.select("li.b_algo")[:max_results]:
            title_el = item.select_one("h2 a")
            snippet_el = item.select_one(".b_caption p, .b_lineclamp2")
            if title_el:
                results.append({
                    "title": title_el.get_text(strip=True),
                    "snippet": snippet_el.get_text(strip=True) if snippet_el else "",
                    "url": title_el.get("href", ""),
                    "source": "bing_html",
                })
        return results
    except Exception as e:
        print(f"[Bing HTML] Error: {e}")
        return []


# ═══════════════════════════════════════════════════════════════════
#  搜索源 4: DDG（兜底）
# ═══════════════════════════════════════════════════════════════════

def search_ddg(query: str, max_results: int = 5) -> list[dict]:
    """DuckDuckGo"""
    try:
        from duckduckgo_search import DDGS
        results = []
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=max_results):
                results.append({
                    "title": r.get("title", ""),
                    "snippet": r.get("body", ""),
                    "url": r.get("href", ""),
                    "source": "ddg",
                })
        return results
    except (ImportError, Exception) as e:
        if not isinstance(e, ImportError):
            print(f"[DDG] Error: {e}")
        return []


# ═══════════════════════════════════════════════════════════════════
#  统一搜索入口 - 自动降级
# ═══════════════════════════════════════════════════════════════════

def smart_search(query: str, max_results: int = 5) -> list[dict]:
    """
    智能搜索：多源依次尝试，第一个有结果的立即返回。
    优先级: 360 > 搜狗 > Bing API > Bing HTML > DDG
    """
    # 1. 360搜索（中文好，国内直连，反爬宽松）
    results = search_360(query, max_results)
    if len(results) >= 2:
        print(f"[Search] 360: {len(results)} results")
        return results

    # 2. 搜狗（中文搜索好，但并发多易触发反爬，仅360不够时启用）
    results = search_sogou(query, max_results)
    if len(results) >= 2:
        print(f"[Search] Sogou: {len(results)} results")
        return results

    # 3. Bing API（结构化 JSON，需 Key）
    results = search_bing_api(query, max_results)
    if results:
        print(f"[Search] Bing API: {len(results)} results")
        return results

    # 4. Bing HTML（兜底）
    results = search_bing_html(query, max_results)
    if len(results) >= 2:
        print(f"[Search] Bing HTML: {len(results)} results")
        return results

    # 5. DDG
    results = search_ddg(query, max_results)
    if results:
        print(f"[Search] DDG: {len(results)} results")
        return results

    print(f"[Search] All sources failed for: {query[:60]}")
    return []


def get_company_wiki(company_name: str) -> Optional[dict]:
    """
    获取公司百科信息（Wikipedia，需代理或国外网络）
    """
    try:
        from urllib.parse import quote
        for lang in ["zh", "en"]:
            try:
                search_url = f"https://{lang}.wikipedia.org/w/api.php"
                resp = SESSION.get(search_url, params={
                    "action": "query", "list": "search", "srsearch": company_name,
                    "format": "json", "srlimit": 3,
                }, timeout=8)
                pages = resp.json().get("query", {}).get("search", [])
                if not pages:
                    continue
                page_id = pages[0]["pageid"]
                title = pages[0]["title"]
                resp = SESSION.get(search_url, params={
                    "action": "query", "prop": "extracts", "exintro": 1,
                    "explaintext": 1, "pageids": page_id, "format": "json",
                }, timeout=8)
                page = resp.json().get("query", {}).get("pages", {}).get(str(page_id), {})
                summary = page.get("extract", "")
                return {
                    "title": title,
                    "summary": summary[:1500] if summary else "",
                    "url": f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}",
                    "page_id": page_id, "lang": lang, "source": "wikipedia",
                }
            except Exception:
                continue
    except Exception as e:
        print(f"[Wiki] Error: {e}")
    return None


# ── 测试 ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    q = sys.argv[1] if len(sys.argv) > 1 else "月之暗面"

    print(f"搜索: {q}")
    print(f"Bing API Key: {'已配置' if _get_bing_api_key() else '未配置'}")
    print("=" * 60)

    # 百科
    print("\n--- 百科 ---")
    wiki = get_company_wiki(q)
    if wiki:
        print(f"  {wiki['title']} ({wiki.get('source','?')})")
        print(f"  {wiki['summary'][:200]}...")
    else:
        print("  无结果")

    # 搜索
    print("\n--- 网页搜索 ---")
    results = smart_search(q, 5)
    for i, r in enumerate(results, 1):
        print(f"  [{i}] {r['title'][:80]} ({r.get('source','?')})")
        print(f"      {r['snippet'][:120]}...")
