/**
 * 鞠传祥 —— 图像识别页前端逻辑
 * 创建时间: 2026-11-28
 */

var jcx_vState = {
    dataUrl: "",
    name: "",
    busy: false
};

/**
 * 按 id 获取 DOM 元素
 * @param {string} id - 元素 id
 * @returns {HTMLElement}
 */
function jcx_vEl(id) {
    return document.getElementById(id);
}

/**
 * 把数据打印到页面控制台，并同步到浏览器控制台
 * @param {object} request - 发送给大模型的数据
 * @param {object} response - 接收自大模型的数据
 */
function jcx_vLog(request, response) {
    jcx_vEl("jcx_reqLog").textContent = JSON.stringify(request, null, 2);
    jcx_vEl("jcx_respLog").textContent = JSON.stringify(response, null, 2);
    jcx_vEl("jcx_consoleMode").textContent = "图像识别";
    console.groupCollapsed("%c[VL] 发送给大模型的数据", "color:#2f5d46;font-weight:700");
    console.log(request);
    console.groupEnd();
    console.groupCollapsed("%c[VL] 接收自大模型的数据", "color:#c8632c;font-weight:700");
    console.log(response);
    console.groupEnd();
}

/**
 * 读取接口配置，刷新状态与设置表单
 */
function jcx_vLoadConfig() {
    fetch("./api/config")
        .then(function (jcx_res) { return jcx_res.json(); })
        .then(function (jcx_data) {
            var jcx_vision = jcx_data.vision || {};
            jcx_vEl("jcx_statusDot").className = "jcx_dot " + (jcx_vision.configured ? "jcx_dot_ok" : "jcx_dot_warn");
            jcx_vEl("jcx_statusText").textContent = jcx_vision.configured
                ? "已连接 · " + (jcx_vision.model || "视觉模型")
                : "未配置 API KEY";
            jcx_vEl("jcx_visionBaseUrl").value = jcx_vision.baseUrl || "";
            jcx_vEl("jcx_visionModel").value = jcx_vision.model || "";
        })
        .catch(function () {
            jcx_vEl("jcx_statusText").textContent = "服务未启动：请运行 python server.py";
            jcx_vEl("jcx_statusDot").className = "jcx_dot jcx_dot_warn";
        });
}

/**
 * 压缩图片：最长边超过 1280px 时等比缩放并转 JPEG
 * @param {File} file - 用户选择的图片
 * @returns {Promise<string>} 压缩后的 data URL
 */
function jcx_vCompress(file) {
    return new Promise(function (jcx_resolve, jcx_reject) {
        var jcx_reader = new FileReader();
        jcx_reader.onload = function () {
            var jcx_img = new Image();
            jcx_img.onload = function () {
                var jcx_max = 1280;
                var jcx_w = jcx_img.width;
                var jcx_h = jcx_img.height;
                var jcx_needResize = Math.max(jcx_w, jcx_h) > jcx_max;
                if (!jcx_needResize && file.size <= 1024 * 1024) {
                    jcx_resolve(String(jcx_reader.result));
                    return;
                }
                var jcx_ratio = Math.min(1, jcx_max / Math.max(jcx_w, jcx_h));
                var jcx_canvas = document.createElement("canvas");
                jcx_canvas.width = Math.round(jcx_w * jcx_ratio);
                jcx_canvas.height = Math.round(jcx_h * jcx_ratio);
                jcx_canvas.getContext("2d").drawImage(jcx_img, 0, 0, jcx_canvas.width, jcx_canvas.height);
                jcx_resolve(jcx_canvas.toDataURL("image/jpeg", 0.85));
            };
            jcx_img.onerror = function () { jcx_reject(new Error("图片读取失败")); };
            jcx_img.src = String(jcx_reader.result);
        };
        jcx_reader.onerror = function () { jcx_reject(new Error("文件读取失败")); };
        jcx_reader.readAsDataURL(file);
    });
}

/**
 * 处理选中的图片：校验、压缩并显示预览
 * @param {File} file - 图片文件
 */
function jcx_vHandleFile(file) {
    if (!file) {
        return;
    }
    if (!file.type || file.type.indexOf("image/") !== 0) {
        jcx_vEl("jcx_imageMeta").textContent = "请选择图片文件";
        return;
    }
    jcx_vCompress(file)
        .then(function (jcx_url) {
            jcx_vState.dataUrl = jcx_url;
            jcx_vState.name = file.name;
            jcx_vEl("jcx_preview").src = jcx_url;
            jcx_vEl("jcx_preview").hidden = false;
            jcx_vEl("jcx_placeholder").hidden = true;
            jcx_vEl("jcx_analyzeBtn").disabled = false;
            var jcx_kb = Math.round(jcx_url.length * 0.75 / 1024);
            jcx_vEl("jcx_imageMeta").textContent = file.name + " · 上传约 " + jcx_kb + " KB";
        })
        .catch(function (jcx_err) {
            jcx_vEl("jcx_imageMeta").textContent = jcx_err.message;
        });
}

/**
 * 提交图片给后端，展示描述并输出收发数据
 */
function jcx_vAnalyze() {
    if (!jcx_vState.dataUrl || jcx_vState.busy) {
        return;
    }
    jcx_vState.busy = true;
    jcx_vEl("jcx_analyzeBtn").disabled = true;
    jcx_vEl("jcx_analyzeBtn").textContent = "识别中…";
    jcx_vEl("jcx_answer").textContent = "正在请求视觉模型，请稍候…";
    jcx_vEl("jcx_answerMeta").textContent = "";

    fetch("./api/vision", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            image: jcx_vState.dataUrl,
            prompt: jcx_vEl("jcx_prompt").value.trim()
        })
    })
        .then(function (jcx_res) { return jcx_res.json(); })
        .then(function (jcx_data) {
            if (!jcx_data.ok) {
                throw new Error(jcx_data.error || "识别失败");
            }
            jcx_vEl("jcx_answer").textContent = jcx_data.description;
            var jcx_usage = jcx_data.usage || {};
            jcx_vEl("jcx_answerMeta").textContent = "模型：" + jcx_data.model +
                " · 输入 tokens：" + (jcx_usage.prompt_tokens != null ? jcx_usage.prompt_tokens : "-") +
                " · 输出 tokens：" + (jcx_usage.completion_tokens != null ? jcx_usage.completion_tokens : "-");
            jcx_vLog(jcx_data.request, jcx_data.response);
        })
        .catch(function (jcx_err) {
            jcx_vEl("jcx_answer").textContent = "识别失败：" + jcx_err.message;
        })
        .then(function () {
            jcx_vState.busy = false;
            jcx_vEl("jcx_analyzeBtn").disabled = false;
            jcx_vEl("jcx_analyzeBtn").textContent = "开始识别";
        });
}

/**
 * 清空当前图片与识别结果
 */
function jcx_vReset() {
    jcx_vState.dataUrl = "";
    jcx_vState.name = "";
    jcx_vEl("jcx_preview").src = "";
    jcx_vEl("jcx_preview").hidden = true;
    jcx_vEl("jcx_placeholder").hidden = false;
    jcx_vEl("jcx_analyzeBtn").disabled = true;
    jcx_vEl("jcx_imageMeta").textContent = "";
    jcx_vEl("jcx_answer").textContent = "上传一张图片并点击「开始识别」，这里会显示模型给出的描述。";
    jcx_vEl("jcx_answerMeta").textContent = "";
}

/**
 * 绑定页面交互事件
 */
function jcx_vBindEvents() {
    var jcx_input = jcx_vEl("jcx_imageInput");
    var jcx_zone = jcx_vEl("jcx_dropZone");

    jcx_vEl("jcx_pickFile").addEventListener("click", function () { jcx_input.click(); });
    jcx_input.addEventListener("change", function (jcx_e) {
        jcx_vHandleFile(jcx_e.target.files[0]);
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
        if (jcx_e.dataTransfer && jcx_e.dataTransfer.files.length) {
            jcx_vHandleFile(jcx_e.dataTransfer.files[0]);
        }
    });

    jcx_vEl("jcx_analyzeBtn").addEventListener("click", jcx_vAnalyze);
    jcx_vEl("jcx_resetBtn").addEventListener("click", jcx_vReset);

    jcx_vEl("jcx_loadConfig").addEventListener("click", function () {
        var jcx_box = jcx_vEl("jcx_config");
        jcx_box.hidden = !jcx_box.hidden;
    });

    jcx_vEl("jcx_saveConfig").addEventListener("click", function () {
        fetch("./api/config", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                visionBaseUrl: jcx_vEl("jcx_visionBaseUrl").value.trim(),
                visionModel: jcx_vEl("jcx_visionModel").value.trim(),
                visionApiKey: jcx_vEl("jcx_visionApiKey").value.trim()
            })
        })
            .then(function (jcx_res) { return jcx_res.json(); })
            .then(function () {
                jcx_vEl("jcx_visionApiKey").value = "";
                jcx_vEl("jcx_configTip").textContent = "已保存";
                jcx_vLoadConfig();
            });
    });

    jcx_vEl("jcx_clearConsole").addEventListener("click", function () {
        jcx_vEl("jcx_reqLog").textContent = "暂无数据";
        jcx_vEl("jcx_respLog").textContent = "暂无数据";
        jcx_vEl("jcx_consoleMode").textContent = "等待识别";
    });

    jcx_vEl("jcx_copyConsole").addEventListener("click", function () {
        var jcx_text = "【发送给大模型的数据】\n" + jcx_vEl("jcx_reqLog").textContent +
            "\n\n【接收自大模型的数据】\n" + jcx_vEl("jcx_respLog").textContent;
        if (navigator.clipboard) {
            navigator.clipboard.writeText(jcx_text).then(function () {
                jcx_vEl("jcx_copyConsole").textContent = "已复制";
                setTimeout(function () { jcx_vEl("jcx_copyConsole").textContent = "复制"; }, 1600);
            });
        }
    });
}

document.addEventListener("DOMContentLoaded", function () {
    jcx_vBindEvents();
    jcx_vLoadConfig();
});
