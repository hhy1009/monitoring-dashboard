-- schema.sql
DROP TABLE IF EXISTS server;

CREATE TABLE server (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  ip TEXT NOT NULL UNIQUE,
  -- 存储逗号分隔的服务名，例如 "python,chrome,nginx"
  services_to_monitor TEXT
);

-- 插入一些初始的模拟数据
INSERT INTO server (name, ip, services_to_monitor)
VALUES
  ('本地开发服务器 (Web)', '127.0.0.1', 'python,chrome,non_existent_service'),
  ('本地数据库服务器 (DB)', '127.0.0.2', 'python'),
  ('离线测试服务器', '192.168.1.100', 'nginx');