/**
 * 鞠传祥 24002120603 2026-12-03
 * Express 中间层：API Key 保管、CORS、静态托管、统一响应与日志
 */
const path = require("path");
const express = require("express");
const cors = require("cors");
require("dotenv").config({ path: path.join(__dirname, ".env") });

const jcxRouter = require("./routes/ai");

const jcxApp = express();
const JCX_PORT = Number(process.env.PORT || 8603);

jcxApp.use(cors());
jcxApp.use(express.json({ limit: "1mb" }));

// 请求日志
jcxApp.use((req, res, next) => {
    const jcxStart = Date.now();
    res.on("finish", () => {
        console.log(`[${new Date().toLocaleTimeString()}] ${req.method} ${req.originalUrl} ` +
            `→ ${res.statusCode} (${Date.now() - jcxStart}ms)`);
    });
    next();
});

jcxApp.use("/api", jcxRouter);
jcxApp.use(express.static(path.join(__dirname, "..", "frontend")));

// 统一 404
jcxApp.use((req, res) => {
    res.status(404).json({ code: 4040, msg: "接口不存在", data: null });
});

// 统一异常处理
jcxApp.use((err, req, res, next) => {
    console.error("[服务异常]", err);
    res.status(500).json({ code: 5001, msg: "服务器异常：" + err.message, data: null });
});

jcxApp.listen(JCX_PORT, "127.0.0.1", () => {
    console.log("LLM 应用服务已启动： http://127.0.0.1:" + JCX_PORT);
    console.log("模型：" + (process.env.LLM_MODEL || "未配置") +
        "　密钥：" + (process.env.LLM_API_KEY ? "已配置" : "未配置"));
});
