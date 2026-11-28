# -*- coding: utf-8 -*-
"""
作者: 鞠传祥
创建时间: 2026-11-28 21:20
使用模型: DeepSeek-V4.1-Flash
功能: 本地知识库（RAG）后端，负责文件解析、分块索引、关键词检索与大模型问答，并输出请求/响应日志。

运行方式：
    python server.py            # 默认 http://127.0.0.1:8000
可选环境变量：
    LLM_BASE_URL  OpenAI 兼容地址，默认 https://api.deepseek.com/v1
    LLM_API_KEY   大模型密钥，留空则使用本地检索模式
    LLM_MODEL     模型名，默认 deepseek-chat
"""

import base64
import io
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request
import zlib
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
STORE_PATH = os.path.join(DATA_DIR, "jcx_store.json")

SUPPORTED_EXT = {".txt", ".md", ".docx", ".doc", ".pptx", ".ppt", ".pdf"}
SUPPORTED_IMAGE = {"image/jpeg", "image/png", "image/webp", "image/gif"}


def jcx_load_dotenv():
    """读取同目录 .env 文件，把配置补充进环境变量（已存在的变量不覆盖）。"""
    jcx_path = os.path.join(BASE_DIR, ".env")
    if not os.path.exists(jcx_path):
        return
    with open(jcx_path, "r", encoding="utf-8") as jcx_f:
        for jcx_line in jcx_f:
            jcx_line = jcx_line.strip()
            if not jcx_line or jcx_line.startswith("#") or "=" not in jcx_line:
                continue
            jcx_key, jcx_val = jcx_line.split("=", 1)
            os.environ.setdefault(jcx_key.strip(), jcx_val.strip())


jcx_load_dotenv()

LLM_CONFIG = {
    "baseUrl": os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1"),
    "apiKey": os.environ.get("LLM_API_KEY", ""),
    "model": os.environ.get("LLM_MODEL", "deepseek-chat"),
}

# 图像识别配置：复用已有密钥所在的服务商，默认使用其视觉模型
VISION_CONFIG = {
    "baseUrl": os.environ.get("VISION_BASE_URL", "https://api.siliconflow.cn/v1"),
    "apiKey": os.environ.get("VISION_API_KEY", ""),
    "model": os.environ.get("VISION_MODEL", "Qwen/Qwen3-VL-8B-Instruct"),
}

# 语音识别配置：七牛 Qwen-Audio-3.0-ASR-Flash
ASR_CONFIG = {
    "baseUrl": os.environ.get("ASR_BASE_URL", "https://api.qnaigc.com/v1"),
    "apiKey": os.environ.get("ASR_API_KEY", ""),
    "model": os.environ.get("ASR_MODEL", "qwen-audio-3.0-asr-flash"),
}

SUPPORTED_AUDIO = {
    "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/wave": ".wav",
    "audio/mpeg": ".mp3", "audio/mp3": ".mp3",
    "audio/mp4": ".m4a", "audio/x-m4a": ".m4a", "audio/aac": ".aac",
    "audio/ogg": ".ogg", "audio/webm": ".webm", "audio/flac": ".flac",
}

# 内存索引
JCX_CHUNKS = []
JCX_DF = {}
JCX_AVGDL = 0.0
JCX_STORE = {"documents": []}


def jcx_now():
    """返回本地时间字符串，用于日志与文件记录。"""
    return time.strftime("%Y-%m-%d %H:%M:%S")


def jcx_log(title, payload=None):
    """在服务端控制台打印带分隔线的调试信息。"""
    print("\n" + "=" * 78, flush=True)
    print("[{}] {}".format(jcx_now(), title), flush=True)
    if payload is not None:
        if isinstance(payload, str):
            print(payload, flush=True)
        else:
            print(json.dumps(payload, ensure_ascii=False, indent=2), flush=True)
    print("=" * 78, flush=True)


# ---------------------------------------------------------------------------
# 存储
# ---------------------------------------------------------------------------
def jcx_load_store():
    """从 data/jcx_store.json 读取已入库文档，服务重启后仍可恢复知识库。"""
    global JCX_STORE
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    if os.path.exists(STORE_PATH):
        try:
            with open(STORE_PATH, "r", encoding="utf-8") as jcx_f:
                JCX_STORE = json.load(jcx_f)
        except Exception as jcx_e:
            print("[warn] 知识库读取失败：{}".format(jcx_e), flush=True)
            JCX_STORE = {"documents": []}
    if "documents" not in JCX_STORE:
        JCX_STORE["documents"] = []
    jcx_rebuild_index()


def jcx_save_store():
    """把当前知识库写入磁盘。"""
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(STORE_PATH, "w", encoding="utf-8") as jcx_f:
        json.dump(JCX_STORE, jcx_f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# 文本解析
# ---------------------------------------------------------------------------
def jcx_clean_text(text):
    """统一空白字符，清理解析产生的多余空行。"""
    jcx_text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    jcx_text = re.sub(r"[ \t\u00a0]+", " ", jcx_text)
    jcx_text = re.sub(r"\n{3,}", "\n\n", jcx_text)
    return jcx_text.strip()


def jcx_xml_text(xml_bytes):
    """从 OOXML 片段中提取文字，保留段落换行。"""
    jcx_s = xml_bytes.decode("utf-8", errors="ignore")
    jcx_s = re.sub(r"<w:p[ >]", "\n<w:p ", jcx_s)
    jcx_s = re.sub(r"<a:p>", "\n<a:p>", jcx_s)
    jcx_s = re.sub(r"<[^>]+>", "", jcx_s)
    return jcx_clean_text(jcx_s)


def jcx_extract_docx(data):
    """解析 Word（.docx）正文：解压后读取 word/document.xml。"""
    with zipfile.ZipFile(jcx_io(data)) as jcx_z:
        jcx_parts = [jcx_n for jcx_n in jcx_z.namelist() if jcx_n == "word/document.xml"]
        if not jcx_parts:
            raise ValueError("docx 缺少 word/document.xml")
        return jcx_xml_text(jcx_z.read("word/document.xml"))


def jcx_extract_pptx(data):
    """解析 PowerPoint（.pptx）：按页码顺序汇总每页 a:t 文本。"""
    jcx_texts = []
    with zipfile.ZipFile(jcx_io(data)) as jcx_z:
        jcx_slides = [
            jcx_n
            for jcx_n in jcx_z.namelist()
            if re.match(r"ppt/slides/slide\d+\.xml$", jcx_n)
        ]
        jcx_slides.sort(key=lambda jcx_n: int(re.search(r"(\d+)\.xml$", jcx_n).group(1)))
        for jcx_i, jcx_name in enumerate(jcx_slides, start=1):
            jcx_xml = jcx_z.read(jcx_name).decode("utf-8", errors="ignore")
            jcx_lines = re.findall(r"<a:t>(.*?)</a:t>", jcx_xml, flags=re.S)
            if jcx_lines:
                jcx_texts.append("第 {} 页\n{}".format(jcx_i, " ".join(jcx_lines)))
    if not jcx_texts:
        raise ValueError("pptx 中没有可提取的文字")
    return jcx_clean_text("\n\n".join(jcx_texts))


def jcx_io(data):
    """把 bytes 包装为 zipfile 可读取的内存文件。"""
    return io.BytesIO(data)


def jcx_pdf_decode_stream(raw):
    """尝试解压 PDF 内容流（FlateDecode）。"""
    try:
        return zlib.decompress(raw)
    except Exception:
        return raw


def jcx_pdf_text_from_content(content):
    """从 PDF 内容流里提取 Tj / TJ 的字符串字面量。"""
    jcx_out = []
    for jcx_m in re.finditer(rb"\((?:\\.|[^\\()])*\)", content):
        jcx_raw = jcx_m.group(0)[1:-1]
        jcx_raw = re.sub(rb"\\([nrtbf()\\])", lambda jcx_x: {
            b"n": b"\n", b"r": b"\n", b"t": b"\t", b"b": b"\b",
            b"f": b"\f", b"(": b"(", b")": b")", b"\\": b"\\",
        }.get(jcx_x.group(1), jcx_x.group(1)), jcx_raw)
        try:
            jcx_out.append(jcx_raw.decode("utf-8"))
        except UnicodeDecodeError:
            jcx_out.append(jcx_raw.decode("latin-1", errors="ignore"))
    return " ".join(jcx_out)


def jcx_extract_pdf(data):
    """解析 PDF：优先使用 pypdf，缺失时回退到内置内容流提取。"""
    try:
        from pypdf import PdfReader  # type: ignore

        jcx_reader = PdfReader(jcx_io(data))
        jcx_pages = [(jcx_p.extract_text() or "") for jcx_p in jcx_reader.pages]
        jcx_text = jcx_clean_text("\n\n".join(jcx_pages))
        if jcx_text:
            return jcx_text
    except Exception:
        pass

    jcx_chunks = []
    for jcx_m in re.finditer(rb"stream\r?\n", data):
        jcx_start = jcx_m.end()
        jcx_end = data.find(b"endstream", jcx_start)
        if jcx_end == -1:
            continue
        jcx_stream = jcx_pdf_decode_stream(data[jcx_start:jcx_end])
        if b"Tj" not in jcx_stream and b"TJ" not in jcx_stream:
            continue
        jcx_chunks.append(jcx_pdf_text_from_content(jcx_stream))
    return jcx_clean_text("\n".join(jcx_chunks))


def jcx_extract_legacy_doc(data):
    """尽力解析旧版 .doc：抽取 UTF-16LE 可读片段，并提示格式限制。"""
    jcx_text = data.decode("utf-16-le", errors="ignore")
    jcx_text = "".join(jcx_ch if jcx_ch.isprintable() or jcx_ch in "\n\t" else " " for jcx_ch in jcx_text)
    jcx_text = jcx_clean_text(jcx_text)
    jcx_han = len(re.findall(r"[\u4e00-\u9fff]", jcx_text))
    if jcx_han < 10:
        raise ValueError("旧版 .doc 无法可靠解析，请另存为 .docx 后上传")
    return jcx_text


def jcx_extract_legacy_ppt(data):
    """尽力解析旧版 .ppt：同样按 UTF-16LE 抽取可读文字。"""
    jcx_text = data.decode("utf-16-le", errors="ignore")
    jcx_text = "".join(jcx_ch if jcx_ch.isprintable() or jcx_ch in "\n\t" else " " for jcx_ch in jcx_text)
    jcx_text = jcx_clean_text(jcx_text)
    jcx_han = len(re.findall(r"[\u4e00-\u9fff]", jcx_text))
    if jcx_han < 10:
        raise ValueError("旧版 .ppt 无法可靠解析，请另存为 .pptx 后上传")
    return jcx_text


def jcx_extract(filename, data):
    """按扩展名分发到对应解析器，返回纯文本。"""
    jcx_ext = os.path.splitext(filename)[1].lower()
    if jcx_ext in (".txt", ".md"):
        for jcx_enc in ("utf-8", "utf-8-sig", "gb18030"):
            try:
                return jcx_clean_text(data.decode(jcx_enc))
            except UnicodeDecodeError:
                continue
        return jcx_clean_text(data.decode("utf-8", errors="ignore"))
    if jcx_ext == ".docx":
        return jcx_extract_docx(data)
    if jcx_ext == ".pptx":
        return jcx_extract_pptx(data)
    if jcx_ext == ".pdf":
        return jcx_extract_pdf(data)
    if jcx_ext == ".doc":
        return jcx_extract_legacy_doc(data)
    if jcx_ext == ".ppt":
        return jcx_extract_legacy_ppt(data)
    raise ValueError("暂不支持的文件类型：{}".format(jcx_ext or "未知"))


# ---------------------------------------------------------------------------
# 分块与检索
# ---------------------------------------------------------------------------
def jcx_chunk_text(text, size=420, overlap=80):
    """按段落聚合成约 420 字的知识片段，相邻片段保留 80 字重叠。"""
    jcx_paras = [jcx_p.strip() for jcx_p in re.split(r"\n\s*\n", text) if jcx_p.strip()]
    jcx_chunks = []
    jcx_buf = ""
    for jcx_p in jcx_paras:
        if len(jcx_p) > size:
            if jcx_buf:
                jcx_chunks.append(jcx_buf)
                jcx_buf = ""
            for jcx_i in range(0, len(jcx_p), size - overlap):
                jcx_chunks.append(jcx_p[jcx_i:jcx_i + size])
            continue
        if len(jcx_buf) + len(jcx_p) + 1 > size and jcx_buf:
            jcx_chunks.append(jcx_buf)
            jcx_buf = jcx_buf[-overlap:] + "\n" + jcx_p
        else:
            jcx_buf = (jcx_buf + "\n" + jcx_p).strip()
    if jcx_buf:
        jcx_chunks.append(jcx_buf)
    return jcx_chunks or [text[:size]]


def jcx_tokenize(text):
    """中文按二元组、英文按单词切分，用于 BM25 关键词检索。"""
    jcx_low = text.lower()
    jcx_tokens = re.findall(r"[a-z0-9_]+", jcx_low)
    for jcx_run in re.findall(r"[\u4e00-\u9fff]+", jcx_low):
        if len(jcx_run) == 1:
            jcx_tokens.append(jcx_run)
        else:
            jcx_tokens.extend(jcx_run[jcx_i:jcx_i + 2] for jcx_i in range(len(jcx_run) - 1))
    return jcx_tokens


def jcx_rebuild_index():
    """根据已入库文档重建内存 BM25 索引。"""
    global JCX_CHUNKS, JCX_DF, JCX_AVGDL
    JCX_CHUNKS = []
    jcx_df = {}
    jcx_total = 0
    for jcx_doc in JCX_STORE["documents"]:
        for jcx_i, jcx_text in enumerate(jcx_doc.get("chunks", [])):
            jcx_toks = jcx_tokenize(jcx_text)
            jcx_tf = {}
            for jcx_t in jcx_toks:
                jcx_tf[jcx_t] = jcx_tf.get(jcx_t, 0) + 1
            for jcx_t in jcx_tf:
                jcx_df[jcx_t] = jcx_df.get(jcx_t, 0) + 1
            JCX_CHUNKS.append({
                "docId": jcx_doc["id"],
                "docName": jcx_doc["name"],
                "chunkId": jcx_i,
                "text": jcx_text,
                "tf": jcx_tf,
                "dl": len(jcx_toks),
            })
            jcx_total += len(jcx_toks)
    JCX_DF = jcx_df
    JCX_AVGDL = (jcx_total / len(JCX_CHUNKS)) if JCX_CHUNKS else 0.0


def jcx_search(question, top_k=4):
    """BM25 检索，返回与问题最相关的知识片段。"""
    jcx_q = jcx_tokenize(question)
    if not JCX_CHUNKS or not jcx_q:
        return []
    jcx_n = len(JCX_CHUNKS)
    jcx_k1, jcx_b = 1.5, 0.75
    jcx_scored = []
    for jcx_chunk in JCX_CHUNKS:
        jcx_score = 0.0
        for jcx_t in set(jcx_q):
            if jcx_t not in jcx_chunk["tf"]:
                continue
            jcx_dfv = JCX_DF.get(jcx_t, 0)
            jcx_idf = math.log(1 + (jcx_n - jcx_dfv + 0.5) / (jcx_dfv + 0.5))
            jcx_tf = jcx_chunk["tf"][jcx_t]
            jcx_norm = jcx_k1 * (1 - jcx_b + jcx_b * jcx_chunk["dl"] / (JCX_AVGDL or 1))
            jcx_score += jcx_idf * jcx_tf * (jcx_k1 + 1) / (jcx_tf + jcx_norm)
        if jcx_score > 0:
            jcx_scored.append((jcx_score, jcx_chunk))
    jcx_scored.sort(key=lambda jcx_x: jcx_x[0], reverse=True)
    jcx_top = jcx_scored[:top_k]
    jcx_max = jcx_top[0][0] if jcx_top else 1.0
    return [
        {
            "docName": jcx_c["docName"],
            "chunkId": jcx_c["chunkId"],
            "text": jcx_c["text"],
            "score": round(jcx_s / jcx_max, 4),
        }
        for jcx_s, jcx_c in jcx_top
    ]


# ---------------------------------------------------------------------------
# 大模型调用
# ---------------------------------------------------------------------------
def jcx_build_messages(question, sources):
    """拼装发送给大模型的 system / user 消息。"""
    jcx_ctx = []
    for jcx_i, jcx_s in enumerate(sources, start=1):
        jcx_ctx.append("[{}] 《{}》第 {} 段\n{}".format(jcx_i, jcx_s["docName"], jcx_s["chunkId"] + 1, jcx_s["text"]))
    jcx_context = "\n\n".join(jcx_ctx) if jcx_ctx else "（知识库为空，没有检索到内容）"
    return [
        {
            "role": "system",
            "content": (
                "你是「鞠传祥智能客服」，只依据提供的知识库片段回答问题。"
                "如果片段中没有答案，要明确说明“知识库中暂未找到相关信息”，不要编造。"
                "回答使用简体中文，条理清晰，必要时分点说明。"
            ),
        },
        {
            "role": "user",
            "content": "【知识库片段】\n{}\n\n【用户问题】\n{}".format(jcx_context, question),
        },
    ]


def jcx_call_llm(messages):
    """调用 OpenAI 兼容的 /chat/completions 接口，并打印收发数据。"""
    jcx_base = LLM_CONFIG["baseUrl"].rstrip("/")
    jcx_payload = {
        "model": LLM_CONFIG["model"],
        "messages": messages,
        "temperature": 0.2,
        "stream": False,
    }
    jcx_url = jcx_base + "/chat/completions"
    jcx_log("发送给大模型的数据 → {}".format(jcx_url), jcx_payload)

    jcx_req = urllib.request.Request(
        jcx_url,
        data=json.dumps(jcx_payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer {}".format(LLM_CONFIG["apiKey"]),
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(jcx_req, timeout=90) as jcx_resp:
            jcx_body = jcx_resp.read().decode("utf-8", errors="ignore")
        jcx_data = json.loads(jcx_body)
        jcx_log("接收自大模型的数据", jcx_data)
        jcx_answer = jcx_data.get("choices", [{}])[0].get("message", {}).get("content", "")
        return jcx_answer, jcx_data
    except urllib.error.HTTPError as jcx_e:
        jcx_body = jcx_e.read().decode("utf-8", errors="ignore")
        jcx_log("大模型返回 HTTP 错误 {}".format(jcx_e.code), jcx_body)
        raise RuntimeError("大模型接口返回 {}：{}".format(jcx_e.code, jcx_body[:300]))
    except Exception as jcx_e:
        jcx_log("大模型调用失败", str(jcx_e))
        raise


def jcx_local_answer(question, sources):
    """未配置密钥时的本地检索回答，同时返回将发送给大模型的请求体。"""
    if not sources:
        return "知识库中暂未找到相关信息。请先上传 PDF / TXT / DOCX / PPTX 文件，或换一种问法。"
    jcx_lines = ["（本地检索模式：未配置大模型 API KEY，以下为知识库命中的原文）", ""]
    for jcx_i, jcx_s in enumerate(sources[:3], start=1):
        jcx_lines.append("{}. 《{}》第 {} 段（相关度 {}）".format(
            jcx_i, jcx_s["docName"], jcx_s["chunkId"] + 1, jcx_s["score"]))
        jcx_lines.append(jcx_s["text"][:300])
        jcx_lines.append("")
    return "\n".join(jcx_lines).strip()


def jcx_vision_describe(image_b64, mime, prompt):
    """调用多模态模型描述图片；控制台输出收发数据，图片 base64 做截断展示。"""
    jcx_base = VISION_CONFIG["baseUrl"].rstrip("/")
    jcx_data_uri = "data:{};base64,{}".format(mime, image_b64)
    jcx_messages = [
        {
            "role": "system",
            "content": "你是一名图像描述助手。请用简体中文准确、具体地描述图片，"
                       "包括主体、场景、颜色、文字（如果可辨认）与可能的用途，不要编造看不清的细节。",
        },
        {
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": jcx_data_uri}},
            ],
        },
    ]
    jcx_payload = {
        "model": VISION_CONFIG["model"],
        "messages": jcx_messages,
        "temperature": 0.3,
        "max_tokens": 800,
        "stream": False,
    }
    jcx_show = json.loads(json.dumps(jcx_payload))
    jcx_show["messages"][1]["content"][1]["image_url"]["url"] = (
        "data:{};base64,<省略 {} 个字符的图片数据>".format(mime, len(image_b64))
    )
    jcx_url = jcx_base + "/chat/completions"
    jcx_log("发送给大模型的数据（图像识别）→ {}".format(jcx_url), jcx_show)

    jcx_req = urllib.request.Request(
        jcx_url,
        data=json.dumps(jcx_payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer {}".format(VISION_CONFIG["apiKey"]),
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(jcx_req, timeout=120) as jcx_resp:
            jcx_body = jcx_resp.read().decode("utf-8", errors="ignore")
        jcx_data = json.loads(jcx_body)
        jcx_log("接收自大模型的数据（图像识别）", jcx_data)
        jcx_text = jcx_data.get("choices", [{}])[0].get("message", {}).get("content", "")
        if not jcx_text:
            raise RuntimeError("模型没有返回描述内容")
        return jcx_text, jcx_data, jcx_show
    except urllib.error.HTTPError as jcx_e:
        jcx_body = jcx_e.read().decode("utf-8", errors="ignore")
        jcx_log("图像识别接口 HTTP 错误 {}".format(jcx_e.code), jcx_body)
        raise RuntimeError("图像识别接口返回 {}：{}".format(jcx_e.code, jcx_body[:300]))
    except Exception as jcx_e:
        jcx_log("图像识别调用失败", str(jcx_e))
        raise RuntimeError("无法连接图像识别服务：{}".format(jcx_e))


def jcx_asr_transcribe(filename, mime, raw):
    """把音频以 multipart 形式提交到七牛语音识别接口，返回识别结果。"""
    jcx_url = ASR_CONFIG["baseUrl"].rstrip("/") + "/audio/transcriptions"
    jcx_boundary = "----jcxasr{}".format(int(time.time() * 1000))
    jcx_head = (
        "--{b}\r\n"
        'Content-Disposition: form-data; name="model"\r\n\r\n'
        "{m}\r\n"
        "--{b}\r\n"
        'Content-Disposition: form-data; name="file"; filename="{f}"\r\n'
        "Content-Type: {t}\r\n\r\n"
    ).format(b=jcx_boundary, m=ASR_CONFIG["model"], f=filename, t=mime)
    jcx_body = (
        jcx_head.encode("utf-8") + raw +
        "\r\n--{}--\r\n".format(jcx_boundary).encode("utf-8")
    )
    jcx_log("发送给大模型的数据（语音识别）→ {}".format(jcx_url), {
        "model": ASR_CONFIG["model"],
        "file": filename,
        "mime": mime,
        "bytes": len(raw),
        "note": "二进制音频以 multipart/form-data 发送，此处只展示元信息",
    })

    jcx_req = urllib.request.Request(
        jcx_url,
        data=jcx_body,
        headers={
            "Content-Type": "multipart/form-data; boundary=" + jcx_boundary,
            "Authorization": "Bearer {}".format(ASR_CONFIG["apiKey"]),
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(jcx_req, timeout=180) as jcx_resp:
            jcx_text_body = jcx_resp.read().decode("utf-8", errors="ignore")
        jcx_data = json.loads(jcx_text_body)
        jcx_log("接收自大模型的数据（语音识别）", jcx_data)
        return jcx_data
    except urllib.error.HTTPError as jcx_e:
        jcx_err_body = jcx_e.read().decode("utf-8", errors="ignore")
        jcx_log("语音识别接口 HTTP 错误 {}".format(jcx_e.code), jcx_err_body)
        raise RuntimeError("语音识别接口返回 {}：{}".format(jcx_e.code, jcx_err_body[:300]))
    except Exception as jcx_e:
        jcx_log("语音识别调用失败", str(jcx_e))
        raise RuntimeError("无法连接语音识别服务：{}".format(jcx_e))


# ---------------------------------------------------------------------------
# 入库
# ---------------------------------------------------------------------------
def jcx_ingest(name, raw):
    """解析单个文件并写入知识库，返回文档信息；解析失败抛出异常。"""
    jcx_ext = os.path.splitext(name)[1].lower()
    if jcx_ext not in SUPPORTED_EXT:
        raise ValueError("暂不支持该格式，支持 PDF / TXT / MD / DOCX / PPTX")
    jcx_text = jcx_extract(name, raw)
    if len(jcx_text) < 10:
        raise ValueError("解析到的文字过少，可能是扫描件或空文件")

    jcx_id = "doc_{}".format(int(time.time() * 1000))
    jcx_chunks = jcx_chunk_text(jcx_text)
    jcx_doc = {
        "id": jcx_id,
        "name": name,
        "ext": jcx_ext,
        "size": len(raw),
        "chars": len(jcx_text),
        "chunks": jcx_chunks,
        "createdAt": jcx_now(),
    }
    JCX_STORE["documents"].append(jcx_doc)
    jcx_save_store()
    jcx_rebuild_index()
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    with open(os.path.join(UPLOAD_DIR, jcx_id + jcx_ext), "wb") as jcx_f:
        jcx_f.write(raw)

    jcx_log("知识库新增文档", {
        "name": name,
        "chars": len(jcx_text),
        "chunks": len(jcx_chunks),
        "preview": jcx_text[:200],
    })
    return jcx_doc


# ---------------------------------------------------------------------------
# HTTP 服务
# ---------------------------------------------------------------------------
class JcxHandler(BaseHTTPRequestHandler):
    """静态页面与知识库 API 的路由处理器。"""

    server_version = "JcxRag/1.0"

    def jcx_json(self, obj, code=200):
        """返回 JSON 响应。"""
        jcx_body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(jcx_body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(jcx_body)

    def jcx_file(self, path):
        """返回静态文件。"""
        if not os.path.isfile(path):
            self.jcx_json({"ok": False, "error": "文件不存在"}, 404)
            return
        jcx_ext = os.path.splitext(path)[1].lower()
        jcx_types = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".json": "application/json; charset=utf-8",
            ".svg": "image/svg+xml",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".mp4": "video/mp4",
        }
        with open(path, "rb") as jcx_f:
            jcx_data = jcx_f.read()
        self.send_response(200)
        self.send_header("Content-Type", jcx_types.get(jcx_ext, "application/octet-stream"))
        self.send_header("Content-Length", str(len(jcx_data)))
        self.end_headers()
        self.wfile.write(jcx_data)

    def jcx_body(self):
        """读取并解析请求体 JSON。"""
        jcx_len = int(self.headers.get("Content-Length") or 0)
        if not jcx_len:
            return {}
        return json.loads(self.rfile.read(jcx_len).decode("utf-8"))

    def do_GET(self):
        jcx_path = unquote(urlparse(self.path).path)
        if jcx_path in ("/", "/index.html"):
            self.jcx_file(os.path.join(BASE_DIR, "index.html"))
            return
        if jcx_path == "/api/documents":
            jcx_docs = [
                {
                    "id": jcx_d["id"],
                    "name": jcx_d["name"],
                    "ext": jcx_d["ext"],
                    "size": jcx_d["size"],
                    "chars": jcx_d["chars"],
                    "chunks": len(jcx_d["chunks"]),
                    "createdAt": jcx_d["createdAt"],
                }
                for jcx_d in JCX_STORE["documents"]
            ]
            self.jcx_json({
                "ok": True,
                "documents": jcx_docs,
                "chunkTotal": len(JCX_CHUNKS),
                "llm": {
                    "baseUrl": LLM_CONFIG["baseUrl"],
                    "model": LLM_CONFIG["model"],
                    "configured": bool(LLM_CONFIG["apiKey"]),
                },
            })
            return
        if jcx_path == "/api/config":
            self.jcx_json({
                "ok": True,
                "baseUrl": LLM_CONFIG["baseUrl"],
                "model": LLM_CONFIG["model"],
                "configured": bool(LLM_CONFIG["apiKey"]),
                "vision": {
                    "baseUrl": VISION_CONFIG["baseUrl"],
                    "model": VISION_CONFIG["model"],
                    "configured": bool(VISION_CONFIG["apiKey"]),
                },
                "asr": {
                    "baseUrl": ASR_CONFIG["baseUrl"],
                    "model": ASR_CONFIG["model"],
                    "configured": bool(ASR_CONFIG["apiKey"]),
                },
            })
            return
        jcx_file_path = os.path.normpath(os.path.join(BASE_DIR, jcx_path.lstrip("/")))
        if not jcx_file_path.startswith(BASE_DIR):
            self.jcx_json({"ok": False, "error": "非法路径"}, 403)
            return
        self.jcx_file(jcx_file_path)

    def do_POST(self):
        jcx_path = unquote(urlparse(self.path).path)
        try:
            jcx_data = self.jcx_body()
        except Exception:
            self.jcx_json({"ok": False, "error": "请求体不是合法 JSON"}, 400)
            return

        if jcx_path == "/api/upload":
            self.jcx_upload(jcx_data)
        elif jcx_path == "/api/delete":
            self.jcx_delete(jcx_data)
        elif jcx_path == "/api/ask":
            self.jcx_ask(jcx_data)
        elif jcx_path == "/api/config":
            jcx_set_config(jcx_data)
            self.jcx_json({"ok": True, "configured": bool(LLM_CONFIG["apiKey"])})
        elif jcx_path == "/api/seed":
            self.jcx_seed()
        elif jcx_path == "/api/vision":
            self.jcx_vision(jcx_data)
        elif jcx_path == "/api/asr":
            self.jcx_asr(jcx_data)
        else:
            self.jcx_json({"ok": False, "error": "未知接口"}, 404)

    def jcx_upload(self, data):
        """接收 base64 文件，解析入库并返回结果。"""
        jcx_name = (data.get("name") or "").strip()
        jcx_b64 = data.get("data") or ""
        if not jcx_name or not jcx_b64:
            self.jcx_json({"ok": False, "error": "缺少文件名或文件内容"}, 400)
            return
        try:
            jcx_bytes = base64.b64decode(jcx_b64)
        except Exception:
            self.jcx_json({"ok": False, "error": "文件内容解码失败"}, 400)
            return
        try:
            jcx_doc = jcx_ingest(jcx_name, jcx_bytes)
        except Exception as jcx_e:
            self.jcx_json({"ok": False, "error": str(jcx_e)}, 400)
            return
        self.jcx_json({"ok": True, "document": {
            "id": jcx_doc["id"],
            "name": jcx_doc["name"],
            "ext": jcx_doc["ext"],
            "size": jcx_doc["size"],
            "chars": jcx_doc["chars"],
            "chunks": len(jcx_doc["chunks"]),
            "createdAt": jcx_doc["createdAt"],
        }})

    def jcx_seed(self):
        """把 samples 目录中的示例知识库文件一次性导入。"""
        jcx_dir = os.path.join(BASE_DIR, "samples")
        if not os.path.isdir(jcx_dir):
            self.jcx_json({"ok": False, "error": "samples 目录不存在"}, 404)
            return
        jcx_imported = []
        jcx_errors = []
        for jcx_name in sorted(os.listdir(jcx_dir)):
            if os.path.splitext(jcx_name)[1].lower() not in SUPPORTED_EXT:
                continue
            if any(jcx_d["name"] == jcx_name for jcx_d in JCX_STORE["documents"]):
                continue
            try:
                with open(os.path.join(jcx_dir, jcx_name), "rb") as jcx_f:
                    jcx_ingest(jcx_name, jcx_f.read())
                jcx_imported.append(jcx_name)
            except Exception as jcx_e:
                jcx_errors.append("{}：{}".format(jcx_name, jcx_e))
        self.jcx_json({"ok": True, "imported": jcx_imported, "errors": jcx_errors})

    def jcx_vision(self, data):
        """接收图片，调用已配置的视觉模型返回图片描述。"""
        if not VISION_CONFIG["apiKey"]:
            self.jcx_json({"ok": False, "error": "尚未配置图像识别 API KEY，请先在页面右上角填写"}, 400)
            return
        jcx_image = (data.get("image") or "").strip()
        jcx_mime = (data.get("mime") or "image/jpeg").lower()
        if jcx_image.startswith("data:"):
            jcx_head, _, jcx_image = jcx_image.partition(",")
            if ";" in jcx_head:
                jcx_mime = jcx_head[5:].split(";")[0] or jcx_mime
        if not jcx_image:
            self.jcx_json({"ok": False, "error": "缺少图片数据"}, 400)
            return
        if jcx_mime not in SUPPORTED_IMAGE:
            self.jcx_json({"ok": False, "error": "仅支持 JPG / PNG / WEBP / GIF 图片"}, 400)
            return
        try:
            jcx_raw_bytes = base64.b64decode(jcx_image)
        except Exception:
            self.jcx_json({"ok": False, "error": "图片数据解码失败"}, 400)
            return
        if len(jcx_raw_bytes) > 8 * 1024 * 1024:
            self.jcx_json({"ok": False, "error": "图片超过 8MB，请压缩后重试"}, 400)
            return

        jcx_prompt = (data.get("prompt") or "").strip() or \
            "请详细描述这张图片的内容，包括主体、场景、颜色和可能的用途。"
        try:
            jcx_text, jcx_resp, jcx_show = jcx_vision_describe(jcx_image, jcx_mime, jcx_prompt)
        except Exception as jcx_e:
            self.jcx_json({"ok": False, "error": str(jcx_e)}, 502)
            return
        self.jcx_json({
            "ok": True,
            "description": jcx_text,
            "model": VISION_CONFIG["model"],
            "usage": jcx_resp.get("usage", {}),
            "request": jcx_show,
            "response": jcx_resp,
        })

    def jcx_asr(self, data):
        """接收音频文件，调用七牛 Qwen-Audio-3.0-ASR-Flash 返回识别文字。"""
        if not ASR_CONFIG["apiKey"]:
            self.jcx_json({"ok": False, "error": "尚未配置语音识别 API KEY，请先在页面右上角填写"}, 400)
            return
        jcx_name = (data.get("name") or "audio.wav").strip()
        jcx_mime = (data.get("mime") or "audio/wav").lower()
        jcx_b64 = (data.get("data") or "").strip()
        if not jcx_b64:
            self.jcx_json({"ok": False, "error": "缺少音频数据"}, 400)
            return
        if jcx_mime not in SUPPORTED_AUDIO:
            self.jcx_json({"ok": False, "error": "仅支持 WAV / MP3 / M4A / AAC / OGG / WEBM / FLAC 音频"}, 400)
            return
        try:
            jcx_raw = base64.b64decode(jcx_b64)
        except Exception:
            self.jcx_json({"ok": False, "error": "音频数据解码失败"}, 400)
            return
        if len(jcx_raw) > 10 * 1024 * 1024:
            self.jcx_json({"ok": False, "error": "音频超过 10MB，请缩短录音时长"}, 400)
            return
        jcx_upload_name = "audio" + SUPPORTED_AUDIO[jcx_mime]
        try:
            jcx_result = jcx_asr_transcribe(jcx_upload_name, jcx_mime, jcx_raw)
        except Exception as jcx_e:
            self.jcx_json({"ok": False, "error": str(jcx_e)}, 502)
            return
        jcx_text = jcx_result.get("text") or jcx_result.get("result") or ""
        if not jcx_text:
            self.jcx_json({"ok": False, "error": "没有识别到有效文字，请确认音频中有清晰人声"}, 502)
            return
        self.jcx_json({
            "ok": True,
            "text": jcx_text,
            "model": jcx_result.get("model") or ASR_CONFIG["model"],
            "usage": jcx_result.get("usage", {}),
            "request": {
                "url": ASR_CONFIG["baseUrl"].rstrip("/") + "/audio/transcriptions",
                "model": ASR_CONFIG["model"],
                "fileName": jcx_name,
                "mime": jcx_mime,
                "bytes": len(jcx_raw),
            },
            "response": jcx_result,
        })

    def jcx_delete(self, data):
        """从知识库删除文档并重建索引。"""
        jcx_id = data.get("id")
        jcx_before = len(JCX_STORE["documents"])
        JCX_STORE["documents"] = [jcx_d for jcx_d in JCX_STORE["documents"] if jcx_d["id"] != jcx_id]
        if len(JCX_STORE["documents"]) == jcx_before:
            self.jcx_json({"ok": False, "error": "文档不存在"}, 404)
            return
        jcx_save_store()
        jcx_rebuild_index()
        for jcx_f in os.listdir(UPLOAD_DIR):
            if jcx_f.startswith(jcx_id):
                try:
                    os.remove(os.path.join(UPLOAD_DIR, jcx_f))
                except OSError:
                    pass
        self.jcx_json({"ok": True})

    def jcx_ask(self, data):
        """检索知识库并调用大模型生成回答。"""
        jcx_question = (data.get("question") or "").strip()
        if not jcx_question:
            self.jcx_json({"ok": False, "error": "问题不能为空"}, 400)
            return
        try:
            jcx_top_k = max(1, min(int(data.get("topK") or 4), 8))
        except (TypeError, ValueError):
            jcx_top_k = 4
        jcx_sources = jcx_search(jcx_question, jcx_top_k)
        jcx_messages = jcx_build_messages(jcx_question, jcx_sources)

        jcx_log("检索知识库", {
            "question": jcx_question,
            "命中片段": len(jcx_sources),
            "topK": jcx_top_k,
            "sources": [
                {"docName": jcx_s["docName"], "chunkId": jcx_s["chunkId"], "score": jcx_s["score"]}
                for jcx_s in jcx_sources
            ],
        })

        if LLM_CONFIG["apiKey"]:
            try:
                jcx_answer, jcx_raw = jcx_call_llm(jcx_messages)
                jcx_mode = "llm"
            except Exception as jcx_e:
                self.jcx_json({"ok": False, "error": str(jcx_e)}, 502)
                return
        else:
            jcx_payload = {
                "model": LLM_CONFIG["model"],
                "messages": jcx_messages,
                "temperature": 0.2,
                "stream": False,
            }
            jcx_log("未配置 API KEY：以下是将发送给大模型的数据（本地模式未真正发送）", jcx_payload)
            jcx_answer = jcx_local_answer(jcx_question, jcx_sources)
            jcx_raw = {"mode": "local", "note": "未配置 API KEY，返回本地检索结果", "request": jcx_payload}
            jcx_mode = "local"

        jcx_request_preview = {
            "url": LLM_CONFIG["baseUrl"].rstrip("/") + "/chat/completions",
            "model": LLM_CONFIG["model"],
            "messages": jcx_messages,
            "temperature": 0.2,
        }
        self.jcx_json({
            "ok": True,
            "mode": jcx_mode,
            "answer": jcx_answer,
            "sources": jcx_sources,
            "request": jcx_request_preview,
            "response": jcx_raw,
        })

    def log_message(self, fmt, *args):
        """精简访问日志，避免控制台噪音。"""
        sys.stdout.write("[{}] {}\n".format(jcx_now(), fmt % args))
        sys.stdout.flush()


def jcx_set_config(data):
    """更新文本模型与图像识别配置（仅内存，重启后回退到 .env / 环境变量）。"""
    if data.get("baseUrl"):
        LLM_CONFIG["baseUrl"] = str(data["baseUrl"]).strip()
    if data.get("model"):
        LLM_CONFIG["model"] = str(data["model"]).strip()
    if data.get("apiKey"):
        LLM_CONFIG["apiKey"] = str(data["apiKey"]).strip()
    if data.get("visionBaseUrl"):
        VISION_CONFIG["baseUrl"] = str(data["visionBaseUrl"]).strip()
    if data.get("visionModel"):
        VISION_CONFIG["model"] = str(data["visionModel"]).strip()
    if data.get("visionApiKey"):
        VISION_CONFIG["apiKey"] = str(data["visionApiKey"]).strip()
    if data.get("asrBaseUrl"):
        ASR_CONFIG["baseUrl"] = str(data["asrBaseUrl"]).strip()
    if data.get("asrModel"):
        ASR_CONFIG["model"] = str(data["asrModel"]).strip()
    if data.get("asrApiKey"):
        ASR_CONFIG["apiKey"] = str(data["asrApiKey"]).strip()
    jcx_log("模型配置已更新", {
        "baseUrl": LLM_CONFIG["baseUrl"], "model": LLM_CONFIG["model"],
        "configured": bool(LLM_CONFIG["apiKey"]),
        "vision": {"baseUrl": VISION_CONFIG["baseUrl"], "model": VISION_CONFIG["model"],
                   "configured": bool(VISION_CONFIG["apiKey"])},
        "asr": {"baseUrl": ASR_CONFIG["baseUrl"], "model": ASR_CONFIG["model"],
                "configured": bool(ASR_CONFIG["apiKey"])},
    })


def main():
    """启动 HTTP 服务，默认监听 127.0.0.1:8000。"""
    jcx_load_store()
    jcx_port = int(os.environ.get("PORT", "8000"))
    jcx_server = ThreadingHTTPServer(("127.0.0.1", jcx_port), JcxHandler)
    print("知识库服务已启动： http://127.0.0.1:{}/".format(jcx_port), flush=True)
    print("文档 {} 个，知识片段 {} 个".format(len(JCX_STORE["documents"]), len(JCX_CHUNKS)), flush=True)
    try:
        jcx_server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止", flush=True)


if __name__ == "__main__":
    main()
