/**
 * 鞠传祥 —— 知识库问答控制台前端逻辑
 * 创建时间: 2026-11-28
 */

/* ------------------------------ 全局状态 ------------------------------ */
var jcx_state = {
    documents: [],
    configured: false,
    busy: false
};

/**
 * 按 id 获取 DOM 元素
 * @param {string} id - 元素 id
 * @returns {HTMLElement}
 */
function jcx_el(id) {
    return document.getElementById(id);
}

/**
 * 格式化字节数为可读文本
 * @param {number} bytes - 字节数
 * @returns {string} 例如 12.4 KB
 */
function jcx_formatSize(bytes) {
    if (bytes < 1024) {
        return bytes + " B";
    }
    if (bytes < 1024 * 1024) {
        return (bytes / 1024).toFixed(1) + " KB";
    }
    return (bytes / 1024 / 1024).toFixed(2) + " MB";
}

/**
 * 转义 HTML，避免文件名或回答中的标签被解析
 * @param {string} text - 原始文本
 * @returns {string} 转义后的文本
 */
function jcx_escape(text) {
    return String(text == null ? "" : text)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

/**
 * 把 JSON 打印到页面控制台，并同步输出到浏览器控制台
 * @param {object} request - 发送给大模型的数据
 * @param {object} response - 接收自大模型的数据
 * @param {string} mode - llm 或 local
 */
function jcx_logExchange(request, response, mode) {
    var jcx_reqText = JSON.stringify(request, null, 2);
    var jcx_respText = JSON.stringify(response, null, 2);
    jcx_el("jcx_reqLog").textContent = jcx_reqText;
    jcx_el("jcx_respLog").textContent = jcx_respText;
    jcx_el("jcx_consoleMode").textContent = mode === "llm" ? "大模型模式" : "本地检索模式";
    console.groupCollapsed("%c[RAG] 发送给大模型的数据", "color:#2f5d46;font-weight:700");
    console.log(request);
    console.groupEnd();
    console.groupCollapsed("%c[RAG] 接收自大模型的数据", "color:#c8632c;font-weight:700");
    console.log(response);
    console.groupEnd();
}

/* ------------------------------ 文档管理 ------------------------------ */
/**
 * 拉取知识库文档列表与模型配置状态
 */
function jcx_loadDocuments() {
    fetch("./api/documents")
        .then(function (jcx_res) { return jcx_res.json(); })
        .then(function (jcx_data) {
            if (!jcx_data.ok) {
                throw new Error(jcx_data.error || "读取失败");
            }
            jcx_state.documents = jcx_data.documents || [];
            jcx_state.configured = Boolean(jcx_data.llm && jcx_data.llm.configured);
            jcx_renderDocuments(jcx_data.chunkTotal || 0);
            jcx_renderStatus(jcx_data.llm || {});
            if (jcx_data.llm) {
                jcx_el("jcx_baseUrl").value = jcx_data.llm.baseUrl || "";
                jcx_el("jcx_model").value = jcx_data.llm.model || "";
            }
        })
        .catch(function (jcx_err) {
            jcx_el("jcx_statusText").textContent = "服务未启动：请运行 python server.py";
            jcx_el("jcx_statusDot").className = "jcx_dot jcx_dot_warn";
            console.error("[RAG] 读取知识库失败", jcx_err);
        });
}

/**
 * 渲染顶部服务状态
 * @param {object} llm - 模型配置信息
 */
function jcx_renderStatus(llm) {
    jcx_el("jcx_statusDot").className = "jcx_dot " + (llm.configured ? "jcx_dot_ok" : "jcx_dot_warn");
    jcx_el("jcx_statusText").textContent = llm.configured
        ? "已连接 · " + (llm.model || "大模型")
        : "本地检索模式 · 未配置 API KEY";
}

/**
 * 渲染文档列表与统计
 * @param {number} chunkTotal - 索引片段总数
 */
function jcx_renderDocuments(chunkTotal) {
    var jcx_list = jcx_el("jcx_docList");
    var jcx_docs = jcx_state.documents;
    var jcx_chars = jcx_docs.reduce(function (jcx_sum, jcx_d) { return jcx_sum + (jcx_d.chars || 0); }, 0);

    jcx_el("jcx_docCount").textContent = jcx_docs.length;
    jcx_el("jcx_chunkCount").textContent = chunkTotal;
    jcx_el("jcx_charCount").textContent = jcx_chars;
    jcx_el("jcx_docEmpty").hidden = jcx_docs.length > 0;

    jcx_list.innerHTML = jcx_docs.map(function (jcx_doc) {
        var jcx_extLabel = (jcx_doc.ext || "").replace(".", "").toUpperCase();
        return (
            '<li class="jcx_doc_item">' +
                '<span class="jcx_doc_ext">' + jcx_escape(jcx_extLabel) + "</span>" +
                '<span class="jcx_doc_info">' +
                    '<span class="jcx_doc_name" title="' + jcx_escape(jcx_doc.name) + '">' + jcx_escape(jcx_doc.name) + "</span>" +
                    '<span class="jcx_doc_meta">' + jcx_doc.chunks + " 个片段 · " + jcx_formatSize(jcx_doc.size) + "</span>" +
                "</span>" +
                '<button type="button" class="jcx_doc_del" data-id="' + jcx_escape(jcx_doc.id) + '" title="删除">×</button>' +
            "</li>"
        );
    }).join("");
}

/**
 * 上传单个文件到知识库
 * @param {File} file - 浏览器选择的文件对象
 * @returns {Promise<object>} 服务端返回结果
 */
function jcx_uploadFile(file) {
    return new Promise(function (jcx_resolve, jcx_reject) {
        var jcx_reader = new FileReader();
        jcx_reader.onload = function () {
            var jcx_b64 = String(jcx_reader.result).split(",")[1] || "";
            fetch("./api/upload", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ name: file.name, data: jcx_b64 })
            })
                .then(function (jcx_res) { return jcx_res.json(); })
                .then(function (jcx_data) {
                    if (!jcx_data.ok) {
                        jcx_reject(new Error(jcx_data.error || "上传失败"));
                    } else {
                        jcx_resolve(jcx_data);
                    }
                })
                .catch(jcx_reject);
        };
        jcx_reader.onerror = function () { jcx_reject(new Error("读取文件失败")); };
        jcx_reader.readAsDataURL(file);
    });
}

/**
 * 依次上传多个文件，并汇总提示结果
 * @param {FileList|File[]} files - 用户选择的文件集合
 */
function jcx_handleFiles(files) {
    var jcx_list = Array.prototype.slice.call(files);
    if (!jcx_list.length) {
        return;
    }
    var jcx_ok = 0;
    var jcx_errors = [];
    jcx_el("jcx_statusText").textContent = "正在解析 " + jcx_list.length + " 个文件…";

    jcx_list.reduce(function (jcx_chain, jcx_file) {
        return jcx_chain.then(function () {
            return jcx_uploadFile(jcx_file)
                .then(function () { jcx_ok += 1; })
                .catch(function (jcx_err) { jcx_errors.push(jcx_file.name + "：" + jcx_err.message); });
        });
    }, Promise.resolve()).then(function () {
        jcx_loadDocuments();
        if (jcx_errors.length) {
            jcx_addMessage("bot", "有 " + jcx_errors.length + " 个文件未能入库：\n" + jcx_errors.join("\n"));
        } else {
            jcx_addMessage("bot", "已成功解析 " + jcx_ok + " 个文件，现在可以开始提问了。");
        }
    });
}

/**
 * 删除指定文档
 * @param {string} id - 文档 id
 */
function jcx_deleteDocument(id) {
    fetch("./api/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: id })
    })
        .then(function (jcx_res) { return jcx_res.json(); })
        .then(function (jcx_data) {
            if (jcx_data.ok) {
                jcx_loadDocuments();
            } else {
                jcx_addMessage("bot", "删除失败：" + (jcx_data.error || "未知错误"));
            }
        });
}

/* ------------------------------ 问答 ------------------------------ */
/**
 * 在对话区追加一条消息
 * @param {string} role - user 或 bot
 * @param {string} text - 消息正文
 * @param {Array} [sources] - 命中的知识片段
 */
function jcx_addMessage(role, text, sources) {
    var jcx_wrap = document.createElement("div");
    jcx_wrap.className = "jcx_msg " + (role === "user" ? "jcx_msg_user" : "jcx_msg_bot");

    var jcx_bubble = document.createElement("div");
    jcx_bubble.className = "jcx_msg_bubble";
    jcx_bubble.textContent = text;

    if (sources && sources.length) {
        var jcx_details = document.createElement("details");
        jcx_details.className = "jcx_msg_sources";
        var jcx_summary = document.createElement("summary");
        jcx_summary.textContent = "查看命中的 " + sources.length + " 个知识片段";
        jcx_details.appendChild(jcx_summary);
        sources.forEach(function (jcx_src, jcx_i) {
            var jcx_item = document.createElement("div");
            jcx_item.className = "jcx_source_item";
            jcx_item.textContent = "[" + (jcx_i + 1) + "] 《" + jcx_src.docName + "》第 " +
                (jcx_src.chunkId + 1) + " 段 · 相关度 " + jcx_src.score + "\n" + jcx_src.text;
            jcx_details.appendChild(jcx_item);
        });
        jcx_bubble.appendChild(jcx_details);
    }

    jcx_wrap.appendChild(jcx_bubble);
    jcx_el("jcx_messages").appendChild(jcx_wrap);
    jcx_el("jcx_messages").scrollTop = jcx_el("jcx_messages").scrollHeight;
}

/**
 * 提交问题，调用后端 RAG 接口并渲染回答
 * @param {string} question - 用户问题
 */
function jcx_ask(question) {
    var jcx_text = (question || "").trim();
    if (!jcx_text || jcx_state.busy) {
        return;
    }
    jcx_state.busy = true;
    jcx_el("jcx_sendBtn").disabled = true;
    jcx_addMessage("user", jcx_text);
    jcx_el("jcx_question").value = "";
    jcx_el("jcx_statusText").textContent = "正在检索知识库并生成回答…";

    fetch("./api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: jcx_text, topK: 4 })
    })
        .then(function (jcx_res) { return jcx_res.json(); })
        .then(function (jcx_data) {
            if (!jcx_data.ok) {
                throw new Error(jcx_data.error || "问答失败");
            }
            jcx_addMessage("bot", jcx_data.answer, jcx_data.sources);
            jcx_logExchange(jcx_data.request, jcx_data.response, jcx_data.mode);
        })
        .catch(function (jcx_err) {
            jcx_addMessage("bot", "出错了：" + jcx_err.message);
            console.error("[RAG] 问答失败", jcx_err);
        })
        .then(function () {
            jcx_state.busy = false;
            jcx_el("jcx_sendBtn").disabled = false;
            jcx_loadDocuments();
        });
}

/* ------------------------------ 事件绑定 ------------------------------ */
/**
 * 绑定页面上的所有交互事件
 */
function jcx_bindEvents() {
    var jcx_zone = jcx_el("jcx_uploadZone");
    var jcx_input = jcx_el("jcx_fileInput");

    jcx_el("jcx_pickFile").addEventListener("click", function () { jcx_input.click(); });
    jcx_input.addEventListener("change", function (jcx_e) {
        jcx_handleFiles(jcx_e.target.files);
        jcx_input.value = "";
    });

    ["dragenter", "dragover"].forEach(function (jcx_name) {
        jcx_zone.addEventListener(jcx_name, function (jcx_e) {
            jcx_e.preventDefault();
            jcx_zone.classList.add("jcx_dragover");
        });
    });
    ["dragleave", "drop"].forEach(function (jcx_name) {
        jcx_zone.addEventListener(jcx_name, function (jcx_e) {
            jcx_e.preventDefault();
            jcx_zone.classList.remove("jcx_dragover");
        });
    });
    jcx_zone.addEventListener("drop", function (jcx_e) {
        if (jcx_e.dataTransfer && jcx_e.dataTransfer.files) {
            jcx_handleFiles(jcx_e.dataTransfer.files);
        }
    });

    jcx_el("jcx_docList").addEventListener("click", function (jcx_e) {
        var jcx_btn = jcx_e.target.closest(".jcx_doc_del");
        if (jcx_btn) {
            jcx_deleteDocument(jcx_btn.getAttribute("data-id"));
        }
    });

    jcx_el("jcx_clearAll").addEventListener("click", function () {
        if (!jcx_state.documents.length) {
            return;
        }
        if (!window.confirm("确定清空知识库中的全部文档吗？")) {
            return;
        }
        var jcx_ids = jcx_state.documents.map(function (jcx_d) { return jcx_d.id; });
        jcx_ids.reduce(function (jcx_chain, jcx_id) {
            return jcx_chain.then(function () {
                return fetch("./api/delete", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ id: jcx_id })
                });
            });
        }, Promise.resolve()).then(function () {
            jcx_loadDocuments();
            jcx_addMessage("bot", "知识库已清空。");
        });
    });

    jcx_el("jcx_loadSamples").addEventListener("click", function () {
        var jcx_btn = jcx_el("jcx_loadSamples");
        jcx_btn.disabled = true;
        jcx_btn.textContent = "正在导入示例…";
        fetch("./api/seed", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })
            .then(function (jcx_res) { return jcx_res.json(); })
            .then(function (jcx_data) {
                if (!jcx_data.ok) {
                    throw new Error(jcx_data.error || "导入失败");
                }
                jcx_loadDocuments();
                jcx_addMessage("bot", "示例知识库已导入：" + jcx_data.imported.join("、") + "。可以直接提问了。");
            })
            .catch(function (jcx_err) {
                jcx_addMessage("bot", "导入示例失败：" + jcx_err.message);
            })
            .then(function () {
                jcx_btn.disabled = false;
                jcx_btn.textContent = "加载示例知识库（2 个文件）";
            });
    });

    jcx_el("jcx_askForm").addEventListener("submit", function (jcx_e) {
        jcx_e.preventDefault();
        jcx_ask(jcx_el("jcx_question").value);
    });

    jcx_el("jcx_question").addEventListener("keydown", function (jcx_e) {
        if (jcx_e.key === "Enter" && !jcx_e.shiftKey) {
            jcx_e.preventDefault();
            jcx_ask(jcx_el("jcx_question").value);
        }
    });

    jcx_el("jcx_quickAsk").addEventListener("click", function (jcx_e) {
        var jcx_btn = jcx_e.target.closest("button[data-question]");
        if (jcx_btn) {
            jcx_ask(jcx_btn.getAttribute("data-question"));
        }
    });

    jcx_el("jcx_openConfig").addEventListener("click", function () {
        var jcx_box = jcx_el("jcx_config");
        jcx_box.hidden = !jcx_box.hidden;
    });

    jcx_el("jcx_saveConfig").addEventListener("click", function () {
        fetch("./api/config", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                baseUrl: jcx_el("jcx_baseUrl").value.trim(),
                model: jcx_el("jcx_model").value.trim(),
                apiKey: jcx_el("jcx_apiKey").value.trim()
            })
        })
            .then(function (jcx_res) { return jcx_res.json(); })
            .then(function (jcx_data) {
                jcx_el("jcx_apiKey").value = "";
                jcx_el("jcx_configTip").textContent = jcx_data.configured
                    ? "已保存，进入大模型模式"
                    : "已保存，仍为本地检索模式";
                jcx_loadDocuments();
            });
    });

    jcx_el("jcx_clearConsole").addEventListener("click", function () {
        jcx_el("jcx_reqLog").textContent = "暂无数据";
        jcx_el("jcx_respLog").textContent = "暂无数据";
        jcx_el("jcx_consoleMode").textContent = "等待提问";
    });

    jcx_el("jcx_copyConsole").addEventListener("click", function () {
        var jcx_text = "【发送给大模型的数据】\n" + jcx_el("jcx_reqLog").textContent +
            "\n\n【接收自大模型的数据】\n" + jcx_el("jcx_respLog").textContent;
        if (navigator.clipboard) {
            navigator.clipboard.writeText(jcx_text).then(function () {
                jcx_el("jcx_copyConsole").textContent = "已复制";
                setTimeout(function () { jcx_el("jcx_copyConsole").textContent = "复制"; }, 1600);
            });
        }
    });
}

document.addEventListener("DOMContentLoaded", function () {
    jcx_bindEvents();
    jcx_loadDocuments();
});
