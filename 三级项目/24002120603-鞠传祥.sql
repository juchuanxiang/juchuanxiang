-- 鞠传祥 24002120603 2026-12-03
-- 三级项目数据库：万豪旅享家移动端复刻（MySQL 8.0）
-- 执行顺序：建库 -> 建表 -> 测试数据

DROP DATABASE IF EXISTS jcx_level3;
CREATE DATABASE jcx_level3 DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE jcx_level3;

-- 1. 用户表
CREATE TABLE jcx_users (
    id INT PRIMARY KEY AUTO_INCREMENT,
    username VARCHAR(50) NOT NULL UNIQUE COMMENT '登录名',
    password_hash VARCHAR(128) NOT NULL COMMENT 'PBKDF2 加密后的密码',
    salt VARCHAR(32) NOT NULL COMMENT '密码盐',
    real_name VARCHAR(50) DEFAULT '' COMMENT '姓名',
    phone VARCHAR(20) DEFAULT '' COMMENT '手机号',
    email VARCHAR(100) DEFAULT '',
    role ENUM('user', 'admin') DEFAULT 'user' COMMENT '角色',
    status TINYINT DEFAULT 1 COMMENT '1 正常 0 禁用',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
) COMMENT='用户表';

-- 2. 酒店分类表
CREATE TABLE jcx_categories (
    id INT PRIMARY KEY AUTO_INCREMENT,
    name VARCHAR(50) NOT NULL,
    sort INT DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
) COMMENT='酒店分类表';

-- 3. 酒店表
CREATE TABLE jcx_hotels (
    id INT PRIMARY KEY AUTO_INCREMENT,
    category_id INT NOT NULL,
    name VARCHAR(100) NOT NULL,
    city VARCHAR(50) NOT NULL,
    address VARCHAR(200) DEFAULT '',
    price DECIMAL(10, 2) NOT NULL,
    score DECIMAL(3, 1) DEFAULT 4.5,
    cover VARCHAR(200) NOT NULL COMMENT '封面图（本地路径）',
    gallery TEXT COMMENT '图集 JSON 数组',
    tags VARCHAR(200) DEFAULT '',
    summary VARCHAR(300) DEFAULT '',
    detail TEXT,
    facilities VARCHAR(300) DEFAULT '',
    status TINYINT DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_hotel_category FOREIGN KEY (category_id) REFERENCES jcx_categories (id)
) COMMENT='酒店表';

-- 4. 预订表
CREATE TABLE jcx_bookings (
    id INT PRIMARY KEY AUTO_INCREMENT,
    user_id INT NOT NULL,
    hotel_id INT NOT NULL,
    check_in DATE NOT NULL,
    check_out DATE NOT NULL,
    guests INT DEFAULT 1,
    amount DECIMAL(10, 2) NOT NULL,
    status ENUM('pending', 'confirmed', 'cancelled') DEFAULT 'confirmed',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_booking_user FOREIGN KEY (user_id) REFERENCES jcx_users (id),
    CONSTRAINT fk_booking_hotel FOREIGN KEY (hotel_id) REFERENCES jcx_hotels (id)
) COMMENT='预订表';

-- 5. 收藏表
CREATE TABLE jcx_favorites (
    id INT PRIMARY KEY AUTO_INCREMENT,
    user_id INT NOT NULL,
    hotel_id INT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_user_hotel (user_id, hotel_id),
    CONSTRAINT fk_fav_user FOREIGN KEY (user_id) REFERENCES jcx_users (id),
    CONSTRAINT fk_fav_hotel FOREIGN KEY (hotel_id) REFERENCES jcx_hotels (id)
) COMMENT='收藏表';

-- 6. 登录令牌表
CREATE TABLE jcx_tokens (
    id INT PRIMARY KEY AUTO_INCREMENT,
    user_id INT NOT NULL,
    token VARCHAR(64) NOT NULL UNIQUE,
    expires_at DATETIME NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_token_user FOREIGN KEY (user_id) REFERENCES jcx_users (id)
) COMMENT='登录令牌表';

-- ------------------------- 测试数据 -------------------------
-- 密码：123456（演示用户）｜admin123（管理员），PBKDF2-SHA256 120000 次
INSERT INTO jcx_users (username, password_hash, salt, real_name, phone, email, role) VALUES
('demo', '85ebfb0cd0c26efa2dad4decac692e2888d4d86b6089661feab256dcfb82ca33', 'jcx2026', '鞠传祥', '13800000001', 'demo@jcx.com', 'user'),
('admin', '2cdec30852ee0798c3ee8f99680f5fc4f49fb778b5e3cb9cca04187516429c0e', 'jcx2026', '管理员', '13800000002', 'admin@jcx.com', 'admin');

INSERT INTO jcx_categories (name, sort) VALUES
('城市度假', 1), ('湖畔山居', 2), ('商务出行', 3), ('亲子家庭', 4);

INSERT INTO jcx_hotels (category_id, name, city, address, price, score, cover, gallery, tags, summary, detail, facilities) VALUES
(2, '湖畔云居·西湖店', '杭州', '杭州市西湖区杨公堤 18 号', 1288.00, 4.9, 'images/hotel-1.jpg',
 '["images/hotel-1.jpg","images/hotel-3.jpg","images/hotel-6.jpg"]', '湖景,下午茶,免费停车',
 '推窗即见西湖，米其林餐厅与湖景下午茶。',
 '酒店坐落于西湖杨公堤畔，步行五分钟可达苏堤。客房采用暖木色设计，落地窗正对湖面，清晨可看薄雾漫过水面。餐厅由米其林主厨主理，主打杭帮菜与时令湖鲜；顶层酒廊提供日落下午茶。酒店配备室内恒温泳池、健身房与儿童俱乐部，适合家庭与情侣度假。',
 '无线网络,健身房,恒温泳池,餐厅,停车场,儿童俱乐部'),
(3, '城市之光·外滩店', '上海', '上海市黄浦区中山东一路 88 号', 1588.00, 4.8, 'images/hotel-2.jpg',
 '["images/hotel-2.jpg","images/hotel-7.jpg","images/hotel-3.jpg"]', '江景,行政酒廊,地铁直达',
 '外滩核心地段，行政酒廊俯瞰黄浦江夜景。',
 '酒店位于外滩金融带，距离南京东路地铁站约 300 米。客房以浅色石材与木质饰面打造，高层客房可同时看到陆家嘴天际线与外滩万国建筑群。行政酒廊提供全天餐饮与会议室，适合商务出行。夜间可沿滨江步道散步，感受城市灯光。',
 '无线网络,行政酒廊,健身房,餐厅,会议室,停车场'),
(3, '都会雅居·天河店', '广州', '广州市天河区天河路 208 号', 999.00, 4.6, 'images/hotel-3.jpg',
 '["images/hotel-3.jpg","images/hotel-6.jpg","images/hotel-2.jpg"]', '商圈中心,自助早餐,洗衣服务',
 '天河商圈中心，出行购物都方便。',
 '酒店毗邻天河城与正佳广场，步行可达体育西路地铁站。大堂以暖色灯光与大理石台面营造松弛感，客房配备智能客控与办公桌。自助早餐提供广式点心与西式热食，适合商旅与周末短途。酒店提供洗衣与行李寄存服务。',
 '无线网络,健身房,自助早餐,洗衣服务,停车场'),
(1, '珠澳海景·横琴店', '珠海', '珠海市横琴新区环岛东路 66 号', 1388.00, 4.7, 'images/hotel-5.jpg',
 '["images/hotel-5.jpg","images/hotel-2.jpg","images/hotel-7.jpg"]', '海景,无边泳池,夜景',
 '隔海望澳门塔，无边泳池看落日。',
 '酒店位于横琴口岸附近，高层客房可远眺澳门塔与十字门水道。顶层无边泳池在日落时分尤其出片，池畔吧供应轻食与特调。房间采用深色木饰面，安静舒适；家庭房可加床。酒店提供口岸接驳与景点门票代订服务。',
 '无线网络,无边泳池,餐厅,酒吧,接驳车,停车场'),
(2, '山语温泉·莫干山', '湖州', '湖州市德清县莫干山镇庾村 12 号', 1688.00, 4.9, 'images/hotel-4.jpg',
 '["images/hotel-4.jpg","images/hotel-9.jpg","images/hotel-1.jpg"]', '温泉,山景,私汤',
 '竹海深处的温泉民宿，每间房带私汤。',
 '酒店藏于莫干山竹海，由老宅改造而成，保留木梁与石墙。每间客房配有独立温泉泡池，引自山间深层矿泉。公共区域设有书吧、壁炉与观景露台，晚餐提供本地食材制作的套餐。适合周末放空与情侣度假，冬季尤佳。',
 '无线网络,温泉,餐厅,书吧,观景露台,停车场'),
(4, '悦享亲子·迪士尼店', '上海', '上海市浦东新区川沙镇乐园路 9 号', 1188.00, 4.7, 'images/hotel-6.jpg',
 '["images/hotel-6.jpg","images/hotel-8.jpg","images/hotel-9.jpg"]', '亲子,乐园班车,儿童乐园',
 '迪士尼度假区旁，班车直达乐园门口。',
 '酒店距上海迪士尼乐园约 10 分钟车程，每天提供多班接驳车。亲子房配备帐篷床与儿童洗漱用品，公共区域设有室内儿童乐园与绘本角。早餐提供儿童餐台，餐厅可提供宝宝椅与辅食加热服务。适合家庭出游。',
 '无线网络,儿童乐园,餐厅,班车,停车场,洗衣服务'),
(3, '云端行政·福田店', '深圳', '深圳市福田区福华三路 168 号', 1488.00, 4.8, 'images/hotel-7.jpg',
 '["images/hotel-7.jpg","images/hotel-3.jpg","images/hotel-2.jpg"]', '行政楼层,会议室,地铁直达',
 '福田 CBD 高层酒店，行政楼层安静高效。',
 '酒店位于福田 CBD，连接会展中心与购物公园。客房位于高区，视野开阔；行政楼层提供独立check-in、会议室与晚间鸡尾酒。健身房 24 小时开放，适合差旅节奏。楼下即地铁站，前往机场约 30 分钟。',
 '无线网络,行政酒廊,24小时健身房,会议室,餐厅,停车场'),
(1, '古城庭院·平江路', '苏州', '苏州市姑苏区平江路 26 号', 1088.00, 4.6, 'images/hotel-8.jpg',
 '["images/hotel-8.jpg","images/hotel-1.jpg","images/hotel-6.jpg"]', '园林,水巷,昆曲体验',
 '平江路水巷旁，苏式园林庭院。',
 '酒店由三进苏式院落改造，白墙黛瓦、廊棚临水。客房以原木与棉麻为主，部分房型带小院。傍晚可在庭院听评弹，周末提供昆曲体验与苏绣手作课程。早餐为苏式汤面与糕点，步行可至拙政园与苏州博物馆。',
 '无线网络,庭院,餐厅,茶室,文化体验,停车场'),
(4, '海岸度假·亚龙湾', '三亚', '三亚市亚龙湾国家旅游度假区 6 号', 2188.00, 4.9, 'images/hotel-9.jpg',
 '["images/hotel-9.jpg","images/hotel-5.jpg","images/hotel-2.jpg"]', '私人沙滩,亲子,水上活动',
 '亚龙湾私家沙滩，一价全包亲子度假。',
 '酒店拥有约 300 米私家沙滩与热带花园，客房分布在花园与海景两区。儿童俱乐部提供全天托管与手工课程，泳池区设儿童浅水池与滑梯。餐厅提供自助与点餐，含海鲜烧烤之夜。可预约浮潜、帆船与出海项目，适合家庭长住。',
 '无线网络,私家沙滩,泳池,儿童俱乐部,餐厅,水上活动'),
(2, '林间小筑·青城山', '成都', '成都市都江堰市青城山镇青景路 3 号', 888.00, 4.5, 'images/hotel-1.jpg',
 '["images/hotel-1.jpg","images/hotel-4.jpg","images/hotel-9.jpg"]', '山景,茶室,徒步',
 '青城山脚下的安静小筑，推窗见山。',
 '酒店位于青城山前山脚下，步行可达山门。房间以竹木与素色布艺为主，阳台正对山林。公共茶室提供青城茶与手冲咖啡，晚间可在露台看星星。前台可提供徒步路线建议与登山杖租借，适合短途静心之旅。',
 '无线网络,茶室,餐厅,徒步路线,停车场'),
(1, '艺境设计·798店', '北京', '北京市朝阳区酒仙桥路 4 号 798 艺术区', 1288.00, 4.7, 'images/hotel-3.jpg',
 '["images/hotel-3.jpg","images/hotel-8.jpg","images/hotel-7.jpg"]', '艺术设计,展览,咖啡',
 '藏在 798 艺术区的设计酒店，处处是展览。',
 '酒店由旧厂房改造，保留工业结构与天窗采光，公共区域常年轮换青年艺术家作品。客房以黑白灰为主，配备黑胶唱机与设计杂志。一楼咖啡厅对社区开放，周末有小型演出与市集。步行可达尤伦斯与木木美术馆。',
 '无线网络,艺术展览,咖啡厅,健身房,停车场'),
(4, '海滨假日·鼓浪屿', '厦门', '厦门市思明区鼓浪屿复兴路 58 号', 1398.00, 4.8, 'images/hotel-9.jpg',
 '["images/hotel-9.jpg","images/hotel-5.jpg","images/hotel-6.jpg"]', '海景,老别墅,露台',
 '鼓浪屿老别墅改造，露台看海听琴。',
 '酒店由上世纪老别墅修缮而成，保留拱廊、花砖与百年榕树。客房分布在小院与主楼，部分房型带海景露台。清晨可听到远处琴声，傍晚在天台看日落。酒店不接待车辆，管家会到码头接行李，适合慢节奏度假。',
 '无线网络,海景露台,餐厅,管家服务,行李接送');

INSERT INTO jcx_bookings (user_id, hotel_id, check_in, check_out, guests, amount, status) VALUES
(1, 1, '2026-12-12', '2026-12-14', 2, 2576.00, 'confirmed'),
(1, 5, '2027-01-02', '2027-01-04', 2, 3376.00, 'pending'),
(2, 2, '2026-12-20', '2026-12-21', 1, 1588.00, 'confirmed');

INSERT INTO jcx_favorites (user_id, hotel_id) VALUES (1, 1), (1, 9), (2, 3);
