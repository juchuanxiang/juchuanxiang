/**
 * 鞠传祥 24002120603 2026-12-03
 * AI 路由：会话管理、评论结构化分析（Harness Engineering）、统计
 */
const express = require("express");
const jcxPool = require("../db");
const { jcxSystemPrompt, jcxParseJson, jcxValidate, jcxChat } = require("../llm");

const jcxRouter = express.Router();

/**
 * 统一响应
 * @param {object} res - express 响应对象
 * @param {number} code - 0 成功
 * @param {string} msg - 提示信息
 * @param {any} data - 数据
 */
function jcxReply(res, code, msg, data) {
    res.json({ code, msg, data: data === undefined ? null : data });
}

// ---------------------------- 会话管理 ----------------------------
jcxRouter.get("/sessions", async (req, res, next) => {
    try {
        const [jcxRows] = await jcxPool.query(
            `SELECT s.*, (SELECT COUNT(*) FROM jcx_messages m WHERE m.session_id = s.id) AS message_count,
                    (SELECT COUNT(*) FROM jcx_analyses a WHERE a.session_id = s.id) AS analysis_count
             FROM jcx_sessions s ORDER BY s.updated_at DESC`
        );
        jcxReply(res, 0, "ok", jcxRows);
    } catch (e) {
        next(e);
    }
});

jcxRouter.post("/sessions", async (req, res, next) => {
    try {
        const jcxTitle = String(req.body.title || "").trim().slice(0, 50) || "新的分析会话";
        const [jcxResult] = await jcxPool.execute(
            "INSERT INTO jcx_sessions (title) VALUES (?)", [jcxTitle]
        );
        jcxReply(res, 0, "已创建", { id: jcxResult.insertId, title: jcxTitle });
    } catch (e) {
        next(e);
    }
});

jcxRouter.put("/sessions/:id", async (req, res, next) => {
    try {
        const jcxTitle = String(req.body.title || "").trim().slice(0, 50);
        if (!jcxTitle) {
            return jcxReply(res, 4001, "标题不能为空");
        }
        await jcxPool.execute("UPDATE jcx_sessions SET title = ? WHERE id = ?", [jcxTitle, req.params.id]);
        jcxReply(res, 0, "已重命名");
    } catch (e) {
        next(e);
    }
});

jcxRouter.delete("/sessions/:id", async (req, res, next) => {
    try {
        await jcxPool.execute("DELETE FROM jcx_sessions WHERE id = ?", [req.params.id]);
        jcxReply(res, 0, "已删除");
    } catch (e) {
        next(e);
    }
});

jcxRouter.get("/sessions/:id/messages", async (req, res, next) => {
    try {
        const [jcxRows] = await jcxPool.query(
            "SELECT * FROM jcx_messages WHERE session_id = ? ORDER BY id ASC", [req.params.id]
        );
        jcxReply(res, 0, "ok", jcxRows);
    } catch (e) {
        next(e);
    }
});

// ---------------------------- 分析结果 ----------------------------
jcxRouter.get("/analyses", async (req, res, next) => {
    try {
        const jcxLimit = Math.min(50, Math.max(1, Number(req.query.limit) || 10));
        const jcxSession = req.query.sessionId;
        const jcxSql = jcxSession
            ? "SELECT * FROM jcx_analyses WHERE session_id = ? ORDER BY id DESC LIMIT ?"
            : "SELECT * FROM jcx_analyses ORDER BY id DESC LIMIT ?";
        const jcxArgs = jcxSession ? [jcxSession, jcxLimit] : [jcxLimit];
        const [jcxRows] = await jcxPool.query(jcxSql, jcxArgs);
        jcxReply(res, 0, "ok", jcxRows);
    } catch (e) {
        next(e);
    }
});

jcxRouter.get("/stats", async (req, res, next) => {
    try {
        const [[jcxCount]] = await jcxPool.query(
            "SELECT COUNT(*) AS total, IFNULL(SUM(prompt_tokens),0) AS promptTokens, " +
            "IFNULL(SUM(completion_tokens),0) AS completionTokens FROM jcx_analyses"
        );
        const [jcxDist] = await jcxPool.query(
            "SELECT sentiment, COUNT(*) AS value FROM jcx_analyses GROUP BY sentiment"
        );
        const jcxPromptTokens = Number(jcxCount.promptTokens) || 0;
        const jcxCompletionTokens = Number(jcxCount.completionTokens) || 0;
        jcxReply(res, 0, "ok", { total: Number(jcxCount.total), promptTokens: jcxPromptTokens,
            completionTokens: jcxCompletionTokens, distribution: jcxDist });
    } catch (e) {
        next(e);
    }
});

// ---------------------------- 核心：评论分析 ----------------------------
jcxRouter.post("/ai/analyze", async (req, res, next) => {
    try {
        const jcxReview = String(req.body.review || "").trim();
        const jcxHotel = String(req.body.hotelName || "未指定酒店").slice(0, 60);
        const jcxVariant = req.body.variant === "concise" ? "concise" : "standard";
        let jcxSessionId = Number(req.body.sessionId) || 0;

        if (jcxReview.length < 4) {
            return jcxReply(res, 4002, "请输入至少 4 个字的评论内容");
        }
        if (jcxReview.length > 2000) {
            return jcxReply(res, 4003, "评论过长，请控制在 2000 字以内");
        }

        if (!jcxSessionId) {
            const [jcxNew] = await jcxPool.execute(
                "INSERT INTO jcx_sessions (title) VALUES (?)",
                ["评论分析 · " + jcxHotel]
            );
            jcxSessionId = jcxNew.insertId;
        } else {
            const [jcxExists] = await jcxPool.query("SELECT id FROM jcx_sessions WHERE id = ?", [jcxSessionId]);
            if (!jcxExists.length) {
                return jcxReply(res, 4004, "会话不存在");
            }
        }

        const jcxSystem = jcxSystemPrompt(jcxVariant);
        const jcxMessages = [
            { role: "system", content: jcxSystem },
            { role: "user", content: "酒店名称：" + jcxHotel + "\n用户评论：" + jcxReview }
        ];

        let jcxRaw = "";
        let jcxParsed = null;
        let jcxValid = null;
        let jcxRetries = 0;
        let jcxUsage = {};

        try {
            const jcxFirst = await jcxChat(jcxMessages);
            jcxRaw = jcxFirst.content;
            jcxUsage = jcxFirst.usage;
            try {
                jcxParsed = jcxParseJson(jcxRaw);
                jcxValid = jcxValidate(jcxParsed);
            } catch (e) {
                jcxValid = { ok: false, errors: ["返回内容不是合法 JSON"], value: null };
            }

            if (!jcxValid.ok) {
                jcxRetries = 1;
                console.log("[校验失败，触发一次重试]", jcxValid.errors);
                const jcxRetry = await jcxChat(jcxMessages.concat([
                    { role: "assistant", content: jcxRaw || "(空)" },
                    { role: "user", content: "你上一次的输出不符合要求：" + jcxValid.errors.join("；") +
                        "。请严格只返回符合结构的 JSON，不要任何解释。" }
                ]));
                jcxRaw = jcxRetry.content;
                jcxUsage = jcxRetry.usage;
                try {
                    jcxParsed = jcxParseJson(jcxRaw);
                    jcxValid = jcxValidate(jcxParsed);
                } catch (e) {
                    jcxValid = { ok: false, errors: ["重试后仍不是合法 JSON"], value: null };
                }
            }
        } catch (e) {
            console.error("[LLM 调用失败]", e.message);
            jcxValid = { ok: false, errors: ["大模型调用失败：" + e.message], value: null };
        }

        const jcxFallback = {
            sentiment: "neutral",
            confidence: 0,
            aspects: [],
            entities: [{ name: jcxHotel, type: "hotel" }],
            summary: "模型输出无法解析，已转人工复核。",
            need_review: true
        };
        const jcxAnalysis = jcxValid && jcxValid.ok ? jcxValid.value : jcxFallback;

        await jcxPool.execute(
            "INSERT INTO jcx_messages (session_id, role, content) VALUES (?, 'user', ?)",
            [jcxSessionId, "酒店名称：" + jcxHotel + "\n用户评论：" + jcxReview]
        );
        await jcxPool.execute(
            "INSERT INTO jcx_messages (session_id, role, content) VALUES (?, 'assistant', ?)",
            [jcxSessionId, jcxRaw || JSON.stringify(jcxAnalysis)]
        );
        const [jcxInsert] = await jcxPool.execute(
            `INSERT INTO jcx_analyses
             (session_id, hotel_name, review_text, sentiment, confidence, aspects, entities, summary,
              need_review, prompt_variant, prompt_tokens, completion_tokens)
             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
            [jcxSessionId, jcxHotel, jcxReview, jcxAnalysis.sentiment, jcxAnalysis.confidence,
                JSON.stringify(jcxAnalysis.aspects), JSON.stringify(jcxAnalysis.entities),
                jcxAnalysis.summary, jcxAnalysis.need_review ? 1 : 0, jcxVariant,
                jcxUsage.prompt_tokens || 0, jcxUsage.completion_tokens || 0]
        );
        await jcxPool.execute("UPDATE jcx_sessions SET updated_at = NOW() WHERE id = ?", [jcxSessionId]);

        jcxReply(res, 0, "分析完成", {
            id: jcxInsert.insertId,
            sessionId: jcxSessionId,
            hotelName: jcxHotel,
            review: jcxReview,
            analysis: jcxAnalysis,
            raw: jcxRaw,
            validation: { passed: jcxValid.ok, errors: jcxValid.errors, retries: jcxRetries },
            usage: jcxUsage,
            request: { model: process.env.LLM_MODEL, variant: jcxVariant, messages: jcxMessages }
        });
    } catch (e) {
        next(e);
    }
});

module.exports = jcxRouter;
