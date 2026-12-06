/**
 * 鞠传祥 24002120603 2026-12-03
 * 数据库连接池（mysql2/promise）
 */
const mysql = require("mysql2/promise");

const jcxPool = mysql.createPool({
    host: process.env.DB_HOST || "127.0.0.1",
    port: Number(process.env.DB_PORT || 3306),
    user: process.env.DB_USER || "root",
    password: process.env.DB_PASSWORD || "root",
    database: process.env.DB_NAME || "jcx_llm",
    waitForConnections: true,
    connectionLimit: 6,
    charset: "utf8mb4",
    dateStrings: true
});

module.exports = jcxPool;
