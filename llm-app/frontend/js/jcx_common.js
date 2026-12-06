/**
 * 鞠传祥 24002120603 2026-12-03
 * 前端公共脚本：接口封装、提示条、格式化、控制台输出
 */

/**
 * 请求后端接口并解包统一响应
 * @param {string} url - 接口路径
 * @param {object} options - fetch 配置
 * @returns {Promise<any>} data 字段
 */
function jcx_api(url, options) {
    const jcxOpt = options || {};
    const jcxHeaders = jcxOpt.headers || {};
    if (jcxOpt.body && typeof jcxOpt.body !== "string") {
        jcxHeaders["Content-Type"] = "application/json";
        jcxOpt.body = JSON.stringify(jcxOpt.body);
    }
    jcxOpt.headers = jcxHeaders;
    return fetch(url, jcxOpt)
        .then((res) => res.json())
        .then((json) => {
            if (json.code !== 0) {
                throw new Error(json.msg || "请求失败");
            }
            return json.data;
        });
}

/**
 * 页面提示条
 * @param {string} text - 提示内容
 */
function jcx_toast(text) {
    let el = document.getElementById("jcx_toast");
    if (!el) {
        el = document.createElement("div");
        el.id = "jcx_toast";
        el.className = "jcx_toast";
        document.body.appendChild(el);
    }
    el.textContent = text;
    el.classList.add("jcx_show");
    clearTimeout(el.jcxTimer);
    el.jcxTimer = setTimeout(() => el.classList.remove("jcx_show"), 2000);
}

/**
 * HTML 转义
 * @param {string} text - 原始文本
 * @returns {string}
 */
function jcx_escape(text) {
    return String(text == null ? "" : text)
        .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

/**
 * 情感标签映射
 * @param {string} value - positive / neutral / negative
 * @returns {{text: string, cls: string}}
 */
function jcx_sentiment(value) {
    const map = {
        positive: { text: "正向", cls: "" },
        neutral: { text: "中性", cls: "jcx_sentiment--neutral" },
        negative: { text: "负向", cls: "jcx_sentiment--negative" }
    };
    return map[value] || map.neutral;
}

/**
 * 同时输出到页面控制台与浏览器控制台
 * @param {object} request - 发送给大模型的数据
 * @param {object} response - 接收自大模型的数据
 */
function jcx_trace(request, response) {
    const reqEl = document.getElementById("jcx_reqLog");
    const respEl = document.getElementById("jcx_respLog");
    if (reqEl) {
        reqEl.textContent = JSON.stringify(request, null, 2);
    }
    if (respEl) {
        respEl.textContent = JSON.stringify(response, null, 2);
    }
    console.groupCollapsed("%c[LLM] 发送给大模型的数据", "color:#2f5d46;font-weight:700");
    console.log(request);
    console.groupEnd();
    console.groupCollapsed("%c[LLM] 接收自大模型的数据", "color:#b9501f;font-weight:700");
    console.log(response);
    console.groupEnd();
}
