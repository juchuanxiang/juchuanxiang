/**
 * 鞠传祥 24002120603 2026-12-03
 * LLM 调用与结构化输出校验：提示词工程 + JSON 校验 + 重试 + 兜底
 */

const JCX_JSON_SCHEMA = `{
  "sentiment": "positive | neutral | negative",
  "confidence": 0.0 到 1.0 的数字,
  "aspects": ["评论涉及的维度，如 卫生、服务、位置"],
  "entities": [{"name": "实体名称", "type": "hotel | brand | facility"}],
  "summary": "一句话中文摘要，不超过 40 字",
  "need_review": true 或 false（置信度低于 0.6 时为 true）
}`;

/**
 * 构造系统提示词
 * @param {string} variant - standard（少样本）或 concise（精简）
 * @returns {string} 系统提示词
 */
function jcxSystemPrompt(variant) {
    if (variant === "concise") {
        return [
            "你是酒店评论分析助手。",
            "任务：把用户评论转换为 JSON。",
            "只输出 JSON，不要解释，不要 Markdown。",
            "字段：" + JCX_JSON_SCHEMA
        ].join("\n");
    }
    return [
        "你是万豪旅享家酒店的评论分析助手，负责把中文评论转成结构化 JSON，供运营看板使用。",
        "",
        "任务：阅读用户对酒店的评论，判断情感极性，抽取评论维度与实体，并给出一句话摘要。",
        "",
        "约束：",
        "1. 只输出一个 JSON 对象，不要输出解释、Markdown 代码块或多余文字。",
        "2. sentiment 只能是 positive、neutral、negative 之一。",
        "3. confidence 为 0 到 1 的小数；低于 0.6 时 need_review 必须为 true。",
        "4. aspects 为字符串数组，最多 5 个；entities 为对象数组，最多 5 个。",
        "5. summary 不超过 40 个汉字，客观概括，不编造评论中没有的信息。",
        "",
        "输出格式：",
        JCX_JSON_SCHEMA,
        "",
        "少样本示例：",
        "输入：房间很干净，前台小姐姐很热情，就是早餐种类少了点。",
        '输出：{"sentiment":"positive","confidence":0.91,"aspects":["卫生","服务","早餐"],"entities":[{"name":"酒店","type":"hotel"}],"summary":"卫生与服务出色，早餐种类偏少。","need_review":false}',
        "",
        "输入：隔音太差了，一晚上没睡好，不会再来了。",
        '输出：{"sentiment":"negative","confidence":0.95,"aspects":["隔音"],"entities":[{"name":"酒店","type":"hotel"}],"summary":"隔音问题严重影响睡眠，用户不愿复购。","need_review":false}'
    ].join("\n");
}

/**
 * 去掉模型可能附带的 ```json 代码块并解析
 * @param {string} text - 模型原始输出
 * @returns {object} 解析后的对象
 */
function jcxParseJson(text) {
    let jcxClean = String(text || "").trim();
    jcxClean = jcxClean.replace(/^```(?:json)?\s*/i, "").replace(/```\s*$/i, "");
    const jcxStart = jcxClean.indexOf("{");
    const jcxEnd = jcxClean.lastIndexOf("}");
    if (jcxStart >= 0 && jcxEnd > jcxStart) {
        jcxClean = jcxClean.slice(jcxStart, jcxEnd + 1);
    }
    return JSON.parse(jcxClean);
}

/**
 * 校验并规范化分析结果
 * @param {object} obj - 解析后的对象
 * @returns {{ok: boolean, errors: string[], value: object}} 校验结果
 */
function jcxValidate(obj) {
    const jcxErrors = [];
    const jcxSentiments = ["positive", "neutral", "negative"];
    if (!jcxSentiments.includes(obj.sentiment)) {
        jcxErrors.push("sentiment 必须是 positive/neutral/negative");
    }
    let jcxConfidence = Number(obj.confidence);
    if (Number.isNaN(jcxConfidence) || jcxConfidence < 0 || jcxConfidence > 1) {
        jcxErrors.push("confidence 必须是 0~1 的数字");
        jcxConfidence = 0;
    }
    if (!Array.isArray(obj.aspects) || obj.aspects.some((a) => typeof a !== "string")) {
        jcxErrors.push("aspects 必须是字符串数组");
    }
    if (!Array.isArray(obj.entities) || obj.entities.some((e) => !e || typeof e.name !== "string")) {
        jcxErrors.push("entities 必须是包含 name 的对象数组");
    }
    if (typeof obj.summary !== "string") {
        jcxErrors.push("summary 必须是字符串");
    }
    if (typeof obj.need_review !== "boolean") {
        jcxErrors.push("need_review 必须是布尔值");
    }
    const jcxValue = {
        sentiment: jcxSentiments.includes(obj.sentiment) ? obj.sentiment : "neutral",
        confidence: jcxConfidence,
        aspects: Array.isArray(obj.aspects) ? obj.aspects.filter((a) => typeof a === "string").slice(0, 5) : [],
        entities: Array.isArray(obj.entities)
            ? obj.entities.filter((e) => e && typeof e.name === "string").slice(0, 5)
                .map((e) => ({ name: e.name, type: e.type || "hotel" }))
            : [],
        summary: typeof obj.summary === "string" ? obj.summary.slice(0, 60) : "",
        need_review: typeof obj.need_review === "boolean" ? obj.need_review : jcxConfidence < 0.6
    };
    if (jcxValue.confidence < 0.6) {
        jcxValue.need_review = true;
    }
    return { ok: jcxErrors.length === 0, errors: jcxErrors, value: jcxValue };
}

/**
 * 调用硅基流动等 OpenAI 兼容接口
 * @param {Array} messages - 消息数组
 * @returns {Promise<{content: string, usage: object, model: string}>}
 */
async function jcxChat(messages) {
    const jcxUrl = (process.env.LLM_BASE_URL || "https://api.siliconflow.cn/v1").replace(/\/$/, "") + "/chat/completions";
    const jcxPayload = {
        model: process.env.LLM_MODEL || "deepseek-ai/DeepSeek-V4-Flash",
        messages,
        temperature: 0.2,
        max_tokens: 500,
        stream: false
    };
    console.log("=== 发送给大模型的数据 ===");
    console.log(JSON.stringify(jcxPayload, null, 2));

    const jcxController = new AbortController();
    const jcxTimer = setTimeout(() => jcxController.abort(), 60000);
    try {
        const jcxResp = await fetch(jcxUrl, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                Authorization: "Bearer " + process.env.LLM_API_KEY
            },
            body: JSON.stringify(jcxPayload),
            signal: jcxController.signal
        });
        const jcxData = await jcxResp.json();
        if (!jcxResp.ok) {
            throw new Error("模型接口返回 " + jcxResp.status + "：" + JSON.stringify(jcxData).slice(0, 200));
        }
        const jcxContent = jcxData.choices?.[0]?.message?.content || "";
        console.log("=== 接收自大模型的数据 ===");
        console.log(jcxContent);
        return { content: jcxContent, usage: jcxData.usage || {}, model: jcxData.model };
    } finally {
        clearTimeout(jcxTimer);
    }
}

module.exports = { jcxSystemPrompt, jcxParseJson, jcxValidate, jcxChat };
