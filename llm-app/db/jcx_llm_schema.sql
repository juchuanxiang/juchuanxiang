-- 鞠传祥 24002120603 2026-12-03
-- LLM 应用设计：酒店评论结构化分析（Harness Engineering）
-- 数据库：MySQL 8.0，库名 jcx_llm
-- 执行顺序：建库 -> 建表 -> 测试数据

DROP DATABASE IF EXISTS jcx_llm;
CREATE DATABASE jcx_llm DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE jcx_llm;

-- 1. 会话表
CREATE TABLE jcx_sessions (
    id INT PRIMARY KEY AUTO_INCREMENT,
    title VARCHAR(100) NOT NULL DEFAULT '新的分析会话',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) COMMENT='分析会话表';

-- 2. 消息表
CREATE TABLE jcx_messages (
    id INT PRIMARY KEY AUTO_INCREMENT,
    session_id INT NOT NULL,
    role ENUM('user', 'assistant') NOT NULL,
    content MEDIUMTEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_msg_session FOREIGN KEY (session_id) REFERENCES jcx_sessions (id) ON DELETE CASCADE
) COMMENT='会话消息表';

-- 3. 评论分析结果表
CREATE TABLE jcx_analyses (
    id INT PRIMARY KEY AUTO_INCREMENT,
    session_id INT NOT NULL,
    hotel_name VARCHAR(100) NOT NULL,
    review_text TEXT NOT NULL,
    sentiment ENUM('positive', 'neutral', 'negative') NOT NULL,
    confidence DECIMAL(4, 2) NOT NULL,
    aspects JSON,
    entities JSON,
    summary VARCHAR(300) DEFAULT '',
    need_review TINYINT DEFAULT 0,
    prompt_variant VARCHAR(20) DEFAULT 'standard',
    prompt_tokens INT DEFAULT 0,
    completion_tokens INT DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_analysis_session FOREIGN KEY (session_id) REFERENCES jcx_sessions (id) ON DELETE CASCADE
) COMMENT='评论结构化分析表';

-- ------------------------- 测试数据 -------------------------
INSERT INTO jcx_sessions (title, created_at, updated_at) VALUES
('酒店评论分析 · 12-03', '2026-12-03 09:20:00', '2026-12-03 09:46:00'),
('周末入住反馈整理', '2026-12-03 10:05:00', '2026-12-03 10:22:00'),
('亲子房体验分析', '2026-12-03 11:10:00', '2026-12-03 11:18:00');

INSERT INTO jcx_messages (session_id, role, content, created_at) VALUES
(1, 'user', '这次住在西湖边，房间推窗就是湖景，早餐的片儿川很地道，就是周末人有点多。', '2026-12-03 09:21:00'),
(1, 'assistant', '{"sentiment":"positive","confidence":0.94,"aspects":["湖景","早餐","人流"],"entities":[{"name":"湖畔云居·西湖店","type":"hotel"}],"summary":"湖景与早餐出色，周末人流较多。","need_review":false}', '2026-12-03 09:21:08'),
(1, 'user', '外滩这家位置没得说，但房间隔音一般，夜里能听到走廊声音。', '2026-12-03 09:32:00'),
(1, 'assistant', '{"sentiment":"neutral","confidence":0.71,"aspects":["位置","隔音"],"entities":[{"name":"城市之光·外滩店","type":"hotel"}],"summary":"位置优越，隔音有待改善。","need_review":false}', '2026-12-03 09:32:06'),
(2, 'user', '卫生真的不行，浴巾上有头发，前台处理也很慢，不会再住了。', '2026-12-03 10:08:00'),
(2, 'assistant', '{"sentiment":"negative","confidence":0.9,"aspects":["卫生","服务"],"entities":[{"name":"都会雅居·天河店","type":"hotel"}],"summary":"卫生与服务问题突出，用户明确表示不再入住。","need_review":true}', '2026-12-03 10:08:07'),
(2, 'user', '温泉私汤很棒，山里很安静，晚上泡汤看星星，值得再来。', '2026-12-03 10:16:00'),
(2, 'assistant', '{"sentiment":"positive","confidence":0.95,"aspects":["温泉","环境"],"entities":[{"name":"山语温泉·莫干山","type":"hotel"}],"summary":"私汤与山景体验优秀，愿意复购。","need_review":false}', '2026-12-03 10:16:06'),
(3, 'user', '亲子房有帐篷和滑梯，孩子玩得很开心，就是泳池人太多。', '2026-12-03 11:11:00'),
(3, 'assistant', '{"sentiment":"positive","confidence":0.86,"aspects":["亲子设施","泳池"],"entities":[{"name":"悦享亲子·迪士尼店","type":"hotel"}],"summary":"亲子设施受孩子欢迎，泳池较拥挤。","need_review":false}', '2026-12-03 11:11:07');

INSERT INTO jcx_analyses (session_id, hotel_name, review_text, sentiment, confidence, aspects, entities, summary, need_review, prompt_variant, prompt_tokens, completion_tokens, created_at) VALUES
(1, '湖畔云居·西湖店', '这次住在西湖边，房间推窗就是湖景，早餐的片儿川很地道，就是周末人有点多。', 'positive', 0.94,
 '["湖景","早餐","人流"]', '[{"name":"湖畔云居·西湖店","type":"hotel"}]', '湖景与早餐出色，周末人流较多。', 0, 'standard', 486, 86, '2026-12-03 09:21:08'),
(1, '城市之光·外滩店', '外滩这家位置没得说，但房间隔音一般，夜里能听到走廊声音。', 'neutral', 0.71,
 '["位置","隔音"]', '[{"name":"城市之光·外滩店","type":"hotel"}]', '位置优越，隔音有待改善。', 0, 'standard', 492, 78, '2026-12-03 09:32:06'),
(2, '都会雅居·天河店', '卫生真的不行，浴巾上有头发，前台处理也很慢，不会再住了。', 'negative', 0.90,
 '["卫生","服务"]', '[{"name":"都会雅居·天河店","type":"hotel"}]', '卫生与服务问题突出，用户明确表示不再入住。', 1, 'standard', 501, 92, '2026-12-03 10:08:07'),
(2, '山语温泉·莫干山', '温泉私汤很棒，山里很安静，晚上泡汤看星星，值得再来。', 'positive', 0.95,
 '["温泉","环境"]', '[{"name":"山语温泉·莫干山","type":"hotel"}]', '私汤与山景体验优秀，愿意复购。', 0, 'standard', 478, 74, '2026-12-03 10:16:06'),
(3, '悦享亲子·迪士尼店', '亲子房有帐篷和滑梯，孩子玩得很开心，就是泳池人太多。', 'positive', 0.86,
 '["亲子设施","泳池"]', '[{"name":"悦享亲子·迪士尼店","type":"hotel"}]', '亲子设施受孩子欢迎，泳池较拥挤。', 0, 'concise', 402, 68, '2026-12-03 11:11:07'),
(3, '珠澳海景·横琴店', '海景一般，泳池比图片小很多，这个价格不太值。', 'negative', 0.81,
 '["海景","泳池","价格"]', '[{"name":"珠澳海景·横琴店","type":"hotel"}]', '实际泳池与图片存在差距，用户认为性价比偏低。', 1, 'concise', 398, 71, '2026-12-03 11:17:30');
