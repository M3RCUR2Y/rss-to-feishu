"""RSS 抓取脚本：读取源 → 解析 → 飞书去重 → LLM 摘要 → 写入多维表格"""

import json
import os
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import feedparser
import requests

# LLM 客户端（默认 DeepSeek，可替换为 OpenAI/Claude 等兼容接口）
try:
    from openai import OpenAI
    llm_client = OpenAI(
        api_key=os.environ.get("LLM_API_KEY", ""),
        base_url=os.environ.get("LLM_BASE_URL", "https://api.deepseek.com"),
    )
except ImportError:
    llm_client = None

# stdout 编码兼容 Windows GBK
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"

# 飞书配置（仅从环境变量读取，不硬编码）
LARK_APP_ID = os.environ.get("LARK_APP_ID", "")
LARK_APP_SECRET = os.environ.get("LARK_APP_SECRET", "")
LARK_BASE_TOKEN = os.environ.get("LARK_BASE_TOKEN", "")
LARK_INBOX_TABLE = os.environ.get("LARK_INBOX_TABLE", "")

# 字段映射（从 config/mapping.json 读取表结构，不包含 secrets）
MAPPING = json.loads((CONFIG_DIR / "mapping.json").read_text(encoding="utf-8"))
FIELD_MAP = MAPPING["inbox"]["fields"]

LARK_API_BASE = "https://open.feishu.cn/open-apis"


def get_lark_access_token() -> str | None:
    """获取飞书 bot access_token"""
    if not LARK_APP_ID or not LARK_APP_SECRET:
        print("  错误: 未配置 LARK_APP_ID 或 LARK_APP_SECRET")
        return None

    url = f"{LARK_API_BASE}/auth/v3/tenant_access_token/internal"
    data = {"app_id": LARK_APP_ID, "app_secret": LARK_APP_SECRET}

    try:
        resp = requests.post(url, json=data, timeout=10)
        resp.raise_for_status()
        result = resp.json()
        if result.get("code") == 0:
            return result.get("tenant_access_token")
        else:
            print(f"  获取 token 失败: {result.get('msg')}")
            return None
    except Exception as e:
        print(f"  获取 token 异常: {e}")
        return None


def call_lark_api(token: str, endpoint: str, method: str = "GET", data: dict = None) -> dict | None:
    """调用飞书 API"""
    url = f"{LARK_API_BASE}/{endpoint}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    try:
        if method == "POST":
            resp = requests.post(url, headers=headers, json=data, timeout=30)
        else:
            resp = requests.get(url, headers=headers, timeout=30)
        resp.raise_for_status()
        result = resp.json()
        if result.get("code") == 0:
            return result.get("data")
        else:
            print(f"  API 调用失败 ({endpoint}): {result.get('msg')}")
            return None
    except Exception as e:
        print(f"  API 调用异常: {e}")
        return None


def load_rss_urls() -> list[str]:
    """读取 config/urls.txt，跳过注释和空行"""
    lines = (CONFIG_DIR / "urls.txt").read_text(encoding="utf-8").splitlines()
    return [l.strip() for l in lines if l.strip() and not l.strip().startswith("#")]


def fetch_entries(url: str, hours: int = 24) -> list[dict]:
    """解析单个 RSS 源，返回最近 hours 小时内的条目"""
    feed = feedparser.parse(url)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    entries = []

    for entry in feed.entries:
        published = entry.get("published_parsed") or entry.get("updated_parsed")
        if published:
            pub_dt = datetime(*published[:6], tzinfo=timezone.utc)
            if pub_dt < cutoff:
                continue
        else:
            pub_dt = datetime.now(timezone.utc)

        timestamp_ms = int(pub_dt.timestamp() * 1000)

        entries.append({
            "title": entry.get("title", ""),
            "url": entry.get("link", ""),
            "source": feed.feed.get("title", url),
            "date": timestamp_ms,
            "content": entry.get("summary", "") or entry.get("description", ""),
        })

    print(f"  [{feed.feed.get('title', url)}] 获取到 {len(entries)} 条新条目")
    return entries


def get_existing_urls() -> set[str]:
    """从飞书 Inbox 表获取已存在的所有 URL 用于去重"""
    token = get_lark_access_token()
    if not token:
        print("  警告: 无法获取飞书 token，跳过去重检查")
        return set()

    urls = set()
    page_token = None
    page_size = 100

    while True:
        params = {"page_size": page_size}
        if page_token:
            params["page_token"] = page_token

        query_url = f"bitable/v1/apps/{LARK_BASE_TOKEN}/tables/{LARK_INBOX_TABLE}/records"
        query_url += "?" + "&".join(f"{k}={v}" for k, v in params.items())

        data = call_lark_api(token, query_url)
        if not data:
            break

        records = data.get("items", [])
        for record in records:
            fields_dict = record.get("fields", {})
            url_value = fields_dict.get(FIELD_MAP["url"])
            if url_value and isinstance(url_value, str):
                urls.add(url_value)

        if not data.get("has_more"):
            break
        page_token = data.get("page_token")

    print(f"  飞书已有 {len(urls)} 条记录")
    return urls


def summarize(title: str, content: str) -> dict:
    """调用 LLM 生成摘要和标签"""
    if not llm_client or not os.environ.get("LLM_API_KEY"):
        return {"summary": content[:200], "tags": "未分类"}

    prompt = f"""请根据以下文章标题和内容，完成两件事：
1. 生成 100-150 字的中文摘要，概括"讲了什么"和"为什么重要"
2. 从以下标签中选择 1-2 个最合适的：资讯、技术、产品、工具、AI、开源

标题：{title}
内容：{content[:2000]}

请严格按以下 JSON 格式输出，不要输出其他内容：
{{"summary": "摘要内容", "tags": "标签1, 标签2"}}"""

    try:
        resp = llm_client.chat.completions.create(
            model=os.environ.get("LLM_MODEL", "deepseek-chat"),
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=300,
        )
        text = resp.choices[0].message.content.strip()
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        return json.loads(text)
    except Exception as e:
        print(f"  LLM 摘要生成失败: {e}")
        return {"summary": content[:200], "tags": "未分类"}


def push_to_inbox(entry: dict, summary_data: dict) -> bool:
    """写入飞书 Inbox 表"""
    token = get_lark_access_token()
    if not token:
        print("  警告: 无法获取飞书 token")
        return False

    record_fields = {
        FIELD_MAP["title"]: entry["title"],
        FIELD_MAP["source"]: entry["source"],
        FIELD_MAP["url"]: entry["url"],
        FIELD_MAP["date"]: entry["date"],
        FIELD_MAP["tags"]: summary_data.get("tags", "未分类"),
        FIELD_MAP["status"]: "未读",
        FIELD_MAP["content"]: summary_data.get("summary", ""),
    }

    data = call_lark_api(
        token,
        f"bitable/v1/apps/{LARK_BASE_TOKEN}/tables/{LARK_INBOX_TABLE}/records",
        method="POST",
        data={"fields": record_fields}
    )

    if data and data.get("record"):
        print(f"  [OK] 已写入飞书 (record_id: {data['record'].get('record_id')})")
        return True
    else:
        print(f"  [FAIL] 写入失败")
        return False


def main():
    print(f"=== RSS 抓取开始 [{datetime.now().strftime('%Y-%m-%d %H:%M')}] ===\n")

    # 校验必要配置
    missing = []
    if not LARK_APP_ID:
        missing.append("LARK_APP_ID")
    if not LARK_APP_SECRET:
        missing.append("LARK_APP_SECRET")
    if not LARK_BASE_TOKEN:
        missing.append("LARK_BASE_TOKEN")
    if not LARK_INBOX_TABLE:
        missing.append("LARK_INBOX_TABLE")
    if missing:
        print(f"错误: 缺少必要环境变量: {', '.join(missing)}")
        sys.exit(1)

    urls = load_rss_urls()
    print(f"RSS 源数量: {len(urls)}")

    existing_urls = get_existing_urls()

    total_new = 0
    total_skip = 0

    for rss_url in urls:
        print(f"\n处理: {rss_url}")
        entries = fetch_entries(rss_url)

        for entry in entries:
            if entry["url"] in existing_urls:
                total_skip += 1
                continue

            print(f"  新文章: {entry['title'][:50]}...")
            summary_data = summarize(entry["title"], entry["content"])

            if push_to_inbox(entry, summary_data):
                existing_urls.add(entry["url"])
                total_new += 1
            else:
                print(f"  [FAIL] 写入失败")

    print(f"\n=== 完成：新增 {total_new} 条，跳过 {total_skip} 条重复 ===")


if __name__ == "__main__":
    main()
