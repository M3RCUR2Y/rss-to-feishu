# RSS to Feishu Bitable

定时抓取 RSS 订阅源，用 LLM 生成摘要并自动写入飞书多维表格。

## 工作流程

```
RSS 源 → 解析条目 → 飞书去重(已有URL跳过)
         → LLM 摘要(标题+内容→摘要+标签)
         → 写入飞书 Inbox 表
```

- 每日自动运行（GitHub Actions）
- 支持手动触发
- 自动去重：已入库的 URL 不会重复写入
- LLM 自动摘要和分类打标

## 快速开始

### 1. 飞书准备

1. 在 [飞书开放平台](https://open.feishu.cn/app) 创建企业自建应用
2. 开启 **多维表格** 权限（`bitable:record:read`, `bitable:record:write`）
3. 发布应用
4. 在飞书中创建一个多维表格，建立以下字段：

| 字段名 | 字段类型 | 说明 |
|--------|----------|------|
| 标题 | 文本 | 文章标题 |
| 来源 | 文本 | RSS 源名称 |
| URL | 文本 | 原文链接 |
| 日期 | 日期时间 | 发布时间 |
| 标签 | 文本 | LLM 自动分类 |
| 状态 | 文本 | 未读/已读 |
| 内容摘要 | 文本 | LLM 生成的摘要 |

5. 获取多维表格的 URL，格式如 `https://xxx.feishu.cn/base/{BASE_TOKEN}`，`BASE_TOKEN` 即为 `LARK_BASE_TOKEN`
6. 表格 ID 可在多维表格 URL 或表格属性中查看

### 2. 本地运行

```bash
# 安装依赖
pip install -r requirements.txt

# 配置环境变量（复制并编辑 .env.example）
cp .env.example .env
# 编辑 .env 填入你的凭证

# 测试飞书连接
python scripts/test_lark_connection.py

# 运行抓取
python scripts/rss_fetch.py
```

### 3. GitHub Actions 配置

1. 将仓库推送到 GitHub
2. 在仓库 Settings → Secrets and variables → Actions 中添加以下 Secrets：

| Secret | 说明 |
|--------|------|
| `LARK_APP_ID` | 飞书应用 App ID |
| `LARK_APP_SECRET` | 飞书应用 App Secret |
| `LARK_BASE_TOKEN` | 飞书多维表格 Base Token |
| `LARK_INBOX_TABLE` | 飞书多维表格 ID |
| `LLM_API_KEY` | LLM API Key（可选，不配置则跳过摘要） |
| `LLM_BASE_URL` | LLM API 地址（可选，默认 DeepSeek） |
| `LLM_MODEL` | 模型名称（可选，默认 `deepseek-chat`） |

3. Workflow 默认 UTC 0:00（北京时间 8:00）执行，也可在 Actions 页面手动触发

## 配置文件说明

| 文件 | 说明 |
|------|------|
| `config/urls.txt` | RSS 订阅源列表（每行一个 URL，`#` 开头为注释） |
| `config/mapping.json` | 飞书表格字段映射（保持与表格字段名一致） |
| `.env.example` | 环境变量模板（本地开发用） |

## 修改 RSS 源

编辑 `config/urls.txt` 即可，支持按分类注释分组：

```
## AI 资讯
https://example.com/rss

## 技术博客
https://blog.example.com/feed
```

## 自定义 LLM

脚本默认使用 DeepSeek，通过环境变量可切换任意兼容 OpenAI API 的模型：

```bash
# OpenAI
LLM_API_KEY=sk-xxx
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini

# DeepSeek（默认）
LLM_API_KEY=sk-xxx
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-chat
```

不配置 `LLM_API_KEY` 时，脚本会跳过摘要生成，直接截取原文前 200 字作为内容。

## 项目结构

```
rss-to-feishu/
├── scripts/
│   ├── rss_fetch.py           # 主脚本
│   └── test_lark_connection.py # 连接测试
├── .github/workflows/
│   └── daily_news.yml         # GitHub Actions 定时任务
├── config/
│   ├── mapping.json           # 飞书表字段映射
│   └── urls.txt               # RSS 源列表
├── .env.example               # 环境变量模板
├── requirements.txt
└── README.md
```

## License

MIT
