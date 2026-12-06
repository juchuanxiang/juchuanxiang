# 接口文档（LLM 应用）

作者：鞠传祥　学号：24002120603
服务地址：http://127.0.0.1:8603　统一响应：`{ code, msg, data }`，`code = 0` 表示成功。

## 1. 会话管理

### GET /api/sessions
返回全部会话，含消息数与分析数。

```json
{ "code": 0, "msg": "ok", "data": [
  { "id": 1, "title": "酒店评论分析 · 12-03", "message_count": 4,
    "analysis_count": 2, "created_at": "2026-12-03 09:20:00", "updated_at": "2026-12-03 09:46:00" }
] }
```

### POST /api/sessions
请求：`{ "title": "周末反馈" }`；返回新建会话 id 与标题。

### PUT /api/sessions/:id
请求：`{ "title": "新名称" }`；用于重命名。

### DELETE /api/sessions/:id
删除会话，级联删除消息与分析记录。

### GET /api/sessions/:id/messages
返回该会话消息列表（role 为 user / assistant）。

## 2. 评论分析

### POST /api/ai/analyze

请求体：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| sessionId | number | 否 | 会话 id，传 0 或不传则自动新建 |
| hotelName | string | 是 | 酒店名称 |
| review | string | 是 | 评论正文，4~2000 字 |
| variant | string | 否 | standard（含少样本）或 concise（精简） |

响应示例：

```json
{
  "code": 0,
  "msg": "分析完成",
  "data": {
    "id": 7,
    "sessionId": 1,
    "hotelName": "湖畔云居·西湖店",
    "review": "房间很干净，湖景漂亮，就是停车位有点难找。",
    "analysis": {
      "sentiment": "positive",
      "confidence": 0.88,
      "aspects": ["卫生", "景观", "停车"],
      "entities": [{ "name": "湖畔云居·西湖店", "type": "hotel" }],
      "summary": "卫生与景观获好评，停车不便。",
      "need_review": false
    },
    "raw": "{\"sentiment\":\"positive\",...}",
    "validation": { "passed": true, "errors": [], "retries": 0 },
    "usage": { "prompt_tokens": 486, "completion_tokens": 80, "total_tokens": 566 },
    "request": { "model": "deepseek-ai/DeepSeek-V4-Flash", "variant": "standard", "messages": [] }
  }
}
```

错误码：

| code | 说明 |
| --- | --- |
| 4002 | 评论少于 4 字 |
| 4003 | 评论超过 2000 字 |
| 4004 | 会话不存在 |
| 5001 | 服务器或模型调用异常 |

## 3. 分析记录与统计

### GET /api/analyses?sessionId=&limit=
按会话或全局返回最近分析记录（默认 10 条）。

### GET /api/stats
返回分析总数、Token 累计与情感分布。

```json
{ "code": 0, "msg": "ok", "data": { "total": 7, "promptTokens": 3384,
  "completionTokens": 549, "distribution": [
    { "sentiment": "positive", "value": 4 }, { "sentiment": "negative", "value": 2 } ] } }
```

## 4. curl 示例

```bash
curl -X POST http://127.0.0.1:8603/api/ai/analyze \
  -H "Content-Type: application/json" \
  -d '{"hotelName":"山语温泉·莫干山","review":"温泉很棒，山里安静，值得再来。","variant":"standard"}'
```
