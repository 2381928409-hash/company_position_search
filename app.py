"""
公司+岗位智能查询系统 - Backend
Flask API server with mock data + custom knowledge base support
"""
import json
import os
import time
import random
from datetime import datetime, timedelta
from flask import Flask, render_template, request, jsonify

# 网络搜索模块（可选）
try:
    from web_search import web_intel_search
    from search_sources import get_search_config as get_src_config, save_search_config as save_src_config
    WEB_SEARCH_AVAILABLE = True
    SEARCH_SOURCES_AVAILABLE = True
except ImportError:
    WEB_SEARCH_AVAILABLE = False
    SEARCH_SOURCES_AVAILABLE = False
    def get_src_config(): return {"has_bing_api": False, "source": "none"}
    def save_src_config(*a): pass
    print("[WARN] web_search.py 未找到，联网搜索功能不可用")

# 划词查询模块（可选）
try:
    from quick_search import quick_search
    QUICK_SEARCH_AVAILABLE = True
except ImportError:
    QUICK_SEARCH_AVAILABLE = False
    print("[WARN] quick_search.py 未找到，划词查询功能不可用")

# LLM 智能提取（可选）
try:
    from llm_client import is_available as llm_is_available, save_config as llm_save_config, get_config as llm_get_config
    LLM_AVAILABLE = llm_is_available()
except ImportError:
    LLM_AVAILABLE = False
    def llm_save_config(*a): pass
    def llm_get_config(): return {"has_key": False, "source": "none"}

app = Flask(__name__)

# ── Knowledge Base Path ──────────────────────────────────────────
KB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge_base")
KB_FILE = os.path.join(KB_DIR, "custom_companies.json")
os.makedirs(KB_DIR, exist_ok=True)


def load_knowledge_base():
    """Load custom knowledge base from disk."""
    if os.path.exists(KB_FILE):
        with open(KB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_knowledge_base(data):
    """Save custom knowledge base to disk."""
    with open(KB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ── Mock Company Database ─────────────────────────────────────────
# In production, replace with real API calls (Crunchbase, LinkedIn, Glassdoor, etc.)

MOCK_DATABASE = {
    "阿里巴巴": {
        "name": "阿里巴巴集团",
        "name_en": "Alibaba Group",
        "industry": "电子商务 / 云计算 / 金融科技",
        "founded": "1999年",
        "headquarters": "杭州",
        "employees": "约24万人",
        "business_overview": "阿里巴巴集团是全球最大的零售电商平台之一，业务涵盖淘宝、天猫、1688、阿里云、菜鸟物流、饿了么、高德地图等。核心电商业务连接数百万商家与数亿消费者，阿里云是中国市场份额第一的云计算服务商，菜鸟网络构建了全球智慧物流体系。集团近年重点布局云计算、AI大模型、全球化电商及本地生活服务。",
        "recent_news": [
            {"date": "2026-05", "event": "阿里云通义千问大模型发布最新版本，多项基准测试超越GPT-4o", "source": "官方发布"},
            {"date": "2026-04", "event": "阿里国际数字商业集团(AIDC)季度营收同比增长32%，Lazada实现盈利", "source": "财报"},
            {"date": "2026-03", "event": "菜鸟网络完成港股上市，募资约120亿港元", "source": "港交所公告"},
            {"date": "2026-01", "event": "蚂蚁集团完成新一轮组织架构调整，推进AI First战略", "source": "内部信"},
        ],
        "funding": "已上市 (NYSE: BABA / HKEX: 9988)，IPO融资250亿美元（2014年，创当时全球纪录）。早期主要投资方包括软银、雅虎。",
        "reputation": {
            "score": 4.2,
            "summary": "行业龙头地位稳固，技术实力强劲，但近年面临拼多多、字节跳动等新锐竞争者挑战。企业文化偏「狼性」，工作强度较大（996文化），但薪酬竞争力强。阿里云在AI时代重获增长动力。员工评价两极化：技术成长空间大、资源丰富，但组织庞大带来的内耗和绩效压力是主要槽点。",
            "pros": ["技术生态丰富", "薪酬具备竞争力", "品牌背书价值高", "内部转岗机会多"],
            "cons": ["工作强度大", "组织庞大内耗多", "绩效压力大(361)", "PUA文化时有反馈"],
        },
        "salaries": {
            "软件工程师": {"junior": "25k-35k", "mid": "35k-55k", "senior": "55k-80k", "staff": "80k-120k"},
            "产品经理": {"junior": "22k-32k", "mid": "32k-50k", "senior": "50k-75k", "staff": "75k-100k"},
            "数据分析师": {"junior": "20k-30k", "mid": "30k-48k", "senior": "48k-70k"},
            "运营": {"junior": "15k-25k", "mid": "25k-40k", "senior": "40k-60k"},
            "算法工程师": {"junior": "30k-45k", "mid": "45k-70k", "senior": "70k-110k", "staff": "110k-150k"},
        },
        "interview_questions": [
            {"q": "请设计一个支持高并发的秒杀系统，如何处理超卖问题？", "category": "系统设计"},
            {"q": "给定一个大规模用户行为日志，如何实时检测异常登录行为？", "category": "算法/数据"},
            {"q": "谈谈你对CAP理论的理解，在电商场景中如何权衡一致性、可用性和分区容错性？", "category": "基础知识"},
            {"q": "你如何推动一个跨BU的复杂项目？请分享一个具体案例。", "category": "项目管理"},
            {"q": "阿里云和AWS相比的差异化优势是什么？你如何看待云计算未来的竞争格局？", "category": "商业理解"},
        ],
    },
    "腾讯": {
        "name": "腾讯控股",
        "name_en": "Tencent Holdings",
        "industry": "社交 / 游戏 / 金融科技 / 企业服务",
        "founded": "1998年",
        "headquarters": "深圳",
        "employees": "约10万人",
        "business_overview": "腾讯是中国最大的互联网公司之一，核心业务包括社交平台（微信、QQ）、游戏（全球最大游戏公司）、金融科技（微信支付、理财通）、企业服务（腾讯云、企业微信、腾讯会议）以及数字内容（腾讯视频、腾讯音乐）。微信生态覆盖超过13亿月活用户，小程序平台年交易额超万亿。近年战略重心转向产业互联网和视频号商业化。",
        "recent_news": [
            {"date": "2026-05", "event": "微信视频号电商GMV同比增长80%，成为腾讯新增长引擎", "source": "财报"},
            {"date": "2026-04", "event": "腾讯混元大模型在SuperCLUE评测中排名国内前三", "source": "官方发布"},
            {"date": "2026-03", "event": "Supercell新游全球上线首月收入突破5亿美元", "source": "SensorTower"},
            {"date": "2026-02", "event": "腾讯云与DeepSeek达成战略合作，共同推进AI基础设施", "source": "官方公告"},
        ],
        "funding": "已上市 (HKEX: 0700)，2004年港股IPO。主要股东包括MIH（南非Naspers/Prosus）。",
        "reputation": {
            "score": 4.3,
            "summary": "员工口碑整体较好，被称为「最像外企的中国互联网公司」。福利优厚（免费三餐、班车、安居计划），工作生活相对平衡。游戏和微信是核心盈利部门，待遇和资源最好。CSIG（云与智慧产业）近年压力较大。技术氛围因部门而异，IEG（互娱）和WXG（微信）技术实力强。",
            "pros": ["福利待遇行业顶尖", "工作生活相对平衡", "微信生态价值巨大", "技术积累深厚"],
            "cons": ["组织架构调整频繁", "部分业务增长放缓", "内部赛马机制消耗资源", "游戏版号政策风险"],
        },
        "salaries": {
            "软件工程师": {"junior": "28k-38k", "mid": "38k-58k", "senior": "58k-85k", "staff": "85k-130k"},
            "产品经理": {"junior": "24k-34k", "mid": "34k-52k", "senior": "52k-80k", "staff": "80k-110k"},
            "游戏策划": {"junior": "18k-28k", "mid": "28k-45k", "senior": "45k-70k"},
            "数据分析师": {"junior": "22k-32k", "mid": "32k-50k", "senior": "50k-75k"},
            "算法工程师": {"junior": "32k-48k", "mid": "48k-75k", "senior": "75k-120k", "staff": "120k-160k"},
        },
        "interview_questions": [
            {"q": "微信朋友圈的信息流如何设计排序算法？需要考虑哪些指标？", "category": "系统设计"},
            {"q": "请实现一个LRU缓存，要求O(1)时间复杂度，并讨论在分布式环境下的扩展。", "category": "算法"},
            {"q": "如何设计一个支持百万并发的实时消息推送系统？", "category": "系统设计"},
            {"q": "谈一谈你对游戏付费系统设计的理解，如何平衡用户体验和商业化？", "category": "产品思维"},
            {"q": "如果让你设计企业微信的AI助手功能，你会如何规划产品路线图？", "category": "产品设计"},
        ],
    },
    "字节跳动": {
        "name": "字节跳动",
        "name_en": "ByteDance",
        "industry": "社交媒体 / 人工智能 / 广告",
        "founded": "2012年",
        "headquarters": "北京",
        "employees": "约15万人",
        "business_overview": "字节跳动是全球最具价值的未上市科技公司之一，旗下产品包括抖音/TikTok、今日头条、飞书、火山引擎等。TikTok全球月活超15亿，是全球最受欢迎的短视频平台。公司以推荐算法为核心竞争力，在AI、大模型领域持续大力投入。飞书在企业协作市场快速增长，火山引擎对外输出云和AI能力。",
        "recent_news": [
            {"date": "2026-05", "event": "TikTok美国电商业务单季GMV突破100亿美元", "source": "The Information"},
            {"date": "2026-04", "event": "字节豆包大模型发布Pro版本，编程能力对标Claude Sonnet", "source": "官方发布"},
            {"date": "2026-03", "event": "飞书宣布AI助手全面集成豆包大模型，企业用户突破500万", "source": "官方发布"},
            {"date": "2026-02", "event": "字节跳动2025年营收突破1500亿美元，同比增长约30%", "source": "彭博社"},
        ],
        "funding": "未上市，估值约3000亿美元（2025年）。主要投资方包括红杉资本、Coatue、General Atlantic、软银等。持续有IPO传闻但尚未确定时间表。",
        "reputation": {
            "score": 4.0,
            "summary": "高速增长的新一代巨头，技术驱动文化鲜明，推荐算法和大模型实力业界公认。薪资在行业内极具竞争力（部分岗位超过阿里腾讯）。但「大小周」和加班文化曾引发争议，现已取消大小周。组织扁平化，年轻员工有较大发挥空间，但管理成熟度不如老牌大厂。存在一定的35岁焦虑和绩效压力。",
            "pros": ["薪资极具竞争力", "技术氛围浓厚", "产品全球化视野", "晋升速度相对快"],
            "cons": ["加班文化仍在", "管理成熟度不足", "业务变动频繁", "绩效淘汰压力大"],
        },
        "salaries": {
            "软件工程师": {"junior": "30k-42k", "mid": "42k-65k", "senior": "65k-100k", "staff": "100k-150k"},
            "产品经理": {"junior": "26k-36k", "mid": "36k-58k", "senior": "58k-90k", "staff": "90k-130k"},
            "算法工程师": {"junior": "35k-50k", "mid": "50k-85k", "senior": "85k-140k", "staff": "140k-200k"},
            "运营": {"junior": "16k-26k", "mid": "26k-42k", "senior": "42k-65k"},
            "数据分析师": {"junior": "24k-35k", "mid": "35k-55k", "senior": "55k-85k"},
        },
        "interview_questions": [
            {"q": "设计一个类似抖音的短视频推荐系统，重点阐述召回和排序策略。", "category": "系统设计"},
            {"q": "给定海量用户搜索日志，如何构建一个实时热榜系统？", "category": "系统设计"},
            {"q": "实现一个线程安全的无锁队列，并分析其在高并发场景下的性能瓶颈。", "category": "算法/工程"},
            {"q": "如果让你负责TikTok电商在东南亚某国的从0到1，你会如何制定策略？", "category": "商业/产品"},
            {"q": "如何看待大模型对推荐系统的颠覆？传统推荐系统还有存在的必要吗？", "category": "技术视野"},
        ],
    },
    "华为": {
        "name": "华为技术有限公司",
        "name_en": "Huawei Technologies",
        "industry": "通信设备 / 智能终端 / 云计算 / 芯片",
        "founded": "1987年",
        "headquarters": "深圳",
        "employees": "约20万人",
        "business_overview": "华为是全球领先的ICT基础设施和智能终端提供商，业务涵盖运营商网络、企业业务、消费者业务（手机、PC、可穿戴）、华为云、数字能源和智能汽车解决方案。华为在5G、光通信、芯片设计（海思）等领域拥有核心技术优势。受美国制裁影响，手机业务一度受挫，但2024年后逐步恢复。华为云在国内市场份额第二，智能汽车解决方案（鸿蒙智行）增长迅猛。",
        "recent_news": [
            {"date": "2026-05", "event": "华为鸿蒙智行累计交付突破100万辆，问界M9持续热销", "source": "官方发布"},
            {"date": "2026-04", "event": "华为发布昇腾910C AI芯片，性能大幅提升，适配主流大模型框架", "source": "官方发布"},
            {"date": "2026-03", "event": "华为云发布盘古大模型5.0，在气象、医药、制造等垂直领域领先", "source": "官方发布"},
            {"date": "2026-01", "event": "华为2025年报：营收重回8000亿元以上，研发投入占比25%", "source": "年报"},
        ],
        "funding": "未上市，为员工持股的民营企业。无外部风险投资。通过内部融资和银行贷款支持研发投入（年研发投入超1600亿元）。",
        "reputation": {
            "score": 4.1,
            "summary": "中国科技行业的标杆企业，技术实力和研发投入无人能及。员工以「华为人」身份为傲，但工作强度极大，「奋斗者协议」文化深入人心。薪资在通信和硬件行业领先，但相比互联网大厂略低（分红机制可弥补）。管理体系成熟，流程规范但有时显得僵化。海外经历对职业发展加成明显。近年受外部环境影响，部分业务线人员优化。",
            "pros": ["技术实力全球领先", "研发投入巨大资源丰富", "员工持股分红可观", "职业履历含金量高"],
            "cons": ["工作强度极大(奋斗者文化)", "流程僵化层级较多", "部分岗位薪资不如互联网", "海外业务政治风险"],
        },
        "salaries": {
            "软件工程师": {"junior": "20k-32k", "mid": "32k-50k", "senior": "50k-75k", "staff": "75k-100k"},
            "硬件工程师": {"junior": "22k-35k", "mid": "35k-55k", "senior": "55k-80k", "staff": "80k-110k"},
            "算法工程师": {"junior": "28k-42k", "mid": "42k-68k", "senior": "68k-100k", "staff": "100k-140k"},
            "产品经理": {"junior": "20k-32k", "mid": "32k-48k", "senior": "48k-70k"},
            "芯片设计": {"junior": "25k-40k", "mid": "40k-65k", "senior": "65k-100k", "staff": "100k-150k"},
        },
        "interview_questions": [
            {"q": "请描述5G网络的端到端架构，并说明网络切片技术的原理和应用场景。", "category": "专业知识"},
            {"q": "设计一个大规模分布式存储系统，要求支持PB级数据和高可靠性。", "category": "系统设计"},
            {"q": "你对华为「以客户为中心，以奋斗者为本」的价值观如何理解？请结合经历谈一谈。", "category": "文化匹配"},
            {"q": "给定一个芯片设计约束（面积/功耗/性能），如何进行架构级别的权衡？", "category": "专业/工程"},
            {"q": "如何看待开源与自主研发的关系？华为在这方面的策略你认同吗？", "category": "技术视野"},
        ],
    },
    "美团": {
        "name": "美团",
        "name_en": "Meituan",
        "industry": "本地生活 / 外卖 / 酒旅",
        "founded": "2010年",
        "headquarters": "北京",
        "employees": "约10万人",
        "business_overview": "美团是中国最大的本地生活服务平台，核心业务包括餐饮外卖（市场份额约65%）、到店消费、酒店旅游、社区团购（美团优选）和出行服务（美团单车、打车）。美团拥有庞大的即时配送网络，日均订单量超过6000万单。近年发力即时零售（美团闪购）和海外业务（KeeTa外卖进入香港、中东等市场）。",
        "recent_news": [
            {"date": "2026-05", "event": "美团Keeta外卖业务拓展至沙特、阿联酋等中东市场，增长迅速", "source": "财报"},
            {"date": "2026-04", "event": "美团无人机配送在深圳、上海累计完成超50万单", "source": "官方发布"},
            {"date": "2026-03", "event": "美团2025年营收同比增长22%，净利润大幅改善", "source": "财报"},
            {"date": "2026-02", "event": "美团闪购（即时零售）日订单峰值突破1500万单", "source": "内部数据"},
        ],
        "funding": "已上市 (HKEX: 3690)，2018年港股IPO。早期投资方包括红杉中国、腾讯、高瓴资本等。",
        "reputation": {
            "score": 3.8,
            "summary": "本地生活领域的绝对王者，业务护城河深厚（即时配送网络+商家生态）。技术实力强，在即时配送调度、LBS搜索等方面有深厚积累。工作强度接近字节水平（早期有大小周），薪资中上水平。组织管理学习了阿里和腾讯的优点。骑手权益和社保问题是长期社会关注焦点。业务受宏观经济波动影响较大。",
            "pros": ["业务护城河深厚", "技术场景丰富有挑战", "即时配送技术全球领先", "内部晋升通道清晰"],
            "cons": ["工作强度大", "部分岗位薪资竞争力一般", "业务受政策影响大", "社会舆论压力(骑手权益)"],
        },
        "salaries": {
            "软件工程师": {"junior": "26k-36k", "mid": "36k-55k", "senior": "55k-80k", "staff": "80k-110k"},
            "产品经理": {"junior": "22k-32k", "mid": "32k-50k", "senior": "50k-75k"},
            "算法工程师": {"junior": "30k-45k", "mid": "45k-70k", "senior": "70k-110k", "staff": "110k-150k"},
            "数据分析师": {"junior": "20k-30k", "mid": "30k-48k", "senior": "48k-70k"},
            "运营": {"junior": "15k-24k", "mid": "24k-38k", "senior": "38k-55k"},
        },
        "interview_questions": [
            {"q": "设计一个外卖配送调度系统，如何在多个约束下实现最优匹配？", "category": "系统设计"},
            {"q": "如何估算北京市一天的外卖订单总量？请展示你的思考过程。", "category": "费米问题"},
            {"q": "给定大量商家和用户位置数据，如何设计一个高性能的LBS搜索服务？", "category": "系统设计"},
            {"q": "如果美团外卖的订单量突然下降20%，你会如何分析原因和制定对策？", "category": "数据分析/产品"},
            {"q": "谈谈你对即时零售（万物到家）未来格局的判断，美团的核心优劣势是什么？", "category": "商业分析"},
        ],
    },
    "拼多多": {
        "name": "拼多多",
        "name_en": "PDD Holdings",
        "industry": "电子商务",
        "founded": "2015年",
        "headquarters": "上海",
        "employees": "约5万人",
        "business_overview": "拼多多是中国发展最快的电商平台之一，以社交裂变和低价策略快速崛起。旗下包括拼多多主站（国内）和Temu（跨境）。Temu在全球近50个国家上线，以「极致性价比」策略席卷欧美市场。拼多多主站在国内超越淘宝成为GMV最大的电商平台。公司以极致的人效比著称，员工数量远少于阿里但产出效率惊人。",
        "recent_news": [
            {"date": "2026-05", "event": "Temu全球月活用户突破5亿，覆盖近50个国家，成为全球最大跨境电商", "source": "App Annie"},
            {"date": "2026-04", "event": "拼多多2025年报：营收同比增长45%，净利润率再创新高", "source": "财报"},
            {"date": "2026-03", "event": "Temu在欧盟面临数据合规调查，公司承诺加强合规投入", "source": "路透社"},
            {"date": "2026-01", "event": "拼多多国内主站GMV超越淘宝，成为中国电商第一", "source": "第三方数据"},
        ],
        "funding": "已上市 (NASDAQ: PDD)，2018年美国IPO。早期投资方包括腾讯、红杉中国、高榕资本、IDG等。",
        "reputation": {
            "score": 3.5,
            "summary": "增长迅猛的新电商巨头，人效比极高。薪资在行业中上水平且有高额加班补偿（加班费按1.5-2倍计算）。但工作强度在互联网公司中属于最高梯队，「11-11-6」文化普遍。管理风格直接甚至有些「粗暴」，强调结果导向。员工反馈：能学到东西、成长快，但极容易burnout。Temu部门出差频繁强度最大。",
            "pros": ["业务增长快机会多", "人效高个人成长快", "薪资+加班费可观", "国际化视野(Temu)"],
            "cons": ["工作强度极高(11-11-6)", "管理风格粗放", "WLB几乎没有", "品牌美誉度待提升"],
        },
        "salaries": {
            "软件工程师": {"junior": "28k-40k", "mid": "40k-60k", "senior": "60k-90k", "staff": "90k-130k"},
            "产品经理": {"junior": "24k-35k", "mid": "35k-55k", "senior": "55k-80k"},
            "算法工程师": {"junior": "32k-48k", "mid": "48k-75k", "senior": "75k-120k"},
            "运营": {"junior": "16k-26k", "mid": "26k-42k", "senior": "42k-65k"},
        },
        "interview_questions": [
            {"q": "设计一个电商优惠券系统，如何防止刷单和薅羊毛？", "category": "系统设计"},
            {"q": "给定亿级商品数据，如何设计高效的多维度筛选和排序功能？", "category": "系统设计"},
            {"q": "Temu进入一个新的国家市场时，供应链和物流体系如何搭建？", "category": "商业/策略"},
            {"q": "如果你是拼多多某个品类的负责人，如何应对抖音电商的竞争？", "category": "产品/策略"},
            {"q": "如何看待「仅退款」政策对商家生态的影响？你的立场是什么？", "category": "商业判断"},
        ],
    },
    "小红书": {
        "name": "小红书",
        "name_en": "Xiaohongshu / RED",
        "industry": "社交电商 / 内容社区",
        "founded": "2013年",
        "headquarters": "上海",
        "employees": "约1.5万人",
        "business_overview": "小红书是中国领先的生活方式内容社区和电商平台，月活用户超3亿。平台以「种草」笔记为核心，覆盖美妆、穿搭、旅行、家居、美食等生活方式领域。用户以年轻女性为主（占比约70%），消费力强。近年重点推进电商闭环（小红书商城+直播带货），商业化进程加速，广告和电商双轮驱动。",
        "recent_news": [
            {"date": "2026-05", "event": "小红书日活用户突破1.5亿，人均使用时长超过90分钟", "source": "官方发布"},
            {"date": "2026-04", "event": "小红书电商GMV同比增长150%，买手直播成为主要增长引擎", "source": "财报"},
            {"date": "2026-03", "event": "小红书完成新一轮融资，估值回升至200亿美元", "source": "彭博社"},
            {"date": "2026-01", "event": "小红书AI搜索「点点」上线，基于社区内容提供消费决策建议", "source": "官方发布"},
        ],
        "funding": "未上市，估值约200亿美元（2026年）。主要投资方包括阿里巴巴、腾讯、淡马锡、红杉中国、金沙江创投等。正在筹备IPO。",
        "reputation": {
            "score": 4.0,
            "summary": "内容社区氛围好，用户粘性极高。公司文化年轻、开放，注重审美和生活品质。工作强度相比拼多多、字节等较为人性化（但也有加班）。薪资在行业中上水平，办公环境和福利好（上海新天地等核心地段）。技术团队近年扩张快，技术挑战和成长空间大（推荐系统、搜索、AI）。商业化进程带来的压力是新挑战。",
            "pros": ["社区氛围好有归属感", "工作生活相对平衡", "办公环境好", "业务增长健康"],
            "cons": ["商业化压力增大", "薪资不如头部大厂", "技术积累相对薄弱", "用户增长面临天花板"],
        },
        "salaries": {
            "软件工程师": {"junior": "25k-36k", "mid": "36k-55k", "senior": "55k-80k"},
            "产品经理": {"junior": "22k-32k", "mid": "32k-50k", "senior": "50k-72k"},
            "算法工程师": {"junior": "28k-42k", "mid": "42k-65k", "senior": "65k-95k"},
            "运营": {"junior": "14k-22k", "mid": "22k-35k", "senior": "35k-55k"},
            "数据分析师": {"junior": "20k-30k", "mid": "30k-48k", "senior": "48k-68k"},
        },
        "interview_questions": [
            {"q": "设计小红书的笔记推荐系统，如何平衡内容质量和用户兴趣？", "category": "系统设计"},
            {"q": "如何识别和打击小红书上的虚假种草和代写笔记？请设计一个检测系统。", "category": "算法/风控"},
            {"q": "如果让你设计小红书的搜索功能，如何理解用户的生活方式类搜索意图？", "category": "产品设计"},
            {"q": "小红书在商业化（广告+电商）过程中如何保持社区氛围？谈谈你的看法。", "category": "产品/策略"},
            {"q": "设计一个支持亿级内容的多模态搜索系统（文本+图片+视频）。", "category": "系统设计"},
        ],
    },
    "百度": {
        "name": "百度",
        "name_en": "Baidu",
        "industry": "搜索引擎 / 人工智能 / 自动驾驶",
        "founded": "2000年",
        "headquarters": "北京",
        "employees": "约4万人",
        "business_overview": "百度是中国最大的搜索引擎公司，近年全力转型AI。核心业务包括百度搜索（移动生态）、百度智能云、Apollo自动驾驶和文心一言大模型。百度在AI领域布局最早、最全面，拥有国内首个全栈自研深度学习平台（飞桨）。Apollo自动驾驶在多个城市运营Robotaxi服务（萝卜快跑）。文心一言用户数过亿，是国产大模型头部产品。",
        "recent_news": [
            {"date": "2026-05", "event": "萝卜快跑在武汉、北京等10城实现全无人商业化运营，累计订单破千万", "source": "官方发布"},
            {"date": "2026-04", "event": "文心一言4.5发布，数学推理和代码能力大幅提升", "source": "官方发布"},
            {"date": "2026-03", "event": "百度智能云营收同比增长30%，AI相关收入占比超过40%", "source": "财报"},
            {"date": "2026-02", "event": "百度搜索全面接入文心大模型，推出AI搜索新模式", "source": "官方发布"},
        ],
        "funding": "已上市 (NASDAQ: BIDU / HKEX: 9888)，2005年美国IPO。",
        "reputation": {
            "score": 3.6,
            "summary": "技术底蕴深厚（尤其在AI/NLP领域），是中国AI人才的黄埔军校。工作节奏相对阿里字节较为正常，但收入在头部互联网公司中偏低。AI赛道布局领先（自动驾驶+大模型），为员工提供了前沿技术机会。搜索业务持续被字节、小红书等侵蚀是主要隐忧。管理和文化相比新锐公司略显传统。",
            "pros": ["AI技术底蕴深厚", "自动驾驶赛道领先", "工作强度相对合理", "技术培训体系完善"],
            "cons": ["核心搜索业务受侵蚀", "薪资竞争力不足", "创新速度和执行偏慢", "过往口碑有历史包袱"],
        },
        "salaries": {
            "软件工程师": {"junior": "22k-32k", "mid": "32k-50k", "senior": "50k-72k", "staff": "72k-100k"},
            "算法工程师": {"junior": "28k-40k", "mid": "40k-65k", "senior": "65k-100k", "staff": "100k-140k"},
            "产品经理": {"junior": "20k-30k", "mid": "30k-48k", "senior": "48k-68k"},
            "自动驾驶工程师": {"junior": "30k-45k", "mid": "45k-70k", "senior": "70k-110k"},
        },
        "interview_questions": [
            {"q": "设计一个网页搜索引擎的核心架构，重点阐述爬虫、索引和排序模块。", "category": "系统设计"},
            {"q": "Transformer模型的核心原理是什么？为什么它在NLP和CV领域都有效？", "category": "AI/算法"},
            {"q": "自动驾驶感知系统中，如何融合摄像头、激光雷达和毫米波雷达的数据？", "category": "专业/工程"},
            {"q": "如果让你负责百度搜索的AI化改造，你会如何平衡传统搜索和AI搜索？", "category": "产品/策略"},
            {"q": "如何看待中国自动驾驶行业的商业化前景？最大的挑战是什么？", "category": "行业理解"},
        ],
    },
    "京东": {
        "name": "京东集团",
        "name_en": "JD.com",
        "industry": "电子商务 / 物流 / 金融科技",
        "founded": "1998年",
        "headquarters": "北京",
        "employees": "约40万人",
        "business_overview": "京东是中国最大的自营电商平台，以正品保障和自有物流（京东物流）为核心竞争力。业务涵盖京东商城、京东物流、京东健康、京东金融（京东科技）和京东工业。京东物流拥有中国最大的仓储网络之一，实现全国90%以上区县「当日达」或「次日达」。近年发力低价策略（百亿补贴）应对拼多多竞争。",
        "recent_news": [
            {"date": "2026-05", "event": "京东618大促首日订单量同比增长35%，百亿补贴带动日用品类爆发", "source": "官方发布"},
            {"date": "2026-04", "event": "京东物流国际业务覆盖全球50+国家，跨境物流时效缩短至3天", "source": "官方发布"},
            {"date": "2026-03", "event": "京东健康大模型「京医千询」上线，辅助诊疗能力获三甲医院认可", "source": "官方发布"},
            {"date": "2026-01", "event": "京东发布言犀大模型2.0，聚焦电商和供应链场景", "source": "官方发布"},
        ],
        "funding": "已上市 (NASDAQ: JD / HKEX: 9618)，2014年美国IPO。腾讯为主要战略股东。",
        "reputation": {
            "score": 3.9,
            "summary": "老牌电商巨头，业务稳健。自建物流是最大壁垒，也是员工好评最多的部分。薪资在行业中上，福利完善（五险一金足额、京东员工内购等）。刘强东个人风格对公司文化影响深远，「兄弟文化」深入人心但也备受争议。近年组织效率提升（末位淘汰），裁员优化时有发生。技术团队稳定但创新氛围不如字节、小红书。",
            "pros": ["业务稳健风险低", "物流体系技术含量高", "福利完善五险一金齐全", "供应链技术有深度"],
            "cons": ["创新氛围不够浓厚", "增长速度放缓", "部分岗位薪资不具优势", "企业文化和领导风格争议"],
        },
        "salaries": {
            "软件工程师": {"junior": "24k-34k", "mid": "34k-52k", "senior": "52k-75k", "staff": "75k-105k"},
            "产品经理": {"junior": "20k-30k", "mid": "30k-48k", "senior": "48k-68k"},
            "算法工程师": {"junior": "28k-42k", "mid": "42k-65k", "senior": "65k-100k"},
            "物流/供应链": {"junior": "15k-24k", "mid": "24k-40k", "senior": "40k-60k"},
            "运营": {"junior": "14k-22k", "mid": "22k-35k", "senior": "35k-52k"},
        },
        "interview_questions": [
            {"q": "设计京东的库存管理系统，如何实现全国仓库的智能调拨和补货？", "category": "系统设计"},
            {"q": "如何设计一个支持高并发的秒杀系统？重点考虑库存扣减和流量控制。", "category": "系统设计"},
            {"q": "京东物流如何在成本和时效之间做平衡？谈谈你的理解。", "category": "业务理解"},
            {"q": "给定用户浏览和购买历史，如何设计个性化商品推荐系统？", "category": "算法/数据"},
            {"q": "你如何看待拼多多的低价策略对京东的影响？京东应如何应对？", "category": "商业分析"},
        ],
    },
    "网易": {
        "name": "网易",
        "name_en": "NetEase",
        "industry": "游戏 / 音乐 / 教育 / 电商",
        "founded": "1997年",
        "headquarters": "广州/杭州",
        "employees": "约3万人",
        "business_overview": "网易是中国老牌互联网公司，业务涵盖游戏（《梦幻西游》《永劫无间》《逆水寒》等）、音乐（网易云音乐）、教育（网易有道）和创新业务（网易严选、网易传媒）。游戏是核心收入来源，占营收70%以上。网易云音乐是中国第二大音乐流媒体平台，以社区氛围和推荐算法著称。有道在AI教育领域持续探索。",
        "recent_news": [
            {"date": "2026-05", "event": "网易《永劫无间》手游上线首月流水突破30亿元", "source": "伽马数据"},
            {"date": "2026-04", "event": "网易云音乐AI DJ功能上线，基于大模型实现个性化音乐推荐和陪伴", "source": "官方发布"},
            {"date": "2026-03", "event": "网易2025年营收突破1100亿元，游戏出海收入占比提升至35%", "source": "财报"},
            {"date": "2026-01", "event": "网易有道推出AI家教「子曰」2.0，覆盖K12全学科", "source": "官方发布"},
        ],
        "funding": "已上市 (NASDAQ: NTES / HKEX: 9999)，2000年美国IPO。",
        "reputation": {
            "score": 4.1,
            "summary": "被称为「互联网养老院」，工作生活平衡在互联网公司中属于最好的一档。食堂质量业界闻名（「猪厂」称号来源）。游戏业务利润丰厚，员工待遇稳定。公司文化务实、低调，不太追逐风口。但这也意味着创新速度慢、晋升空间有限、技术挑战不如头部大厂。适合追求稳定和WLB的人。",
            "pros": ["工作生活平衡极好", "食堂和福利一流", "业务稳定风险低", "公司文化温和务实"],
            "cons": ["晋升慢成长空间有限", "薪资涨幅不大", "技术挑战不足", "部分业务缺乏竞争力"],
        },
        "salaries": {
            "软件工程师": {"junior": "22k-32k", "mid": "32k-48k", "senior": "48k-70k"},
            "游戏开发": {"junior": "20k-30k", "mid": "30k-50k", "senior": "50k-80k"},
            "游戏策划": {"junior": "16k-25k", "mid": "25k-42k", "senior": "42k-65k"},
            "产品经理": {"junior": "20k-30k", "mid": "30k-46k", "senior": "46k-65k"},
            "算法工程师": {"junior": "26k-38k", "mid": "38k-58k", "senior": "58k-85k"},
        },
        "interview_questions": [
            {"q": "设计一个大型MMORPG的服务器架构，如何支持万人同服？", "category": "系统设计"},
            {"q": "网易云音乐的推荐系统和抖音的推荐有什么本质不同？如何设计？", "category": "系统设计/产品"},
            {"q": "你对游戏付费模式（买断制vs免费+内购vs订阅制）有什么看法？", "category": "行业理解"},
            {"q": "设计防沉迷系统，如何在保护未成年人和保障用户体验之间平衡？", "category": "产品设计"},
            {"q": "如果让你做一款面向全球市场的游戏，你会选择什么品类和题材？为什么？", "category": "产品/创意"},
        ],
    },
}

# ── Default data for unknown companies ────────────────────────────
DEFAULT_COMPANY = {
    "name": "{company}",
    "name_en": "",
    "industry": "待补充",
    "founded": "待补充",
    "headquarters": "待补充",
    "employees": "待补充",
    "business_overview": "该公司的详细信息暂未收录。您可以通过「自建资料库」功能添加该公司信息，或联系我们更新数据库。系统支持实时联网搜索获取最新信息（需配置API）。",
    "recent_news": [],
    "funding": "暂无融资信息。建议通过企查查、天眼查、Crunchbase等平台查询最新数据。",
    "reputation": {
        "score": 0,
        "summary": "暂无口碑数据。建议通过脉脉、看准网、Glassdoor等平台了解员工真实评价。",
        "pros": [],
        "cons": [],
    },
    "salaries": {},
    "interview_questions": [],
}

# ── Default interview questions by position ───────────────────────
DEFAULT_QUESTIONS = {
    "软件工程师": [
        {"q": "请介绍你做过的最有技术挑战的项目，详述架构设计和技术选型。", "category": "项目经验"},
        {"q": "常用数据结构和算法在实际工作中如何应用？请举例说明。", "category": "基础知识"},
        {"q": "你对微服务架构的理解是什么？它解决了什么问题又带来了什么挑战？", "category": "架构设计"},
        {"q": "如何处理生产环境中的紧急故障？请描述你的排查思路。", "category": "工程能力"},
        {"q": "你认为AI/大模型对软件工程师的工作方式会带来哪些改变？", "category": "技术视野"},
    ],
    "产品经理": [
        {"q": "请分享一个你从0到1推动的产品，重点说明需求验证和优先级判断。", "category": "项目经验"},
        {"q": "如何判断一个需求的真伪？请用具体案例说明你的方法论。", "category": "产品思维"},
        {"q": "你如何与技术团队沟通一个复杂的产品需求？遇到分歧怎么处理？", "category": "沟通协作"},
        {"q": "如果产品的核心指标突然下降30%，你会怎么分析并制定方案？", "category": "数据分析"},
        {"q": "谈谈你对AI Native产品的理解，哪些领域会被AI彻底重塑？", "category": "行业视野"},
    ],
    "算法工程师": [
        {"q": "请深入讲解Transformer的注意力机制，以及你对它最新变体的理解。", "category": "算法基础"},
        {"q": "大模型训练中遇到过拟合怎么办？有哪些有效的缓解策略？", "category": "模型训练"},
        {"q": "如何评估一个大模型的质量？请设计一个全面的评测方案。", "category": "评估体系"},
        {"q": "在线模型更新时如何保证效果不回退？谈谈你的实践经验。", "category": "工程实践"},
        {"q": "你对AGI的技术路线有什么判断？哪些方向最有可能突破？", "category": "技术视野"},
    ],
    "数据分析师": [
        {"q": "如何设计一个A/B实验来评估新功能的效果？需要注意哪些统计学陷阱？", "category": "方法论"},
        {"q": "给定一个业务指标下降的场景，请描述你的归因分析框架。", "category": "分析能力"},
        {"q": "你如何处理数据倾斜和异常值？请结合实际案例说明。", "category": "技术能力"},
        {"q": "如何向非技术背景的业务方解释一个复杂的数据分析结果？", "category": "沟通表达"},
        {"q": "你认为AI时代数据分析师的核心价值是什么？需要掌握哪些新技能？", "category": "职业发展"},
    ],
    "运营": [
        {"q": "请分享一个你策划并执行的运营活动，核心指标和最终效果如何？", "category": "项目经验"},
        {"q": "如何制定一个产品的用户增长策略？请结合具体场景说明。", "category": "增长策略"},
        {"q": "你如何定义和衡量用户生命周期价值（LTV）？", "category": "数据分析"},
        {"q": "内容运营和活动运营的区别是什么？哪个更有效？", "category": "方法论"},
        {"q": "AI工具如何赋能运营工作？请分享你的使用经验和思考。", "category": "工具/创新"},
    ],
}

# ── Position aliases for flexible matching ────────────────────────
POSITION_ALIASES = {
    "软件工程师": ["软件工程师", "后端开发", "前端开发", "全栈开发", "java开发", "go开发", "python开发", "开发工程师", "程序员", "研发工程师"],
    "算法工程师": ["算法工程师", "算法", "机器学习", "深度学习", "nlp", "cv", "推荐算法", "搜索算法", "广告算法", "大模型"],
    "产品经理": ["产品经理", "产品", "pm", "产品总监", "产品负责人"],
    "数据分析师": ["数据分析师", "数据分析", "数据科学", "bi", "商业分析", "数据工程师"],
    "运营": ["运营", "用户运营", "内容运营", "活动运营", "产品运营", "新媒体运营", "电商运营"],
    "游戏开发": ["游戏开发", "游戏引擎", "unity", "unreal", "ue4", "ue5"],
    "游戏策划": ["游戏策划", "游戏设计", "关卡策划", "数值策划", "系统策划"],
    "硬件工程师": ["硬件工程师", "硬件", "嵌入式", "fpga", "pcb"],
    "芯片设计": ["芯片设计", "ic设计", "数字ic", "模拟ic", "芯片架构"],
    "自动驾驶工程师": ["自动驾驶", "无人驾驶", "感知算法", "规划控制", "slam"],
    "物流/供应链": ["物流", "供应链", "仓储", "配送"],
}


def match_position(user_position):
    """Flexible position matching with alias support."""
    user_pos_lower = user_position.strip().lower()
    for canonical, aliases in POSITION_ALIASES.items():
        for alias in aliases:
            if alias.lower() in user_pos_lower or user_pos_lower in alias.lower():
                return canonical
    return user_position.strip()


def match_company(user_company):
    """Flexible company name matching."""
    user_lower = user_company.strip().lower()
    # Exact match first
    for name in MOCK_DATABASE:
        if user_lower == name.lower():
            return name
    # Fuzzy match - check if user input is part of company name or vice versa
    for name in MOCK_DATABASE:
        name_lower = name.lower()
        if user_lower in name_lower or name_lower in user_lower:
            return name
        # Also check name_en
        en = MOCK_DATABASE[name].get("name_en", "").lower()
        if en and (user_lower in en or en in user_lower):
            return name
    return None


# ── Routes ─────────────────────────────────────────────────────────

@app.route("/")
def index():
    """Serve the main application page."""
    return render_template("index.html")


@app.route("/api/search", methods=["POST"])
def search():
    """
    Main search endpoint.
    Accepts JSON: {"company": "...", "position": "..."}
    Returns comprehensive company + position intelligence.
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "请提供JSON格式的请求数据"}), 400

    company_input = data.get("company", "").strip()
    position_input = data.get("position", "").strip()

    if not company_input:
        return jsonify({"error": "请输入公司名称"}), 400

    # Simulate network delay for realistic UX
    time.sleep(random.uniform(0.3, 0.8))

    # ── 1. Look up company ─────────────────────────────
    company_key = match_company(company_input)
    if company_key:
        company_data = MOCK_DATABASE[company_key].copy()
        source = "database"
    else:
        # Check custom knowledge base
        kb = load_knowledge_base()
        company_key_lower = company_input.lower()
        kb_match = None
        for key in kb:
            if key.lower() == company_key_lower or key.lower() in company_key_lower or company_key_lower in key.lower():
                kb_match = key
                break

        if kb_match:
            company_data = kb[kb_match].copy()
            company_data.setdefault("name", kb_match)
            company_data.setdefault("name_en", "")
            company_data.setdefault("industry", "待补充")
            company_data.setdefault("founded", "待补充")
            company_data.setdefault("headquarters", "待补充")
            company_data.setdefault("employees", "待补充")
            company_data.setdefault("business_overview", "待补充")
            company_data.setdefault("recent_news", [])
            company_data.setdefault("funding", "待补充")
            company_data.setdefault("reputation", {"score": 0, "summary": "待补充", "pros": [], "cons": []})
            company_data.setdefault("salaries", {})
            company_data.setdefault("interview_questions", [])
            source = "knowledge_base"
        else:
            # Return default placeholder
            company_data = {k: (v.replace("{company}", company_input) if isinstance(v, str) else v) for k, v in DEFAULT_COMPANY.items()}
            company_data["name"] = company_input
            source = "fallback"

    # ── 2. Match position ──────────────────────────────
    if position_input:
        matched_position = match_position(position_input)
        salary_info = company_data.get("salaries", {}).get(matched_position)
        if not salary_info:
            # Try fuzzy match in salaries dict
            for pos_key in company_data.get("salaries", {}):
                if matched_position.lower() in pos_key.lower() or pos_key.lower() in matched_position.lower():
                    salary_info = company_data["salaries"][pos_key]
                    matched_position = pos_key
                    break

        # Get interview questions
        questions = company_data.get("interview_questions", [])
        if not questions:
            questions = DEFAULT_QUESTIONS.get(matched_position, DEFAULT_QUESTIONS.get("软件工程师", []))
    else:
        matched_position = None
        salary_info = None
        questions = []

    # ── 3. Build response ──────────────────────────────
    response = {
        "success": True,
        "source": source,
        "query": {
            "company": company_input,
            "position": position_input or "未指定",
            "matched_company": company_data.get("name", company_input),
            "matched_position": matched_position,
        },
        "business_overview": {
            "name": company_data.get("name", company_input),
            "name_en": company_data.get("name_en", ""),
            "industry": company_data.get("industry", "待补充"),
            "founded": company_data.get("founded", "待补充"),
            "headquarters": company_data.get("headquarters", "待补充"),
            "employees": company_data.get("employees", "待补充"),
            "description": company_data.get("business_overview", "暂无业务介绍"),
        },
        "funding_and_news": {
            "funding": company_data.get("funding", "暂无融资信息"),
            "recent_news": company_data.get("recent_news", []),
        },
        "reputation": {
            "score": company_data.get("reputation", {}).get("score", 0),
            "summary": company_data.get("reputation", {}).get("summary", "暂无口碑数据"),
            "pros": company_data.get("reputation", {}).get("pros", []),
            "cons": company_data.get("reputation", {}).get("cons", []),
        },
        "salary": salary_info,
        "interview_questions": questions[:5] if len(questions) >= 5 else questions,
    }

    return jsonify(response)


@app.route("/api/companies", methods=["GET"])
def list_companies():
    """Return list of known companies for autocomplete."""
    search = request.args.get("q", "").strip().lower()
    kb = load_knowledge_base()

    all_companies = []
    for name in MOCK_DATABASE:
        all_companies.append({
            "name": MOCK_DATABASE[name]["name"],
            "name_en": MOCK_DATABASE[name].get("name_en", ""),
            "industry": MOCK_DATABASE[name].get("industry", ""),
            "source": "database",
        })
    for name, data in kb.items():
        all_companies.append({
            "name": data.get("name", name),
            "name_en": data.get("name_en", ""),
            "industry": data.get("industry", ""),
            "source": "knowledge_base",
        })

    if search:
        all_companies = [c for c in all_companies
                         if search in c["name"].lower()
                         or search in c["name_en"].lower()
                         or search in c.get("industry", "").lower()]

    return jsonify(all_companies[:20])


@app.route("/api/knowledge-base", methods=["GET"])
def get_knowledge_base():
    """List all entries in the custom knowledge base."""
    kb = load_knowledge_base()
    result = []
    for name, data in kb.items():
        result.append({
            "name": data.get("name", name),
            "name_en": data.get("name_en", ""),
            "industry": data.get("industry", ""),
            "updated_at": data.get("updated_at", ""),
        })
    return jsonify(result)


@app.route("/api/knowledge-base", methods=["POST"])
def add_knowledge_base():
    """
    Add or update a company in the custom knowledge base.
    Accepts full company data JSON.
    """
    data = request.get_json()
    if not data or "name" not in data:
        return jsonify({"error": "请提供公司名称(name字段)"}), 400

    kb = load_knowledge_base()
    company_name = data["name"].strip()
    data["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")

    kb[company_name] = data
    save_knowledge_base(kb)

    return jsonify({
        "success": True,
        "message": f"已保存 {company_name} 的资料到知识库",
        "company": company_name,
    })


@app.route("/api/knowledge-base", methods=["DELETE"])
def delete_knowledge_base():
    """Delete a company from the custom knowledge base."""
    data = request.get_json()
    if not data or "name" not in data:
        return jsonify({"error": "请提供公司名称"}), 400

    kb = load_knowledge_base()
    name = data["name"].strip()

    if name in kb:
        del kb[name]
        save_knowledge_base(kb)
        return jsonify({"success": True, "message": f"已删除 {name}"})
    else:
        return jsonify({"error": f"未找到 {name}"}), 404


@app.route("/api/health", methods=["GET"])
def health():
    """Health check endpoint."""
    kb = load_knowledge_base()
    return jsonify({
        "status": "ok",
        "database_companies": len(MOCK_DATABASE),
        "knowledge_base_companies": len(kb),
        "web_search": "available" if WEB_SEARCH_AVAILABLE else "unavailable",
        "llm": "available" if LLM_AVAILABLE else "unavailable",
        "timestamp": datetime.now().isoformat(),
    })


@app.route("/api/search/web", methods=["POST"])
def search_web():
    """
    联网搜索端点 — 实时从互联网获取公司+岗位信息。
    接受 JSON: {"company": "...", "position": "..."}
    返回网络搜索结果 + 本地数据库增强。
    """
    if not WEB_SEARCH_AVAILABLE:
        return jsonify({"error": "联网搜索模块未安装，请先配置 web_search.py"}), 503

    data = request.get_json()
    if not data:
        return jsonify({"error": "请提供JSON格式的请求数据"}), 400

    company = data.get("company", "").strip()
    position = data.get("position", "").strip()

    if not company:
        return jsonify({"error": "请输入公司名称"}), 400

    # 先查本地库
    company_key = match_company(company)
    local_data = None
    if company_key:
        local_data = MOCK_DATABASE[company_key]
    else:
        kb = load_knowledge_base()
        for key in kb:
            if key.lower() == company.lower() or company.lower() in key.lower():
                local_data = kb[key]
                break

    # 构建响应
    response = {
        "success": True,
        "source": "web_search",
        "query": {
            "company": company,
            "position": position or "未指定",
            "matched_company": local_data.get("name", company) if local_data else company,
            "matched_position": position,
        },
        "local_data_available": local_data is not None,
    }

    # ── 尝试联网搜索 ──────────────────────────
    try:
        web_result = web_intel_search(company, position)
        response["web_data"] = {
            "from_cache": web_result.get("_from_cache", False),
            "searched_at": web_result.get("_searched_at", ""),
            "wikipedia": web_result.get("wikipedia"),
            "web_overview": web_result.get("web_overview", [])[:5],
            "web_news": web_result.get("web_news", [])[:5],
            "web_reputation": web_result.get("web_reputation", [])[:5],
            "web_salary": web_result.get("web_salary", [])[:5],
            "web_interview": web_result.get("web_interview", [])[:5],
            "sources": web_result.get("sources", [])[:10],
            # LLM 智能提取
            "llm_confidence": web_result.get("llm_confidence", ""),
            "llm_summary": web_result.get("llm_summary", ""),
            "llm_industry": web_result.get("llm_industry", ""),
            "llm_news": web_result.get("llm_news", []),
            "llm_reputation": web_result.get("llm_reputation", {}),
            "llm_salary": web_result.get("llm_salary", ""),
            "llm_interview": web_result.get("llm_interview", []),
        }
    except Exception as e:
        response["web_data"] = {"error": str(e)}
        response["source"] = "local_only"

    # ── 合并本地数据作为增强 ──────────────────
    if local_data:
        response["local_enhancement"] = {
            "business_overview": {
                "name": local_data.get("name", company),
                "industry": local_data.get("industry", ""),
                "description": local_data.get("business_overview", ""),
            },
            "funding": local_data.get("funding", ""),
            "reputation": local_data.get("reputation", {}),
            "salary": local_data.get("salaries", {}).get(position) if position else None,
            "interview_questions": local_data.get("interview_questions", [])[:5],
        }

    return jsonify(response)


@app.route("/api/quick-search", methods=["POST"])
def quick_search_api():
    """
    划词查询端点 — 输入选中文本，返回结构化公司摘要。
    接受 JSON: {"text": "公司名称"}
    返回第一行是 JSON 置信度，后续是结构化文本。
    """
    if not QUICK_SEARCH_AVAILABLE:
        return jsonify({"error": "划词查询模块未安装"}), 503

    data = request.get_json()
    if not data:
        return jsonify({"error": "请提供JSON格式的请求数据"}), 400

    selected_text = data.get("text", "").strip()
    if not selected_text or len(selected_text) < 2:
        return jsonify({"error": "请选择至少2个字符的文本"}), 400

    try:
        result = quick_search(selected_text)
    except Exception as e:
        return jsonify({"error": f"查询失败: {str(e)}"}), 500

    # 输出格式：第一行 JSON 置信度，后续是结构化文本
    lines = []
    # 第一行：置信度
    lines.append(json.dumps({"confidence": result.get("confidence", "none")}, ensure_ascii=False))

    if result["relevant"]:
        # 正常公司信息
        lines.append("")
        lines.append(f"【公司简介】{result['summary']}")
        lines.append(f"【主营业务/行业】{result['industry']}")

        if result["recent_news"]:
            lines.append("【近期动态】")
            for i, n in enumerate(result["recent_news"], 1):
                lines.append(f"  {i}. {n}")

        rep = result["reputation"]
        pos_str = "、".join(rep["positive"][:5]) if rep["positive"] else "无数据"
        neg_str = "、".join(rep["negative"][:5]) if rep["negative"] else "无数据"
        lines.append(f"【口碑关键词】正面：{pos_str} | 负面：{neg_str} | 整体倾向：{rep['sentiment']}")

        if result["interview_questions"]:
            lines.append("【常见面试问题（从搜索片段提取）】")
            for i, q in enumerate(result["interview_questions"], 1):
                lines.append(f"  {i}. {q}")
    else:
        # 无结果
        lines.append("")
        lines.append(result["summary"])
        lines.append(result["note"])

    if result["sources"]:
        lines.append("")
        lines.append("【信息来源】")
        for i, s in enumerate(result["sources"][:3], 1):
            lines.append(f"  {i}. {s['title']} ({s['url']})")

    plain_output = "\n".join(lines)

    return jsonify({
        "success": True,
        "confidence": result.get("confidence", "none"),
        "relevant": result["relevant"],
        "plain_text": plain_output,
        "structured": result,
    })


@app.route("/api/config/search", methods=["GET"])
def get_search_config():
    """获取搜索源配置"""
    return jsonify(get_src_config())


@app.route("/api/config/search", methods=["POST"])
def set_search_config():
    """保存搜索源配置（Bing API Key）"""
    data = request.get_json()
    if not data:
        return jsonify({"error": "请提供配置数据"}), 400
    bing_key = data.get("bing_api_key", "").strip()
    if bing_key:
        save_src_config(bing_key)
        return jsonify({"success": True, "message": "Bing API Key 已保存"})
    return jsonify({"error": "请提供 Bing API Key"}), 400


@app.route("/api/config/llm", methods=["GET"])
def get_llm_config():
    """获取 LLM 配置（隐藏完整 Key）"""
    return jsonify(llm_get_config())


@app.route("/api/config/llm", methods=["POST"])
def set_llm_config():
    """保存 LLM 配置"""
    data = request.get_json()
    if not data:
        return jsonify({"error": "请提供配置数据"}), 400
    api_key = data.get("api_key", "").strip()
    api_base = data.get("api_base", "").strip()
    model = data.get("model", "").strip()
    if not api_key:
        return jsonify({"error": "API Key 不能为空"}), 400
    llm_save_config(api_key, api_base, model)
    # 刷新可用状态
    global LLM_AVAILABLE
    LLM_AVAILABLE = llm_is_available()
    return jsonify({"success": True, "message": "配置已保存，正在验证...", "available": LLM_AVAILABLE})


if __name__ == "__main__":
    print("=" * 60)
    print("  公司+岗位智能查询系统")
    print("  Company & Position Intelligence Tool")
    print("=" * 60)
    print(f"  内置公司数据: {len(MOCK_DATABASE)} 家")
    kb = load_knowledge_base()
    print(f"  自建资料库: {len(kb)} 条")
    print(f"  联网搜索: {'可用' if WEB_SEARCH_AVAILABLE else '未配置'}")
    print(f"  划词查询: {'可用' if QUICK_SEARCH_AVAILABLE else '未配置'}")
    print(f"  LLM: {'已配置' if LLM_AVAILABLE else '未配置'}")
    print(f"  访问地址: http://127.0.0.1:5000")
    print("=" * 60)
    app.run(debug=True, host="0.0.0.0", port=5000)
