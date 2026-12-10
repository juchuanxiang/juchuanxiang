# 万豪旅享家 · 移动端复刻

高级网页设计 I 三级项目。以万豪旅享家小程序四个页面为原型，完成 9 个前台页面与 1 个后台管理页，
使用原生前端 + Python 后端 + MySQL 数据库，包含登录注册、验证码、酒店检索、预订、收藏、后台 CRUD 与智能客服。

## 一、项目概况

- 作者：鞠传祥　学号：24002120603
- 端与路径：移动端 + 路径 A（真实后端 + 真实 MySQL 数据库）
- 前台页面：9 页（首页、列表、详情、登录、注册、个人中心、行程、账户、灵感）
- 后台页面：1 页（仪表盘 + 酒店/用户/预订三实体管理）
- 扩展功能：LLM 智能客服、Canvas 动态图表、SVG 图形验证码、PBKDF2 密码加密、后台酒店图片上传

## 二、技术架构

| 层次 | 技术选型 |
| --- | --- |
| 前端 | 原生 HTML5 + CSS3（Flex/Grid）+ ES6 JavaScript，无 Vue/React/jQuery/Bootstrap，无 CDN |
| 后端 | Python 标准库 `ThreadingHTTPServer` + `pymysql`，提供统一 JSON 响应 |
| 数据库 | MySQL 8.0，库名 `jcx_level3`，6 张表，含测试数据 |
| AI | 后端代理调用大模型，密钥保存在 `backend/.env`，不暴露在前端 |
| 图表 | 原生 Canvas 绘制折线图与柱状图，数据来自 `/api/admin/stats` |

## 三、快速开始

```bash
# 1. 导入数据库（会重建 jcx_level3 库并写入测试数据）
mysql -uroot -p < 24002120603-鞠传祥.sql

# 2. 安装 Python 依赖
pip install -r backend/requirements.txt

# 3. 按需修改 backend/.env 中的数据库账号与模型密钥
# 4. 启动
python backend/server.py
```

浏览器访问 <http://127.0.0.1:8020/>

## 四、测试账号

| 角色 | 账号 | 密码 |
| --- | --- | --- |
| 普通用户 | demo | 123456 |
| 管理员 | admin | admin123 |

后台入口：<http://127.0.0.1:8020/admin.html>

## 五、页面清单

| 页面 | 路径 | 说明 |
| --- | --- | --- |
| 首页 | index.html | 会员视觉、滴滴联名、热门酒店接口数据 |
| 列表页 | list.html | 搜索、分类筛选、排序、分页 |
| 详情页 | detail.html | 图集、设施、预订、收藏、同类推荐 |
| 登录 | login.html | 图形验证码 + 密码校验 |
| 注册 | register.html | 表单校验、密码加密入库 |
| 个人中心 | profile.html | 资料、统计、收藏列表 |
| 行程 | trips.html | 我的预订、取消预订、空状态 |
| 账户 | account.html | 会员权益、等级卡 |
| 灵感 | explore.html | 深色双列卡片与加入浮层 |
| 后台 | admin.html | 仪表盘 Canvas 图表、三实体 CRUD |

## 六、目录结构

```
三级项目/
├── index.html / list.html / detail.html / login.html / register.html
├── profile.html / trips.html / account.html / explore.html / admin.html
├── css/juchuanxiang.css              # 全站样式（姓名全拼）
├── js/jcx_common.js                  # 接口封装、登录态、提示、AI 客服
├── js/jcx_triple.js                  # 标签切换与浮层
├── images/                           # 本地图片素材
├── uploads/hotels/                   # 后台上传的酒店图片（运行时生成）
├── backend/server.py                 # Python HTTP 服务 + REST 接口
├── backend/.env                      # 本地数据库与模型配置（不提交）
├── db/jcx_schema.sql                 # 建库建表 + 测试数据
├── 24002120603-鞠传祥-interface.md   # 接口文档（含请求与响应示例）
├── 24002120603-鞠传祥-database.md    # 数据库文档
├── 24002120603-鞠传祥.sql            # 数据库导出（建库建表 + 测试数据）
└── 24002120603-鞠传祥-prompt.md      # 提示词记录
```

## 七、文档与提交物

| 提交物 | 文件 |
| --- | --- |
| 提示词记录 | `24002120603-鞠传祥-prompt.md` |
| 接口文档 | `24002120603-鞠传祥-interface.md` |
| 数据库文档 | `24002120603-鞠传祥-database.md` |
| 数据库导出 | `24002120603-鞠传祥.sql` |
| 源码包 | `24002120603-鞠传祥.zip`（提交时打包，排除 `.env`） |
| 演示视频 | `24002120603-鞠传祥.mp4` |
| 项目报告 | `24002120603-鞠传祥.docx` / `.pdf` |

## 八、发布链接

GitHub：<https://github.com/juchuanxiang/juchuanxiang>

## 九、说明

- 所有类名、id、JS 变量以 `jcx_` 前缀命名；数据库表同样以 `jcx_` 前缀。
- 图片、图标、字体全部本地化，不依赖任何 CDN。
- 智能客服通过后端代理调用大模型接口，密钥仅保存在本地 `backend/.env`。
