"""测试飞书 API 连接和写权限（不涉及 RSS 抓取）"""

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

import requests

# 飞书配置（仅从环境变量读取）
LARK_APP_ID = os.environ.get("LARK_APP_ID")
LARK_APP_SECRET = os.environ.get("LARK_APP_SECRET")
LARK_BASE_TOKEN = os.environ.get("LARK_BASE_TOKEN")
LARK_INBOX_TABLE = os.environ.get("LARK_INBOX_TABLE")
LARK_API_BASE = "https://open.feishu.cn/open-apis"

# 字段映射（需与 config/mapping.json 保持一致）
FIELD_MAP = {
    "title": "标题",
    "source": "来源",
    "url": "URL",
    "date": "日期",
    "tags": "标签",
    "status": "状态",
    "content": "内容摘要",
}


def get_lark_access_token():
    """获取飞书 bot access_token"""
    if not LARK_APP_ID or not LARK_APP_SECRET:
        print("错误: 未配置 LARK_APP_ID 或 LARK_APP_SECRET")
        return None

    url = f"{LARK_API_BASE}/auth/v3/tenant_access_token/internal"
    data = {"app_id": LARK_APP_ID, "app_secret": LARK_APP_SECRET}

    resp = requests.post(url, json=data, timeout=10)
    result = resp.json()
    if result.get("code") == 0:
        print("[OK] 获取 token 成功")
        return result.get("tenant_access_token")
    else:
        print(f"[FAIL] 获取 token 失败: {result.get('msg')}")
        return None


def test_write():
    """测试写入一条记录到飞书 Inbox"""
    token = get_lark_access_token()
    if not token:
        return False

    timestamp_suffix = str(int(datetime.now().timestamp()))
    test_data = {
        FIELD_MAP["title"]: "测试写入 - 连接验证",
        FIELD_MAP["source"]: "测试脚本",
        FIELD_MAP["url"]: f"https://example.com/test/{timestamp_suffix}",
        FIELD_MAP["date"]: int(datetime.now(timezone.utc).timestamp() * 1000),
        FIELD_MAP["tags"]: "测试",
        FIELD_MAP["status"]: "未读",
        FIELD_MAP["content"]: "这是一条测试记录，用于验证飞书 API 写入功能。",
    }

    url = f"{LARK_API_BASE}/bitable/v1/apps/{LARK_BASE_TOKEN}/tables/{LARK_INBOX_TABLE}/records"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    resp = requests.post(url, headers=headers, json={"fields": test_data}, timeout=30)
    result = resp.json()

    if result.get("code") == 0:
        record_id = result["record"]["record_id"]
        print(f"[OK] 写入成功! record_id: {record_id}")
        return True
    else:
        print(f"[FAIL] 写入失败: {result.get('msg')}")
        return False


if __name__ == "__main__":
    print("=" * 40)
    print("飞书连接测试")
    print("=" * 40)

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
        print(f"错误: 缺少环境变量: {', '.join(missing)}")
        print("请先配置 .env 文件或在环境中设置这些变量")
        sys.exit(1)

    success = test_write()
    sys.exit(0 if success else 1)
