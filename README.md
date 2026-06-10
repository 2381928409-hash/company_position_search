# Company Intel — 公司+岗位智能查询

输入公司名称 + 目标岗位，一键获取：业务速览、融资动态、口碑摘要、薪资范围、常见面试题。

## 快速启动

```bash
pip install -r requirements.txt
python run.py
```

浏览器打开 http://127.0.0.1:5000

## 功能

| 功能 | 说明 |
|------|------|
| 🔍 本地数据库 | 内置 10 家头部科技公司数据，毫秒响应 |
| 🌐 联网搜索 | 360搜索 / 搜狗 / Bing，打开开关即可实时查询 |
| 🧠 LLM 智能提取 | 搜索结果自动经由 DeepSeek 提炼结构化信息 |
| 📝 划词书签 | 拖拽书签到浏览器，任意网页选中公司名一键查询 |
| 📚 自建资料库 | UI 界面增删改查，数据本地持久化 |
| ⚙️ 可配置 | 页面内配置 DeepSeek / Bing API Key |

## 配置 LLM（可选，推荐）

页面右上角 ⚙️ → 设置 → 填入 DeepSeek API Key：[platform.deepseek.com/api_keys](https://platform.deepseek.com/api_keys)

不配置也能用，配置后搜索结果准确度大幅提升。

## 项目结构

```
├── app.py              # Flask 后端
├── web_search.py       # 联网搜索
├── quick_search.py     # 划词查询
├── search_sources.py   # 搜索源（360/搜狗/Bing/DDG）
├── llm_client.py       # LLM 智能提取
├── run.py              # 启动器
├── templates/          # 前端页面
├── static/             # CSS + JS
└── knowledge_base/     # 用户数据（已 gitignore）
```
