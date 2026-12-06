# agents.md

## 项目信息
- 项目：万豪旅享家移动端复刻（高级网页设计 I 三级项目）
- 作者：鞠传祥　学号：24002120603
- 技术栈：原生 HTML / CSS / JavaScript + Python 标准库 HTTP 服务 + MySQL 8.0

## 命名规范
- 所有 CSS 类名、HTML id、JS 变量与函数统一以 `jcx_` 开头。
- 数据库表统一以 `jcx_` 开头（jcx_users / jcx_categories / jcx_hotels / jcx_bookings / jcx_favorites / jcx_tokens）。
- 源码文件名统一使用英文小写与短横线；提交物按“学号-姓名-类型”命名。
- 接口统一返回 `{ code, message, data }`，`code = 0` 表示成功。

## 代码注释
- 每个 HTML 文件头部注释包含：作者、学号、创建时间、使用模型、功能。
- 每个 JS 函数上方使用 JSDoc 注释，写明功能、参数与返回值。
- CSS 按模块分区，使用注释标注区块用途。

## 资源约束
- 图片、图标、字体全部本地化，禁止引用 CDN 或远程图片。
- 图标使用内联 SVG，字体使用系统字体。
- 页面中的图片均存放于 `images/` 目录。

## 目录结构
```
三级项目/
├── index.html / list.html / detail.html / login.html / register.html
├── profile.html / trips.html / account.html / explore.html / admin.html
├── css/juchuanxiang.css
├── js/jcx_common.js、jcx_triple.js
├── images/
├── backend/server.py、.env（本地配置，不提交）
├── db/jcx_schema.sql
├── 24002120603-鞠传祥-interface.md
├── 24002120603-鞠传祥-database.md
├── 24002120603-鞠传祥.sql
└── 24002120603-鞠传祥-prompt.md
```

## 运行方式
1. 导入数据库：`mysql -uroot -p < 24002120603-鞠传祥.sql`
2. 安装依赖：`pip install -r backend/requirements.txt`
3. 启动服务：`python backend/server.py`，访问 http://127.0.0.1:8020/
