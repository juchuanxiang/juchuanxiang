/**
 * 鞠传祥 24002120603 —— 三级项目公共脚本
 * 创建时间: 2026-12-03
 * 功能：接口请求封装、登录态管理、提示条、金额格式化、智能客服浮窗。
 */

var JCX_TOKEN_KEY = "jcx_token";
var JCX_USER_KEY = "jcx_user";

/**
 * 统一请求后端接口
 * @param {string} url - 接口路径
 * @param {object} options - fetch 配置
 * @returns {Promise<any>} 解包后的 data
 */
function jcx_api(url, options) {
    var jcx_opt = options || {};
    var jcx_headers = jcx_opt.headers || {};
    var jcx_token = jcx_getToken();
    if (jcx_token) {
        jcx_headers["Authorization"] = "Bearer " + jcx_token;
    }
    if (jcx_opt.body && typeof jcx_opt.body !== "string") {
        jcx_headers["Content-Type"] = "application/json";
        jcx_opt.body = JSON.stringify(jcx_opt.body);
    }
    jcx_opt.headers = jcx_headers;
    return fetch(url, jcx_opt).then(function (jcx_res) {
        return jcx_res.json();
    }).then(function (jcx_json) {
        if (jcx_json.code !== 0) {
            if (jcx_json.code === 401 || jcx_json.code === 403) {
                jcx_clearAuth();
            }
            throw new Error(jcx_json.message || "请求失败");
        }
        return jcx_json.data;
    });
}

/**
 * 读取本地 token
 * @returns {string}
 */
function jcx_getToken() {
    return localStorage.getItem(JCX_TOKEN_KEY) || "";
}

/**
 * 读取本地缓存的用户信息
 * @returns {object|null}
 */
function jcx_getUser() {
    try {
        return JSON.parse(localStorage.getItem(JCX_USER_KEY) || "null");
    } catch (jcx_e) {
        return null;
    }
}

/**
 * 保存登录状态
 * @param {string} token - 登录令牌
 * @param {object} user - 用户信息
 */
function jcx_setAuth(token, user) {
    localStorage.setItem(JCX_TOKEN_KEY, token);
    localStorage.setItem(JCX_USER_KEY, JSON.stringify(user || {}));
}

/**
 * 清除登录状态
 */
function jcx_clearAuth() {
    localStorage.removeItem(JCX_TOKEN_KEY);
    localStorage.removeItem(JCX_USER_KEY);
}

/**
 * 未登录跳转到登录页，登录后回到当前页
 * @param {string} message - 提示文案
 */
function jcx_requireLogin(message) {
    if (jcx_getToken()) {
        return true;
    }
    jcx_toast(message || "请先登录");
    var jcx_back = encodeURIComponent(location.pathname.split("/").pop() + location.search);
    setTimeout(function () {
        location.href = "./login.html?back=" + jcx_back;
    }, 700);
    return false;
}

/**
 * 页面提示条
 * @param {string} text - 提示内容
 */
function jcx_toast(text) {
    var jcx_el = document.getElementById("jcx_toast");
    if (!jcx_el) {
        jcx_el = document.createElement("div");
        jcx_el.id = "jcx_toast";
        jcx_el.className = "jcx_toast";
        document.body.appendChild(jcx_el);
    }
    jcx_el.textContent = text;
    jcx_el.classList.add("jcx_show");
    clearTimeout(jcx_el.jcx_timer);
    jcx_el.jcx_timer = setTimeout(function () {
        jcx_el.classList.remove("jcx_show");
    }, 2000);
}

/**
 * 金额格式化
 * @param {number} value - 金额
 * @returns {string} 例如 ¥1,288
 */
function jcx_money(value) {
    return "¥" + Number(value || 0).toLocaleString("zh-CN", { maximumFractionDigits: 0 });
}

/**
 * HTML 转义，防止内容破坏结构
 * @param {string} text - 原始文本
 * @returns {string}
 */
function jcx_escape(text) {
    return String(text == null ? "" : text)
        .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

/**
 * 渲染智能客服浮窗（后台页通过 data-jcx-ai="off" 关闭）
 */
function jcx_initAI() {
    if (document.body.getAttribute("data-jcx-ai") === "off") {
        return;
    }
    var jcx_btn = document.createElement("button");
    jcx_btn.type = "button";
    jcx_btn.className = "jcx_ai_btn";
    jcx_btn.setAttribute("aria-label", "智能客服");
    jcx_btn.textContent = "✆";

    var jcx_panel = document.createElement("div");
    jcx_panel.className = "jcx_ai_panel";
    jcx_panel.innerHTML =
        '<div class="jcx_ai_head"><strong>旅享家智能客服</strong>' +
        '<button type="button" data-close aria-label="关闭">×</button></div>' +
        '<div class="jcx_msgs jcx_ai_msgs"></div>' +
        '<div class="jcx_ai_input"><input type="text" placeholder="问我会员权益、预订或退改…" aria-label="输入问题">' +
        '<button type="button">发送</button></div>';

    document.body.appendChild(jcx_btn);
    document.body.appendChild(jcx_panel);
    var jcx_msgs = jcx_panel.querySelector(".jcx_ai_msgs");
    var jcx_input = jcx_panel.querySelector("input");
    var jcx_send = jcx_panel.querySelector(".jcx_ai_input button");
    var jcx_history = [];

    function jcx_add(text, mine) {
        var jcx_item = document.createElement("div");
        jcx_item.className = "jcx_ai_msg " + (mine ? "jcx_ai_msg--me" : "jcx_ai_msg--bot");
        jcx_item.textContent = text;
        jcx_msgs.appendChild(jcx_item);
        jcx_msgs.scrollTop = jcx_msgs.scrollHeight;
    }

    function jcx_ask() {
        var jcx_text = jcx_input.value.trim();
        if (!jcx_text) {
            return;
        }
        jcx_add(jcx_text, true);
        jcx_history.push({ role: "user", content: jcx_text });
        jcx_input.value = "";
        jcx_send.disabled = true;
        jcx_add("正在为您查询…", false);
        var jcx_pending = jcx_msgs.lastChild;
        jcx_api("./api/ai/chat", { method: "POST", body: { messages: jcx_history } })
            .then(function (jcx_data) {
                jcx_pending.textContent = jcx_data.reply;
                jcx_history.push({ role: "assistant", content: jcx_data.reply });
            })
            .catch(function (jcx_err) {
                jcx_pending.textContent = "抱歉，" + jcx_err.message;
            })
            .then(function () {
                jcx_send.disabled = false;
            });
    }

    jcx_btn.addEventListener("click", function () {
        jcx_panel.classList.add("jcx_open");
    });
    jcx_panel.querySelector("[data-close]").addEventListener("click", function () {
        jcx_panel.classList.remove("jcx_open");
    });
    jcx_send.addEventListener("click", jcx_ask);
    jcx_input.addEventListener("keydown", function (jcx_e) {
        if (jcx_e.key === "Enter") {
            jcx_ask();
        }
    });

    jcx_add("您好，我是旅享家智能客服，可以帮您了解会员等级、预订与退改政策。", false);
}

document.addEventListener("DOMContentLoaded", function () {
    jcx_initAI();
});
