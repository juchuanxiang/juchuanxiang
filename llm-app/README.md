# 酒店评论洞察 · LLM 应用设计

鞠传祥　24002120603　高级网页设计 I

基于 LLM API 的酒店评论结构化分析应用（Harness Engineering 方向）：
把一条自然语言评论稳定转换为主观情感、置信度、评论维度、实体与摘要，并落库形成可查询的分析记录。

## 一、环境要求

- Node.js 24+
- MySQL 8.0
- 可访问互联网（调用大模型 API）

## 二、启动步骤

```bash
# 1. 建库并写入测试数据
mysql -uroot -p < db/jcx_llm_schema.sql

# 2. 安装依赖
npm install

# 3. 配置密钥：编辑 backend/.env
#    DB_HOST / DB_USER / DB_PASSWORD / DB_NAME
#    LLM_BASE_URL / LLM_API_KEY / LLM_MODEL

# 4. 启动
npm start
```

访问 <http://127.0.0.1:8603/>，页面由 Express 静态托管。

## 三、功能清单

| 模块 | 说明 |
| --- | --- |
| 首页 | 项目介绍、输出结构示例、实时统计（分析数 / 正向占比 / Token） |
| 在线分析 | 选择酒店与会话，输入评论，切换「标准 / 精简」提示词，输出结构化结果 |
| 历史会话 | 会话列表、消息记录、分析记录，支持新建、重命名、删除 |
| 控制台 | 页面与服务端同步打印发送给大模型的请求、接收到的响应 |

## 四、AI 选型说明

- 选题：**Harness Engineering（结构化输出）**，与三级项目的酒店业务直接关联。
- 三级项目已具备基础 AI 客服，因此本项目不再重复聊天功能，转而补齐：
  **Node.js + Express 中间层、JSON 结构约束、少样本提示词、字段校验、失败重试与兜底、会话与分析持久化。**

## 五、输出结构

```json
{
  "sentiment": "positive",
  "confidence": 0.88,
  "aspects": ["卫生", "景观", "早餐"],
  "entities": [{ "name": "湖畔云居·西湖店", "type": "hotel" }],
  "summary": "卫生与服务出色，停车位难找。",
  "need_review": false
}
```

后端流程：调用模型 → 去除代码块 → `JSON.parse` → 字段与类型校验 → 失败自动重试一次 → 仍失败返回兜底结果并标记人工复核。

## 六、目录结构

```
llm-app/
├── package.json
├── .gitignore
├── AGENTS.md
├── README.md
├── jcx_prompt.md
├── db/jcx_llm_schema.sql
├── backend/
│   ├── server.js          # Express 入口、CORS、静态托管、统一响应
│   ├── db.js              # MySQL 连接池
│   ├── llm.js             # 提示词、模型调用、JSON 校验
│   ├── routes/ai.js       # 会话、分析、统计接口
│   ├── .env               # 本地配置（不提交）
│   ├── jcx_interface.md
│   └── jcx_database.md
└── frontend/
    ├── index.html
    ├── analyze.html
    ├── history.html
    ├── css/jcx_llm.css
    └── js/jcx_common.js
```

## 七、说明

- 端口 8603；所有接口均返回 `{ code, msg, data }`。
- 提示词分布在 `backend/llm.js`，可通过页面切换版本对比输出差异。
- 数据库脚本可重复执行（会先删除同名库）。
