# -*- coding: utf-8 -*-
"""
鞠传祥 24002120603 2026-12-03
三级项目后端服务：Python 标准库 + MySQL（pymysql）
功能：静态资源托管、用户注册登录（PBKDF2 + 图形验证码）、酒店列表/详情/搜索、
      收藏、预订、后台三实体 CRUD 与统计、LLM 智能客服代理。
"""

import base64
import hashlib
import json
import os
import random
import re
import secrets
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

import pymysql

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads", "hotels")
os.makedirs(UPLOAD_DIR, exist_ok=True)


def jcx_load_env():
    """读取 backend/.env 中的数据库与模型配置。"""
    path = os.path.join(BACKEND_DIR, ".env")
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            os.environ.setdefault(key.strip(), val.strip())


jcx_load_env()

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "127.0.0.1"),
    "user": os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASSWORD", "root"),
    "database": os.environ.get("DB_NAME", "jcx_level3"),
    "charset": "utf8mb4",
    "cursorclass": pymysql.cursors.DictCursor,
    "autocommit": True,
}

LLM_CONFIG = {
    "baseUrl": os.environ.get("LLM_BASE_URL", "https://api.siliconflow.cn/v1"),
    "apiKey": os.environ.get("LLM_API_KEY", ""),
    "model": os.environ.get("LLM_MODEL", "Qwen/Qwen3-8B"),
}

CAPTCHA_STORE = {}
TOKEN_DAYS = 7


def jcx_db():
    """创建数据库连接。"""
    return pymysql.connect(**DB_CONFIG)


def jcx_hash_password(password, salt):
    """PBKDF2-SHA256 加密密码。"""
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120000).hex()


def jcx_ok(data=None, message="ok"):
    """统一成功响应。"""
    return {"code": 0, "message": message, "data": data}


def jcx_fail(message, code=1):
    """统一失败响应。"""
    return {"code": code, "message": message, "data": None}


def jcx_make_captcha():
    """生成四位图形验证码 SVG 与唯一 id。"""
    chars = "ACDEFGHJKLMNPQRTUVWXY34679"
    code = "".join(random.choice(chars) for _ in range(4))
    cid = secrets.token_hex(8)
    CAPTCHA_STORE[cid] = {"code": code, "expire": time.time() + 300}
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="120" height="44" viewBox="0 0 120 44">',
        '<rect width="120" height="44" fill="#f5f1e8"/>',
    ]
    for _ in range(4):
        parts.append('<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#c9bfa9" stroke-width="1"/>'.format(
            random.randint(0, 120), random.randint(0, 44), random.randint(0, 120), random.randint(0, 44)))
    for i, ch in enumerate(code):
        x = 12 + i * 26
        y = random.randint(28, 34)
        rot = random.randint(-14, 14)
        parts.append('<text x="{}" y="{}" transform="rotate({} {} {})" font-size="22" '
                     'font-family="Georgia,serif" fill="#2f5d46">{}</text>'.format(x, y, rot, x, y, ch))
    for _ in range(18):
        parts.append('<circle cx="{}" cy="{}" r="1" fill="#b9ab90"/>'.format(
            random.randint(0, 120), random.randint(0, 44)))
    parts.append("</svg>")
    return cid, "".join(parts)


def jcx_check_captcha(cid, code):
    """校验图形验证码，一次性使用。"""
    item = CAPTCHA_STORE.get(cid or "")
    if not item or item["expire"] < time.time():
        return False
    CAPTCHA_STORE.pop(cid, None)
    return item["code"].lower() == (code or "").strip().lower()


def jcx_user_by_token(token):
    """根据 Bearer token 查询用户。"""
    if not token:
        return None
    with jcx_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT u.* FROM jcx_tokens t JOIN jcx_users u ON u.id = t.user_id "
                "WHERE t.token = %s AND t.expires_at > NOW() AND u.status = 1", (token,))
            return cur.fetchone()


def jcx_new_token(user_id):
    """签发 7 天有效期的登录令牌。"""
    token = secrets.token_hex(32)
    expire = datetime.now() + timedelta(days=TOKEN_DAYS)
    with jcx_db() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM jcx_tokens WHERE user_id = %s AND expires_at < NOW()", (user_id,))
            cur.execute("INSERT INTO jcx_tokens (user_id, token, expires_at) VALUES (%s, %s, %s)",
                        (user_id, token, expire))
    return token


def jcx_clean_user(row):
    """去除密码字段的用户信息。"""
    if not row:
        return None
    row.pop("password_hash", None)
    row.pop("salt", None)
    if isinstance(row.get("created_at"), datetime):
        row["created_at"] = row["created_at"].strftime("%Y-%m-%d %H:%M")
    return row


def jcx_page_args(query):
    """解析分页参数。"""
    try:
        page = max(1, int(query.get("page", ["1"])[0]))
    except ValueError:
        page = 1
    try:
        size = min(50, max(1, int(query.get("size", ["8"])[0])))
    except ValueError:
        size = 8
    return page, size


def jcx_parse_gallery(row):
    """把图集字段转换为数组。"""
    if row and row.get("gallery"):
        try:
            row["gallery"] = json.loads(row["gallery"])
        except Exception:
            row["gallery"] = [row.get("cover")]
    elif row:
        row["gallery"] = [row.get("cover")]
    if row and row.get("price") is not None:
        row["price"] = float(row["price"])
    if row and row.get("score") is not None:
        row["score"] = float(row["score"])
    return row


def jcx_llm_chat(messages):
    """调用 OpenAI 兼容的大模型接口，用于智能客服。"""
    if not LLM_CONFIG["apiKey"]:
        raise RuntimeError("未配置 LLM_API_KEY")
    payload = {
        "model": LLM_CONFIG["model"],
        "messages": messages,
        "temperature": 0.6,
        "max_tokens": 600,
        "stream": False,
    }
    req = urllib.request.Request(
        LLM_CONFIG["baseUrl"].rstrip("/") + "/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + LLM_CONFIG["apiKey"]},
        method="POST",
    )
    print("[LLM] 发送：", json.dumps(payload, ensure_ascii=False)[:300])
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    print("[LLM] 接收：", json.dumps(data, ensure_ascii=False)[:300])
    return data["choices"][0]["message"]["content"]


class JcxHandler(SimpleHTTPRequestHandler):
    """静态资源 + REST 接口。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def log_message(self, fmt, *args):
        print("[{}] {}".format(datetime.now().strftime("%H:%M:%S"), fmt % args))

    # ------------------------------ 工具 ------------------------------
    def jcx_body(self):
        """读取 JSON 请求体。"""
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    def jcx_send(self, data, status=200):
        """输出 JSON 响应。"""
        raw = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def jcx_token(self):
        """从请求头取 token。"""
        auth = self.headers.get("Authorization") or ""
        return auth[7:] if auth.startswith("Bearer ") else ""

    def jcx_current(self):
        """取当前登录用户。"""
        return jcx_user_by_token(self.jcx_token())

    def jcx_admin(self):
        """校验管理员身份。"""
        user = self.jcx_current()
        if not user or user.get("role") != "admin":
            return None
        return user

    # ------------------------------ 路由 ------------------------------
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        if path.startswith("/api/"):
            self.jcx_api_get(path, query)
            return
        if path == "/":
            self.path = "/index.html"
        super().do_GET()

    def do_POST(self):
        path = urlparse(self.path).path
        data = self.jcx_body()
        self.jcx_api_post(path, data)

    def do_PUT(self):
        path = urlparse(self.path).path
        data = self.jcx_body()
        self.jcx_api_put(path, data)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        self.jcx_api_delete(parsed.path, parse_qs(parsed.query))

    # ------------------------------ GET ------------------------------
    def jcx_api_get(self, path, query):
        try:
            if path == "/api/captcha":
                cid, svg = jcx_make_captcha()
                self.jcx_send(jcx_ok({"cid": cid, "svg": svg}))
                return
            if path in ("/api/hotels", "/api/hotels/search"):
                self.jcx_hotels(query)
                return
            if path == "/api/hotel":
                self.jcx_hotel_detail(query)
                return
            if path == "/api/categories":
                with jcx_db() as conn:
                    cur = conn.cursor()
                    cur.execute("SELECT * FROM jcx_categories ORDER BY sort")
                    self.jcx_send(jcx_ok(cur.fetchall()))
                return
            if path == "/api/user/profile":
                user = self.jcx_current()
                self.jcx_send(jcx_ok(jcx_clean_user(user)) if user else jcx_fail("请先登录", 401))
                return
            if path == "/api/favorites":
                user = self.jcx_current()
                if not user:
                    self.jcx_send(jcx_fail("请先登录", 401))
                    return
                with jcx_db() as conn:
                    cur = conn.cursor()
                    cur.execute(
                        "SELECT h.*, f.created_at AS fav_time FROM jcx_favorites f "
                        "JOIN jcx_hotels h ON h.id = f.hotel_id WHERE f.user_id = %s "
                        "ORDER BY f.id DESC", (user["id"],))
                    rows = [jcx_parse_gallery(r) for r in cur.fetchall()]
                self.jcx_send(jcx_ok(rows))
                return
            if path == "/api/bookings/my":
                self.jcx_bookings_my()
                return
            if path.startswith("/api/admin/"):
                self.jcx_admin_get(path, query)
                return
            self.jcx_send(jcx_fail("接口不存在", 404))
        except Exception as exc:
            print("[ERROR]", exc)
            self.jcx_send(jcx_fail("服务器异常：{}".format(exc), 500))

    def jcx_hotels(self, query):
        """酒店列表：分页 + 分类 + 关键词搜索 + 价格排序。"""
        page, size = jcx_page_args(query)
        category = query.get("category", [""])[0]
        keyword = query.get("kw", [""])[0].strip()
        sort = query.get("sort", [""])[0]
        where = ["h.status = 1"]
        args = []
        if category:
            where.append("h.category_id = %s")
            args.append(category)
        if keyword:
            where.append("(h.name LIKE %s OR h.city LIKE %s OR h.tags LIKE %s)")
            like = "%" + keyword + "%"
            args.extend([like, like, like])
        order = "h.id ASC"
        if sort == "price_asc":
            order = "h.price ASC"
        elif sort == "price_desc":
            order = "h.price DESC"
        elif sort == "score":
            order = "h.score DESC"
        where_sql = " WHERE " + " AND ".join(where)
        with jcx_db() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) AS total FROM jcx_hotels h" + where_sql, args)
            total = cur.fetchone()["total"]
            cur.execute(
                "SELECT h.*, c.name AS category_name FROM jcx_hotels h "
                "LEFT JOIN jcx_categories c ON c.id = h.category_id" + where_sql +
                " ORDER BY " + order + " LIMIT %s OFFSET %s",
                args + [size, (page - 1) * size])
            rows = [jcx_parse_gallery(r) for r in cur.fetchall()]
        self.jcx_send(jcx_ok({"list": rows, "total": total, "page": page, "size": size,
                              "pages": (total + size - 1) // size}))

    def jcx_hotel_detail(self, query):
        """酒店详情 + 同类推荐。"""
        hotel_id = query.get("id", [""])[0]
        with jcx_db() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT h.*, c.name AS category_name FROM jcx_hotels h "
                "LEFT JOIN jcx_categories c ON c.id = h.category_id WHERE h.id = %s", (hotel_id,))
            row = cur.fetchone()
            if not row:
                self.jcx_send(jcx_fail("酒店不存在", 404))
                return
            cur.execute(
                "SELECT h.*, c.name AS category_name FROM jcx_hotels h "
                "LEFT JOIN jcx_categories c ON c.id = h.category_id "
                "WHERE h.category_id = %s AND h.id <> %s AND h.status = 1 LIMIT 3",
                (row["category_id"], hotel_id))
            related = [jcx_parse_gallery(r) for r in cur.fetchall()]
        data = jcx_parse_gallery(row)
        data["related"] = related
        data["facilities"] = [x for x in (data.get("facilities") or "").split(",") if x]
        data["tags"] = [x for x in (data.get("tags") or "").split(",") if x]
        self.jcx_send(jcx_ok(data))

    def jcx_bookings_my(self):
        """我的预订列表。"""
        user = self.jcx_current()
        if not user:
            self.jcx_send(jcx_fail("请先登录", 401))
            return
        with jcx_db() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT b.*, h.name AS hotel_name, h.city, h.cover FROM jcx_bookings b "
                "JOIN jcx_hotels h ON h.id = b.hotel_id WHERE b.user_id = %s ORDER BY b.id DESC",
                (user["id"],))
            rows = cur.fetchall()
        for r in rows:
            r["check_in"] = str(r["check_in"])
            r["check_out"] = str(r["check_out"])
            r["amount"] = float(r["amount"])
            r["created_at"] = r["created_at"].strftime("%Y-%m-%d %H:%M")
        self.jcx_send(jcx_ok(rows))

    # ------------------------------ POST ------------------------------
    def jcx_api_post(self, path, data):
        try:
            if path == "/api/user/register":
                self.jcx_register(data)
                return
            if path == "/api/user/login":
                self.jcx_login(data)
                return
            if path == "/api/favorites/toggle":
                self.jcx_fav_toggle(data)
                return
            if path == "/api/bookings":
                self.jcx_booking_create(data)
                return
            if path == "/api/bookings/cancel":
                self.jcx_booking_cancel(data)
                return
            if path == "/api/ai/chat":
                self.jcx_ai_chat(data)
                return
            if path.startswith("/api/admin/"):
                self.jcx_admin_post(path, data)
                return
            self.jcx_send(jcx_fail("接口不存在", 404))
        except Exception as exc:
            print("[ERROR]", exc)
            self.jcx_send(jcx_fail("服务器异常：{}".format(exc), 500))

    def jcx_register(self, data):
        """注册：校验用户名/密码/手机号并加密入库。"""
        username = (data.get("username") or "").strip()
        password = (data.get("password") or "").strip()
        confirm = (data.get("confirm") or "").strip()
        phone = (data.get("phone") or "").strip()
        real_name = (data.get("realName") or "").strip()
        if not re.match(r"^[A-Za-z0-9_]{3,20}$", username):
            self.jcx_send(jcx_fail("用户名需为 3-20 位字母、数字或下划线"))
            return
        if len(password) < 6:
            self.jcx_send(jcx_fail("密码至少 6 位"))
            return
        if password != confirm:
            self.jcx_send(jcx_fail("两次输入的密码不一致"))
            return
        if phone and not re.match(r"^1\d{10}$", phone):
            self.jcx_send(jcx_fail("手机号格式不正确"))
            return
        salt = secrets.token_hex(8)
        with jcx_db() as conn:
            cur = conn.cursor()
            cur.execute("SELECT id FROM jcx_users WHERE username = %s", (username,))
            if cur.fetchone():
                self.jcx_send(jcx_fail("用户名已存在"))
                return
            cur.execute(
                "INSERT INTO jcx_users (username, password_hash, salt, real_name, phone) "
                "VALUES (%s, %s, %s, %s, %s)",
                (username, jcx_hash_password(password, salt), salt, real_name, phone))
            user_id = cur.lastrowid
        token = jcx_new_token(user_id)
        self.jcx_send(jcx_ok({"token": token, "username": username}))

    def jcx_login(self, data):
        """登录：验证码 + PBKDF2 密码校验，签发 token。"""
        username = (data.get("username") or "").strip()
        password = (data.get("password") or "")
        if not jcx_check_captcha(data.get("captchaId"), data.get("captchaCode")):
            self.jcx_send(jcx_fail("验证码错误或已过期"))
            return
        with jcx_db() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM jcx_users WHERE username = %s", (username,))
            user = cur.fetchone()
        if not user or jcx_hash_password(password, user["salt"]) != user["password_hash"]:
            self.jcx_send(jcx_fail("用户名或密码错误"))
            return
        if not user["status"]:
            self.jcx_send(jcx_fail("账号已被禁用"))
            return
        token = jcx_new_token(user["id"])
        self.jcx_send(jcx_ok({"token": token, "user": jcx_clean_user(dict(user))}))

    def jcx_fav_toggle(self, data):
        """收藏/取消收藏。"""
        user = self.jcx_current()
        if not user:
            self.jcx_send(jcx_fail("请先登录", 401))
            return
        hotel_id = data.get("hotelId")
        with jcx_db() as conn:
            cur = conn.cursor()
            cur.execute("SELECT id FROM jcx_favorites WHERE user_id = %s AND hotel_id = %s",
                        (user["id"], hotel_id))
            row = cur.fetchone()
            if row:
                cur.execute("DELETE FROM jcx_favorites WHERE id = %s", (row["id"],))
                self.jcx_send(jcx_ok({"favorited": False}))
            else:
                cur.execute("INSERT INTO jcx_favorites (user_id, hotel_id) VALUES (%s, %s)",
                            (user["id"], hotel_id))
                self.jcx_send(jcx_ok({"favorited": True}))

    def jcx_booking_create(self, data):
        """创建预订，金额按晚数计算。"""
        user = self.jcx_current()
        if not user:
            self.jcx_send(jcx_fail("请先登录", 401))
            return
        hotel_id = data.get("hotelId")
        check_in = (data.get("checkIn") or "").strip()
        check_out = (data.get("checkOut") or "").strip()
        try:
            d1 = datetime.strptime(check_in, "%Y-%m-%d")
            d2 = datetime.strptime(check_out, "%Y-%m-%d")
        except ValueError:
            self.jcx_send(jcx_fail("请选择正确的入住与离店日期"))
            return
        nights = (d2 - d1).days
        if nights <= 0:
            self.jcx_send(jcx_fail("离店日期需晚于入住日期"))
            return
        with jcx_db() as conn:
            cur = conn.cursor()
            cur.execute("SELECT price, name FROM jcx_hotels WHERE id = %s AND status = 1", (hotel_id,))
            hotel = cur.fetchone()
            if not hotel:
                self.jcx_send(jcx_fail("酒店不存在"))
                return
            amount = float(hotel["price"]) * nights
            cur.execute(
                "INSERT INTO jcx_bookings (user_id, hotel_id, check_in, check_out, guests, amount) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (user["id"], hotel_id, check_in, check_out, int(data.get("guests") or 1), amount))
            booking_id = cur.lastrowid
        self.jcx_send(jcx_ok({"id": booking_id, "amount": round(amount, 2), "nights": nights}))

    def jcx_booking_cancel(self, data):
        """取消自己的预订。"""
        user = self.jcx_current()
        if not user:
            self.jcx_send(jcx_fail("请先登录", 401))
            return
        with jcx_db() as conn:
            cur = conn.cursor()
            cur.execute("UPDATE jcx_bookings SET status = 'cancelled' WHERE id = %s AND user_id = %s",
                        (data.get("id"), user["id"]))
        self.jcx_send(jcx_ok(None, "已取消"))

    def jcx_ai_chat(self, data):
        """智能客服：把对话交给大模型。"""
        messages = data.get("messages") or []
        if not isinstance(messages, list) or not messages:
            self.jcx_send(jcx_fail("缺少对话内容"))
            return
        system = {
            "role": "system",
            "content": "你是万豪旅享家的在线客服助手，回答酒店预订、会员权益、入住退改等问题。"
                       "语气亲切专业，回答控制在 120 字以内。",
        }
        try:
            answer = jcx_llm_chat([system] + messages[-6:])
        except Exception as exc:
            self.jcx_send(jcx_fail("智能客服暂时不可用：{}".format(exc), 502))
            return
        self.jcx_send(jcx_ok({"reply": answer}))

    # ------------------------------ 后台 ------------------------------
    def jcx_admin_get(self, path, query):
        """后台查询接口。"""
        if not self.jcx_admin():
            self.jcx_send(jcx_fail("需要管理员权限", 403))
            return
        page, size = jcx_page_args(query)
        kw = query.get("kw", [""])[0].strip()
        with jcx_db() as conn:
            cur = conn.cursor()
            if path == "/api/admin/stats":
                cur.execute("SELECT COUNT(*) AS c FROM jcx_hotels")
                hotels = cur.fetchone()["c"]
                cur.execute("SELECT COUNT(*) AS c FROM jcx_users")
                users = cur.fetchone()["c"]
                cur.execute("SELECT COUNT(*) AS c FROM jcx_bookings")
                bookings = cur.fetchone()["c"]
                cur.execute("SELECT IFNULL(SUM(amount),0) AS s FROM jcx_bookings WHERE status <> 'cancelled'")
                revenue = float(cur.fetchone()["s"])
                cur.execute("SELECT c.name, COUNT(h.id) AS value FROM jcx_categories c "
                            "LEFT JOIN jcx_hotels h ON h.category_id = c.id GROUP BY c.id ORDER BY c.sort")
                by_cat = cur.fetchall()
                by_cat = [{"name": r["name"], "value": int(r["value"])} for r in by_cat]
                cur.execute("SELECT DATE(created_at) AS d, COUNT(*) AS c FROM jcx_bookings "
                            "WHERE created_at >= DATE_SUB(CURDATE(), INTERVAL 6 DAY) "
                            "GROUP BY DATE(created_at)")
                trend_map = {str(r["d"]): int(r["c"]) for r in cur.fetchall()}
                trend = []
                for i in range(6, -1, -1):
                    day = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
                    trend.append({"date": day[5:], "value": trend_map.get(day, 0)})
                cur.execute(
                    "SELECT b.id, b.check_in, b.amount, b.status, u.username, h.name AS hotel_name "
                    "FROM jcx_bookings b JOIN jcx_users u ON u.id = b.user_id "
                    "JOIN jcx_hotels h ON h.id = b.hotel_id ORDER BY b.id DESC LIMIT 5")
                recent = cur.fetchall()
                for r in recent:
                    r["check_in"] = str(r["check_in"])
                    r["amount"] = float(r["amount"])
                self.jcx_send(jcx_ok({"hotels": hotels, "users": users, "bookings": bookings,
                                      "revenue": round(revenue, 2), "byCategory": by_cat,
                                      "trend": trend, "recent": recent}))
                return
            if path == "/api/admin/hotels":
                where, args = " WHERE 1=1", []
                if kw:
                    where += " AND (h.name LIKE %s OR h.city LIKE %s)"
                    args += ["%" + kw + "%", "%" + kw + "%"]
                cur.execute("SELECT COUNT(*) AS c FROM jcx_hotels h" + where, args)
                total = cur.fetchone()["c"]
                cur.execute("SELECT h.*, c.name AS category_name FROM jcx_hotels h "
                            "LEFT JOIN jcx_categories c ON c.id = h.category_id" + where +
                            " ORDER BY h.id DESC LIMIT %s OFFSET %s",
                            args + [size, (page - 1) * size])
                self.jcx_send(jcx_ok({"list": cur.fetchall(), "total": total, "page": page,
                                      "pages": (total + size - 1) // size}))
                return
            if path == "/api/admin/users":
                where, args = " WHERE 1=1", []
                if kw:
                    where += " AND (username LIKE %s OR real_name LIKE %s)"
                    args += ["%" + kw + "%", "%" + kw + "%"]
                cur.execute("SELECT COUNT(*) AS c FROM jcx_users" + where, args)
                total = cur.fetchone()["c"]
                cur.execute("SELECT id, username, real_name, phone, email, role, status, created_at "
                            "FROM jcx_users" + where + " ORDER BY id DESC LIMIT %s OFFSET %s",
                            args + [size, (page - 1) * size])
                self.jcx_send(jcx_ok({"list": cur.fetchall(), "total": total, "page": page,
                                      "pages": (total + size - 1) // size}))
                return
            if path == "/api/admin/bookings":
                status = query.get("status", [""])[0]
                where, args = " WHERE 1=1", []
                if status:
                    where += " AND b.status = %s"
                    args.append(status)
                if kw:
                    where += " AND (u.username LIKE %s OR h.name LIKE %s)"
                    args += ["%" + kw + "%", "%" + kw + "%"]
                cur.execute("SELECT COUNT(*) AS c FROM jcx_bookings b "
                            "JOIN jcx_users u ON u.id = b.user_id "
                            "JOIN jcx_hotels h ON h.id = b.hotel_id" + where, args)
                total = cur.fetchone()["c"]
                cur.execute("SELECT b.*, u.username, h.name AS hotel_name FROM jcx_bookings b "
                            "JOIN jcx_users u ON u.id = b.user_id "
                            "JOIN jcx_hotels h ON h.id = b.hotel_id" + where +
                            " ORDER BY b.id DESC LIMIT %s OFFSET %s",
                            args + [size, (page - 1) * size])
                rows = cur.fetchall()
                for r in rows:
                    r["check_in"] = str(r["check_in"])
                    r["check_out"] = str(r["check_out"])
                    r["amount"] = float(r["amount"])
                self.jcx_send(jcx_ok({"list": rows, "total": total, "page": page,
                                      "pages": (total + size - 1) // size}))
                return
        self.jcx_send(jcx_fail("接口不存在", 404))

    def jcx_upload_hotel(self, data):
        """保存后台选择的酒店图片，返回可直接访问的相对路径。"""
        raw = data.get("dataUrl") or ""
        match = re.match(r"^data:image/(png|jpeg|jpg|webp|gif);base64,(.+)$", raw, re.S)
        if not match:
            self.jcx_send(jcx_fail("请选择 JPG、PNG、WEBP 或 GIF 图片"))
            return
        ext = "jpg" if match.group(1) in ("jpeg", "jpg") else match.group(1)
        try:
            raw_bytes = base64.b64decode(match.group(2), validate=True)
        except Exception:
            self.jcx_send(jcx_fail("图片数据格式不正确"))
            return
        if len(raw_bytes) > 5 * 1024 * 1024:
            self.jcx_send(jcx_fail("图片不能超过 5MB"))
            return
        filename = "hotel_{}_{}.{}".format(
            datetime.now().strftime("%Y%m%d%H%M%S"), secrets.token_hex(4), ext)
        with open(os.path.join(UPLOAD_DIR, filename), "wb") as f:
            f.write(raw_bytes)
        self.jcx_send(jcx_ok({"url": "uploads/hotels/" + filename}, "上传成功"))

    def jcx_admin_post(self, path, data):
        """后台新增。"""
        if not self.jcx_admin():
            self.jcx_send(jcx_fail("需要管理员权限", 403))
            return
        if path == "/api/admin/upload/hotel":
            self.jcx_upload_hotel(data)
            return
        if path == "/api/admin/hotels":
            with jcx_db() as conn:
                cur = conn.cursor()
                cur.execute(
                    "INSERT INTO jcx_hotels (category_id, name, city, address, price, score, cover, "
                    "gallery, tags, summary, detail, facilities, status) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (data.get("categoryId") or 1, data.get("name"), data.get("city"),
                     data.get("address") or "", data.get("price") or 0, data.get("score") or 4.5,
                     data.get("cover") or "images/hotel-1.jpg",
                     json.dumps([data.get("cover") or "images/hotel-1.jpg"], ensure_ascii=False),
                     data.get("tags") or "", data.get("summary") or "", data.get("detail") or "",
                     data.get("facilities") or "", int(data.get("status", 1))))
                new_id = cur.lastrowid
            self.jcx_send(jcx_ok({"id": new_id}, "已新增"))
            return
        if path == "/api/admin/users":
            username = (data.get("username") or "").strip()
            password = (data.get("password") or "").strip()
            real_name = (data.get("realName") or "").strip()
            phone = (data.get("phone") or "").strip()
            email = (data.get("email") or "").strip()
            role = "admin" if data.get("role") == "admin" else "user"
            status = 1 if int(data.get("status", 1)) else 0
            if not re.match(r"^[A-Za-z0-9_]{3,20}$", username):
                self.jcx_send(jcx_fail("用户名需为 3-20 位字母、数字或下划线"))
                return
            if len(password) < 6:
                self.jcx_send(jcx_fail("密码至少 6 位"))
                return
            if phone and not re.match(r"^1\d{10}$", phone):
                self.jcx_send(jcx_fail("手机号格式不正确"))
                return
            salt = secrets.token_hex(8)
            with jcx_db() as conn:
                cur = conn.cursor()
                cur.execute("SELECT id FROM jcx_users WHERE username = %s", (username,))
                if cur.fetchone():
                    self.jcx_send(jcx_fail("用户名已存在"))
                    return
                cur.execute(
                    "INSERT INTO jcx_users (username, password_hash, salt, real_name, phone, email, role, status) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (username, jcx_hash_password(password, salt), salt, real_name, phone, email, role, status))
                new_id = cur.lastrowid
            self.jcx_send(jcx_ok({"id": new_id}, "已新增"))
            return
        if path == "/api/admin/bookings":
            user_id = data.get("userId")
            hotel_id = data.get("hotelId")
            check_in = (data.get("checkIn") or "").strip()
            check_out = (data.get("checkOut") or "").strip()
            guests = int(data.get("guests") or 1)
            status = data.get("status") or "confirmed"
            if status not in ("pending", "confirmed", "cancelled"):
                status = "confirmed"
            try:
                d1 = datetime.strptime(check_in, "%Y-%m-%d")
                d2 = datetime.strptime(check_out, "%Y-%m-%d")
            except ValueError:
                self.jcx_send(jcx_fail("请选择正确的入住与离店日期"))
                return
            nights = (d2 - d1).days
            if nights <= 0:
                self.jcx_send(jcx_fail("离店日期需晚于入住日期"))
                return
            with jcx_db() as conn:
                cur = conn.cursor()
                cur.execute("SELECT price FROM jcx_hotels WHERE id = %s", (hotel_id,))
                hotel = cur.fetchone()
                if not hotel:
                    self.jcx_send(jcx_fail("酒店不存在"))
                    return
                cur.execute("SELECT id FROM jcx_users WHERE id = %s", (user_id,))
                if not cur.fetchone():
                    self.jcx_send(jcx_fail("用户不存在"))
                    return
                amount = float(hotel["price"]) * nights
                cur.execute(
                    "INSERT INTO jcx_bookings (user_id, hotel_id, check_in, check_out, guests, amount, status) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (user_id, hotel_id, check_in, check_out, guests, amount, status))
                new_id = cur.lastrowid
            self.jcx_send(jcx_ok({"id": new_id, "amount": round(amount, 2)}, "已新增"))
            return
        self.jcx_send(jcx_fail("接口不存在", 404))

    def jcx_api_put(self, path, data):
        """后台编辑。"""
        try:
            if not path.startswith("/api/admin/"):
                self.jcx_send(jcx_fail("接口不存在", 404))
                return
            if not self.jcx_admin():
                self.jcx_send(jcx_fail("需要管理员权限", 403))
                return
            with jcx_db() as conn:
                cur = conn.cursor()
                if path == "/api/admin/hotels":
                    cover = data.get("cover") or "images/hotel-1.jpg"
                    cur.execute("SELECT gallery FROM jcx_hotels WHERE id=%s", (data.get("id"),))
                    old = cur.fetchone()
                    gallery = []
                    if old and old.get("gallery"):
                        try:
                            gallery = json.loads(old["gallery"]) if isinstance(old["gallery"], str) else old["gallery"]
                        except Exception:
                            gallery = []
                    gallery = [cover] + [g for g in gallery if g and g != cover]
                    cur.execute(
                        "UPDATE jcx_hotels SET category_id=%s, name=%s, city=%s, address=%s, price=%s, "
                        "score=%s, cover=%s, gallery=%s, tags=%s, summary=%s, detail=%s, facilities=%s, status=%s "
                        "WHERE id=%s",
                        (data.get("categoryId") or 1, data.get("name"), data.get("city"),
                         data.get("address") or "", data.get("price") or 0, data.get("score") or 4.5,
                         cover, json.dumps(gallery, ensure_ascii=False), data.get("tags") or "",
                         data.get("summary") or "", data.get("detail") or "",
                         data.get("facilities") or "", int(data.get("status", 1)), data.get("id")))
                    self.jcx_send(jcx_ok(None, "已保存"))
                    return
                if path == "/api/admin/users":
                    cur.execute("UPDATE jcx_users SET status=%s WHERE id=%s",
                                (int(data.get("status", 1)), data.get("id")))
                    self.jcx_send(jcx_ok(None, "已保存"))
                    return
                if path == "/api/admin/bookings":
                    cur.execute("UPDATE jcx_bookings SET status=%s WHERE id=%s",
                                (data.get("status") or "confirmed", data.get("id")))
                    self.jcx_send(jcx_ok(None, "已保存"))
                    return
            self.jcx_send(jcx_fail("接口不存在", 404))
        except Exception as exc:
            print("[ERROR]", exc)
            self.jcx_send(jcx_fail("服务器异常：{}".format(exc), 500))

    def jcx_api_delete(self, path, query):
        """后台删除。"""
        try:
            if not path.startswith("/api/admin/"):
                self.jcx_send(jcx_fail("接口不存在", 404))
                return
            if not self.jcx_admin():
                self.jcx_send(jcx_fail("需要管理员权限", 403))
                return
            item_id = query.get("id", [""])[0]
            table = {"hotels": "jcx_hotels", "users": "jcx_users", "bookings": "jcx_bookings"}.get(
                path.split("/")[-1])
            if not table:
                self.jcx_send(jcx_fail("接口不存在", 404))
                return
            with jcx_db() as conn:
                cur = conn.cursor()
                if table == "jcx_hotels":
                    cur.execute("DELETE FROM jcx_favorites WHERE hotel_id=%s", (item_id,))
                    cur.execute("DELETE FROM jcx_bookings WHERE hotel_id=%s", (item_id,))
                if table == "jcx_users":
                    cur.execute("DELETE FROM jcx_tokens WHERE user_id=%s", (item_id,))
                    cur.execute("DELETE FROM jcx_favorites WHERE user_id=%s", (item_id,))
                    cur.execute("DELETE FROM jcx_bookings WHERE user_id=%s", (item_id,))
                cur.execute("DELETE FROM " + table + " WHERE id=%s", (item_id,))
            self.jcx_send(jcx_ok(None, "已删除"))
        except Exception as exc:
            print("[ERROR]", exc)
            self.jcx_send(jcx_fail("删除失败：{}".format(exc), 500))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8020"))
    print("三级项目服务已启动： http://127.0.0.1:{}".format(port))
    ThreadingHTTPServer(("127.0.0.1", port), JcxHandler).serve_forever()
