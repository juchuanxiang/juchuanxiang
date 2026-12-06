# 数据库文档（LLM 应用）

作者：鞠传祥　学号：24002120603
数据库：MySQL 8.0，库名 `jcx_llm`，字符集 `utf8mb4`。
建表脚本：[../db/jcx_llm_schema.sql](../db/jcx_llm_schema.sql)

## 一、实体关系

```
jcx_sessions 1 ──< jcx_messages
jcx_sessions 1 ──< jcx_analyses
```

## 二、表结构

### 1. jcx_sessions 会话表

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INT PK AI | 主键 |
| title | VARCHAR(100) | 会话标题 |
| created_at | DATETIME | 创建时间 |
| updated_at | DATETIME | 最后活跃时间（ON UPDATE） |

### 2. jcx_messages 消息表

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INT PK AI | 主键 |
| session_id | INT FK | 所属会话，级联删除 |
| role | ENUM('user','assistant') | 角色 |
| content | MEDIUMTEXT | 消息正文（assistant 存模型原始输出） |
| created_at | DATETIME | 时间 |

### 3. jcx_analyses 分析结果表

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INT PK AI | 主键 |
| session_id | INT FK | 所属会话，级联删除 |
| hotel_name | VARCHAR(100) | 酒店名称 |
| review_text | TEXT | 原始评论 |
| sentiment | ENUM('positive','neutral','negative') | 情感极性 |
| confidence | DECIMAL(4,2) | 置信度 0~1 |
| aspects | JSON | 评论维度数组 |
| entities | JSON | 实体数组（name / type） |
| summary | VARCHAR(300) | 一句话摘要 |
| need_review | TINYINT | 是否建议人工复核 |
| prompt_variant | VARCHAR(20) | 使用的提示词版本 |
| prompt_tokens | INT | 输入 Token |
| completion_tokens | INT | 输出 Token |
| created_at | DATETIME | 分析时间 |

## 三、测试数据

| 表 | 数量 | 说明 |
| --- | --- | --- |
| jcx_sessions | 3 | 酒店评论分析、周末反馈、亲子体验 |
| jcx_messages | 10 | 用户评论与模型 JSON 回复交替 |
| jcx_analyses | 6 | 覆盖正向/中性/负向、标准/精简提示词、人工复核标记 |

## 四、重建方式

```bash
mysql -uroot -p < db/jcx_llm_schema.sql
```

脚本按“建库 → 建表 → 测试数据”执行，可重复运行。
