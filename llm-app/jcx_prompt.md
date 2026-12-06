# 提示词记录

作者：鞠传祥　学号：24002120603
记录格式：时间 | 提示词全文 | 模型 | 输出结果

---

## 2026-12-03 21:06:39 | DeepSeek-V4.1-Flash

**提示词**：
> 分析这个指导书，在本文件夹根目录下新建一个这个项目的文件夹，我们这个项目的内容与三级项目相关联，如果三级项目有这个内容就不用生成，没有就生生成

**附件**：LLM应用设计-实验指导书.docx

**输出结果**：新建 `llm-app` 项目，选题 Harness Engineering（酒店评论结构化分析），补齐 Node.js + Express 中间层、MySQL 会话/消息/分析三张表、JSON 校验与兜底、提示词版本对比。

---

## 2026-12-03 21:18:02 | DeepSeek-V4.1-Flash

**提示词**：
> 数据库用本地 MySQL，先写建表 SQL 和不少于 8 条测试数据，表名和字段都用 jcx_ 前缀。

**输出结果**：完成 `db/jcx_llm_schema.sql`，含 3 张表与 3 会话、10 条消息、6 条分析记录。

---

## 2026-12-03 21:27:45 | DeepSeek-V4.1-Flash

**提示词**：
> 后端用 Express 实现 /api/ai/analyze，先设计 JSON 结构，再写 system prompt 和少样本示例；模型输出要解析、校验字段类型，失败重试一次，仍失败就给兜底结果。

**输出结果**：完成 `backend/llm.js` 与 `backend/routes/ai.js`，实现标准/精简两套提示词、JSON 解析、字段校验、一次重试与兜底。

---

## 2026-12-03 21:41:16 | DeepSeek-V4.1-Flash

**提示词**：
> 前端要原生实现，不能引 CDN；分析页展示情感、置信度、维度、实体、摘要和原始 JSON，并在页面控制台打印发送与接收的数据。

**输出结果**：完成 `frontend/analyze.html`、`history.html`、`index.html` 与 `css/jcx_llm.css`，页面控制台与浏览器 console 同步输出。

---

## 2026-12-03 21:55:30 | DeepSeek-V4.1-Flash

**提示词**：
> 用真实模型验证一条评论，确认返回合法 JSON，并且能写入数据库。

**输出结果**：调用 `deepseek-ai/DeepSeek-V4-Flash` 分析「房间很干净，湖景漂亮，早餐也不错，就是停车位有点难找。」，
返回 sentiment=positive、confidence=0.88、aspects=[卫生,景观,早餐,停车]、need_review=false，校验通过、无重试，Token 合计 527。
