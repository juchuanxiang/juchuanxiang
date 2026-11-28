/**
 * 鞠传祥 —— 语音识别页前端逻辑
 * 创建时间: 2026-11-28
 */

var jcx_sState = {
    base64: "",
    mime: "audio/wav",
    fileName: "recording.wav",
    bytes: 0,
    busy: false
};

var jcx_sRec = {
    recording: false,
    stream: null,
    ctx: null,
    source: null,
    node: null,
    chunks: [],
    sampleRate: 48000,
    startedAt: 0,
    timerId: null,
    maxTimerId: null
};

var JCX_AUDIO_MIME = {
    wav: "audio/wav",
    mp3: "audio/mpeg",
    m4a: "audio/mp4",
    aac: "audio/aac",
    ogg: "audio/ogg",
    webm: "audio/webm",
    flac: "audio/flac"
};

/**
 * 按 id 获取 DOM 元素
 * @param {string} id - 元素 id
 * @returns {HTMLElement}
 */
function jcx_sEl(id) {
    return document.getElementById(id);
}

/**
 * 把收发数据打印到页面控制台与浏览器控制台
 * @param {object} request - 发送给大模型的数据
 * @param {object} response - 接收自大模型的数据
 */
function jcx_sLog(request, response) {
    jcx_sEl("jcx_reqLog").textContent = JSON.stringify(request, null, 2);
    jcx_sEl("jcx_respLog").textContent = JSON.stringify(response, null, 2);
    jcx_sEl("jcx_consoleMode").textContent = "语音识别";
    console.groupCollapsed("%c[ASR] 发送给大模型的数据", "color:#2f5d46;font-weight:700");
    console.log(request);
    console.groupEnd();
    console.groupCollapsed("%c[ASR] 接收自大模型的数据", "color:#c8632c;font-weight:700");
    console.log(response);
    console.groupEnd();
}

/**
 * 读取语音识别配置并刷新状态
 */
function jcx_sLoadConfig() {
    fetch("./api/config")
        .then(function (jcx_res) { return jcx_res.json(); })
        .then(function (jcx_data) {
            var jcx_asr = jcx_data.asr || {};
            jcx_sEl("jcx_statusDot").className = "jcx_dot " + (jcx_asr.configured ? "jcx_dot_ok" : "jcx_dot_warn");
            jcx_sEl("jcx_statusText").textContent = jcx_asr.configured
                ? "已连接 · " + (jcx_asr.model || "语音模型")
                : "未配置 API KEY";
            jcx_sEl("jcx_asrBaseUrl").value = jcx_asr.baseUrl || "";
            jcx_sEl("jcx_asrModel").value = jcx_asr.model || "";
        })
        .catch(function () {
            jcx_sEl("jcx_statusText").textContent = "服务未启动：请运行 python server.py";
            jcx_sEl("jcx_statusDot").className = "jcx_dot jcx_dot_warn";
        });
}

/**
 * 把浮点采样重采样到目标采样率（线性插值）
 * @param {Float32Array} data - 原始采样
 * @param {number} from - 原采样率
 * @param {number} to - 目标采样率
 * @returns {Float32Array} 重采样结果
 */
function jcx_sResample(data, from, to) {
    if (from === to) {
        return data;
    }
    var jcx_ratio = from / to;
    var jcx_len = Math.round(data.length / jcx_ratio);
    var jcx_out = new Float32Array(jcx_len);
    for (var jcx_i = 0; jcx_i < jcx_len; jcx_i += 1) {
        var jcx_pos = jcx_i * jcx_ratio;
        var jcx_i0 = Math.floor(jcx_pos);
        var jcx_i1 = Math.min(jcx_i0 + 1, data.length - 1);
        var jcx_t = jcx_pos - jcx_i0;
        jcx_out[jcx_i] = data[jcx_i0] * (1 - jcx_t) + data[jcx_i1] * jcx_t;
    }
    return jcx_out;
}

/**
 * 把单声道浮点采样编码为 16 位 PCM WAV
 * @param {Float32Array} samples - 采样数据
 * @param {number} sampleRate - 采样率
 * @returns {ArrayBuffer} WAV 二进制数据
 */
function jcx_sEncodeWav(samples, sampleRate) {
    var jcx_buffer = new ArrayBuffer(44 + samples.length * 2);
    var jcx_view = new DataView(jcx_buffer);

    function jcx_writeStr(offset, text) {
        for (var jcx_i = 0; jcx_i < text.length; jcx_i += 1) {
            jcx_view.setUint8(offset + jcx_i, text.charCodeAt(jcx_i));
        }
    }

    jcx_writeStr(0, "RIFF");
    jcx_view.setUint32(4, 36 + samples.length * 2, true);
    jcx_writeStr(8, "WAVE");
    jcx_writeStr(12, "fmt ");
    jcx_view.setUint32(16, 16, true);
    jcx_view.setUint16(20, 1, true);
    jcx_view.setUint16(22, 1, true);
    jcx_view.setUint32(24, sampleRate, true);
    jcx_view.setUint32(28, sampleRate * 2, true);
    jcx_view.setUint16(32, 2, true);
    jcx_view.setUint16(34, 16, true);
    jcx_writeStr(36, "data");
    jcx_view.setUint32(40, samples.length * 2, true);

    for (var jcx_j = 0; jcx_j < samples.length; jcx_j += 1) {
        var jcx_v = Math.max(-1, Math.min(1, samples[jcx_j]));
        jcx_view.setInt16(44 + jcx_j * 2, jcx_v < 0 ? jcx_v * 0x8000 : jcx_v * 0x7fff, true);
    }
    return jcx_buffer;
}

/**
 * 开始录音：采集麦克风 PCM 数据
 */
function jcx_sStartRecord() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        jcx_sEl("jcx_recordTip").textContent = "当前浏览器不支持录音，请上传音频文件";
        return;
    }
    navigator.mediaDevices.getUserMedia({ audio: true })
        .then(function (jcx_stream) {
            var jcx_Ctx = window.AudioContext || window.webkitAudioContext;
            var jcx_ctx = new jcx_Ctx();
            var jcx_source = jcx_ctx.createMediaStreamSource(jcx_stream);
            var jcx_node = jcx_ctx.createScriptProcessor(4096, 1, 1);

            jcx_sRec.recording = true;
            jcx_sRec.stream = jcx_stream;
            jcx_sRec.ctx = jcx_ctx;
            jcx_sRec.source = jcx_source;
            jcx_sRec.node = jcx_node;
            jcx_sRec.chunks = [];
            jcx_sRec.sampleRate = jcx_ctx.sampleRate;
            jcx_sRec.startedAt = Date.now();

            jcx_node.onaudioprocess = function (jcx_e) {
                if (jcx_sRec.recording) {
                    jcx_sRec.chunks.push(new Float32Array(jcx_e.inputBuffer.getChannelData(0)));
                }
            };
            jcx_source.connect(jcx_node);
            jcx_node.connect(jcx_ctx.destination);

            jcx_sEl("jcx_recordBox").classList.add("jcx_recording");
            jcx_sEl("jcx_recordTip").textContent = "正在录音，再次点击结束";
            jcx_sEl("jcx_recognizeBtn").disabled = true;

            jcx_sRec.timerId = setInterval(function () {
                var jcx_sec = Math.floor((Date.now() - jcx_sRec.startedAt) / 1000);
                jcx_sEl("jcx_recordTimer").textContent =
                    String(Math.floor(jcx_sec / 60)).padStart(2, "0") + ":" + String(jcx_sec % 60).padStart(2, "0");
            }, 200);
            jcx_sRec.maxTimerId = setTimeout(jcx_sStopRecord, 60000);
        })
        .catch(function () {
            jcx_sEl("jcx_recordTip").textContent = "无法访问麦克风，请检查浏览器权限或改用上传音频";
        });
}

/**
 * 结束录音并生成 WAV 音频
 */
function jcx_sStopRecord() {
    if (!jcx_sRec.recording) {
        return;
    }
    jcx_sRec.recording = false;
    clearInterval(jcx_sRec.timerId);
    clearTimeout(jcx_sRec.maxTimerId);
    jcx_sEl("jcx_recordBox").classList.remove("jcx_recording");
    jcx_sEl("jcx_recordTip").textContent = "录音完成，可以开始识别";

    if (jcx_sRec.stream) {
        jcx_sRec.stream.getTracks().forEach(function (jcx_track) { jcx_track.stop(); });
    }
    if (jcx_sRec.node) {
        jcx_sRec.node.disconnect();
    }
    if (jcx_sRec.ctx) {
        jcx_sRec.ctx.close();
    }

    var jcx_total = jcx_sRec.chunks.reduce(function (jcx_sum, jcx_chunk) { return jcx_sum + jcx_chunk.length; }, 0);
    if (!jcx_total) {
        jcx_sEl("jcx_recordTip").textContent = "没有录到声音，请重试";
        return;
    }
    var jcx_all = new Float32Array(jcx_total);
    var jcx_offset = 0;
    jcx_sRec.chunks.forEach(function (jcx_chunk) {
        jcx_all.set(jcx_chunk, jcx_offset);
        jcx_offset += jcx_chunk.length;
    });

    var jcx_16k = jcx_sResample(jcx_all, jcx_sRec.sampleRate, 16000);
    var jcx_wav = jcx_sEncodeWav(jcx_16k, 16000);
    var jcx_blob = new Blob([jcx_wav], { type: "audio/wav" });
    jcx_sUseAudio(jcx_blob, "recording.wav", "audio/wav");
    jcx_sEl("jcx_recordMeta").textContent = "录音时长 " + (jcx_16k.length / 16000).toFixed(1) + " 秒";
}

/**
 * 把音频 Blob 转为 base64 并更新预览
 * @param {Blob} blob - 音频数据
 * @param {string} name - 文件名
 * @param {string} mime - MIME 类型
 */
function jcx_sUseAudio(blob, name, mime) {
    jcx_sEl("jcx_audioPlayer").src = URL.createObjectURL(blob);
    jcx_sEl("jcx_audioPlayer").hidden = false;

    var jcx_reader = new FileReader();
    jcx_reader.onload = function () {
        var jcx_dataUrl = String(jcx_reader.result);
        jcx_sState.base64 = jcx_dataUrl.split(",")[1] || "";
        jcx_sState.mime = mime;
        jcx_sState.fileName = name;
        jcx_sState.bytes = blob.size;
        jcx_sEl("jcx_audioMeta").textContent = name + " · " + (blob.size / 1024).toFixed(1) + " KB";
        jcx_sEl("jcx_recognizeBtn").disabled = false;
    };
    jcx_reader.readAsDataURL(blob);
}

/**
 * 处理上传的音频文件
 * @param {File} file - 音频文件
 */
function jcx_sHandleFile(file) {
    if (!file) {
        return;
    }
    var jcx_ext = (file.name.split(".").pop() || "").toLowerCase();
    var jcx_mime = JCX_AUDIO_MIME[jcx_ext] || file.type || "audio/wav";
    if (!JCX_AUDIO_MIME[jcx_ext] && !file.type) {
        jcx_sEl("jcx_audioMeta").textContent = "无法识别音频格式";
        return;
    }
    jcx_sUseAudio(file, file.name, jcx_mime);
    jcx_sEl("jcx_recordTip").textContent = "已选择音频文件，可以开始识别";
}

/**
 * 提交音频进行语音识别
 */
function jcx_sRecognize() {
    if (!jcx_sState.base64 || jcx_sState.busy) {
        return;
    }
    jcx_sState.busy = true;
    jcx_sEl("jcx_recognizeBtn").disabled = true;
    jcx_sEl("jcx_recognizeBtn").textContent = "识别中…";
    jcx_sEl("jcx_transcript").textContent = "正在请求语音识别模型，请稍候…";
    jcx_sEl("jcx_transcriptMeta").textContent = "";

    fetch("./api/asr", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            name: jcx_sState.fileName,
            mime: jcx_sState.mime,
            data: jcx_sState.base64
        })
    })
        .then(function (jcx_res) { return jcx_res.json(); })
        .then(function (jcx_data) {
            if (!jcx_data.ok) {
                throw new Error(jcx_data.error || "识别失败");
            }
            jcx_sEl("jcx_transcript").textContent = jcx_data.text;
            var jcx_usage = jcx_data.usage || {};
            jcx_sEl("jcx_transcriptMeta").textContent = "模型：" + jcx_data.model +
                (jcx_usage.seconds != null ? " · 音频时长：" + jcx_usage.seconds + " 秒" : "");
            jcx_sEl("jcx_copyText").hidden = false;
            jcx_sLog(jcx_data.request, jcx_data.response);
        })
        .catch(function (jcx_err) {
            jcx_sEl("jcx_transcript").textContent = "识别失败：" + jcx_err.message;
        })
        .then(function () {
            jcx_sState.busy = false;
            jcx_sEl("jcx_recognizeBtn").disabled = false;
            jcx_sEl("jcx_recognizeBtn").textContent = "开始识别";
        });
}

/**
 * 清空当前音频与识别结果
 */
function jcx_sReset() {
    jcx_sState.base64 = "";
    jcx_sState.bytes = 0;
    jcx_sEl("jcx_audioPlayer").hidden = true;
    jcx_sEl("jcx_audioPlayer").removeAttribute("src");
    jcx_sEl("jcx_audioMeta").textContent = "";
    jcx_sEl("jcx_recordMeta").textContent = "";
    jcx_sEl("jcx_recordTimer").textContent = "00:00";
    jcx_sEl("jcx_recordTip").textContent = "点击麦克风开始录音，最长 60 秒";
    jcx_sEl("jcx_recognizeBtn").disabled = true;
    jcx_sEl("jcx_transcript").textContent = "录一段语音或上传音频，点击「开始识别」，这里会显示转写出来的文字。";
    jcx_sEl("jcx_transcriptMeta").textContent = "";
    jcx_sEl("jcx_copyText").hidden = true;
}

/**
 * 绑定页面交互事件
 */
function jcx_sBindEvents() {
    var jcx_input = jcx_sEl("jcx_audioInput");

    jcx_sEl("jcx_recordBtn").addEventListener("click", function () {
        if (jcx_sRec.recording) {
            jcx_sStopRecord();
        } else {
            jcx_sStartRecord();
        }
    });

    jcx_sEl("jcx_pickAudio").addEventListener("click", function () { jcx_input.click(); });
    jcx_input.addEventListener("change", function (jcx_e) {
        jcx_sHandleFile(jcx_e.target.files[0]);
        jcx_input.value = "";
    });

    jcx_sEl("jcx_recognizeBtn").addEventListener("click", jcx_sRecognize);
    jcx_sEl("jcx_resetSpeechBtn").addEventListener("click", jcx_sReset);

    jcx_sEl("jcx_copyText").addEventListener("click", function () {
        if (navigator.clipboard) {
            navigator.clipboard.writeText(jcx_sEl("jcx_transcript").textContent).then(function () {
                jcx_sEl("jcx_copyText").textContent = "已复制";
                setTimeout(function () { jcx_sEl("jcx_copyText").textContent = "复制文字"; }, 1600);
            });
        }
    });

    jcx_sEl("jcx_loadConfig").addEventListener("click", function () {
        var jcx_box = jcx_sEl("jcx_config");
        jcx_box.hidden = !jcx_box.hidden;
    });

    jcx_sEl("jcx_saveConfig").addEventListener("click", function () {
        fetch("./api/config", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                asrBaseUrl: jcx_sEl("jcx_asrBaseUrl").value.trim(),
                asrModel: jcx_sEl("jcx_asrModel").value.trim(),
                asrApiKey: jcx_sEl("jcx_asrApiKey").value.trim()
            })
        })
            .then(function (jcx_res) { return jcx_res.json(); })
            .then(function () {
                jcx_sEl("jcx_asrApiKey").value = "";
                jcx_sEl("jcx_configTip").textContent = "已保存";
                jcx_sLoadConfig();
            });
    });

    jcx_sEl("jcx_clearConsole").addEventListener("click", function () {
        jcx_sEl("jcx_reqLog").textContent = "暂无数据";
        jcx_sEl("jcx_respLog").textContent = "暂无数据";
        jcx_sEl("jcx_consoleMode").textContent = "等待语音";
    });

    jcx_sEl("jcx_copyConsole").addEventListener("click", function () {
        var jcx_text = "【发送给大模型的数据】\n" + jcx_sEl("jcx_reqLog").textContent +
            "\n\n【接收自大模型的数据】\n" + jcx_sEl("jcx_respLog").textContent;
        if (navigator.clipboard) {
            navigator.clipboard.writeText(jcx_text).then(function () {
                jcx_sEl("jcx_copyConsole").textContent = "已复制";
                setTimeout(function () { jcx_sEl("jcx_copyConsole").textContent = "复制"; }, 1600);
            });
        }
    });
}

document.addEventListener("DOMContentLoaded", function () {
    jcx_sBindEvents();
    jcx_sLoadConfig();
});
