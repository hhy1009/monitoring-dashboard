import yaml
import logging
from logging.handlers import RotatingFileHandler
import psutil
import subprocess
import sqlite3
import click
from flask import Flask, render_template, jsonify, redirect, url_for, request, flash, g
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from functools import wraps
from functools import lru_cache

# --- 1. 初始化与配置加载 ---
app = Flask(__name__)
app.config['SECRET_KEY'] = 'a-super-secret-key-that-should-be-changed'
app.config['DATABASE'] = 'monitor.db'

def load_config():
    # 注意：现在配置文件只用于告警等非服务器列表的设置
    with open('config.yaml', 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)

config = load_config()

# --- 2. 数据库辅助函数 ---
def get_db():
    """获取数据库连接"""
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(app.config['DATABASE'])
        db.row_factory = sqlite3.Row # 让我们能通过列名访问数据
    return db

@app.teardown_appcontext
def close_connection(exception):
    """在请求结束时关闭数据库连接"""
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    """初始化数据库（创建表）"""
    with app.app_context():
        db = get_db()
        # 1. 以 'rb' (read binary) 模式打开，获取原始字节
        with app.open_resource('schema.sql', mode='rb') as f:
            # 2. 读取原始字节(f.read())，然后显式地用 'utf-8' 解码(decode)
            db.cursor().executescript(f.read().decode('utf-8'))
        db.commit()

@app.cli.command('init-db')
def init_db_command():
    """定义一个Flask CLI命令来初始化数据库"""
    init_db()
    click.echo('数据库已初始化。')

# --- 3. 日志系统 (无变化) ---
handler = RotatingFileHandler('monitor_app.log', maxBytes=100000, backupCount=3, encoding='utf-8')
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
handler.setFormatter(formatter); app.logger.addHandler(handler); app.logger.setLevel(logging.INFO)

# --- 4. Flask-Login 认证系统 (升级支持RBAC) ---
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = "请登录以访问此页面。"

# 模拟用户数据库 (已升级)
USERS_DB = {
    "admin": {"password": "intern2025", "role": "admin"},
    "guest": {"password": "guest123", "role": "guest"}
}

class User(UserMixin):
    def __init__(self, id):
        self.id = id
        self.role = USERS_DB.get(id, {}).get('role') # 新增：获取角色

@login_manager.user_loader
def load_user(user_id):
    if user_id in USERS_DB:
        return User(user_id)
    return None

# --- 5. 新增：Admin 装饰器 ---
def admin_required(f):
    """自定义装饰器，检查用户是否为 'admin' 角色"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            flash('您没有权限访问此页面。', 'error')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

# --- 6. 告警与Server类 (Server类已修改) ---
def send_alert(subject, body):
    # ... (告警逻辑无变化) ...
    if config.get('alerting', {}).get('enabled', False):
        print(f"\n{'='*20} ALERT TRIGGERED {'='*20}\nSubject: {subject}\nBody: {body}\n{'='*59}\n")

class Server:
    # 修改：services_str 是一个逗号分隔的字符串
    def __init__(self, id, name, ip, services_str):
        self.id = id # 新增
        self.name = name
        self.ip = ip
        # 将 "python,chrome" 字符串拆分为列表
        self.services_to_monitor = services_str.split(',') if services_str else []
        self.last_alert_status = {service: True for service in self.services_to_monitor}
    
    # ... ( _execute_command, check_service_status, get_stats, get_details 方法无重大变化) ...
    def _execute_command(self, command):
        try: return subprocess.run(command, shell=True, capture_output=True, text=True, check=True, encoding='utf-8').stdout.strip()
        except Exception: return "Error executing command."
    def check_service_status(self, service_name):
        return any(service_name.lower() in p.info['name'].lower() for p in psutil.process_iter(['name']))
    def get_stats(self):
        try:
            statuses = {s: self.check_service_status(s) for s in self.services_to_monitor}
            for s, running in statuses.items():
                if self.last_alert_status.get(s) and not running: send_alert(f"服务停止: {s} on {self.name}", f"服务 '{s}' 在 {self.name} ({self.ip}) 上停止。")
                self.last_alert_status[s] = running
            return {'name': self.name, 'ip': self.ip, 'is_online': True, 'cpu': psutil.cpu_percent(0.1), 'mem_percent': psutil.virtual_memory().percent, 'disk_percent': psutil.disk_usage('/').percent, 'services': statuses}
        except Exception: return {'name': self.name, 'ip': self.ip, 'is_online': False}
    @lru_cache(32)
    def get_details(self):
        cmd = ("ps aux --sort=-%cpu | head -n 6", "who") if psutil.MACOS or psutil.LINUX else ('powershell "Get-Process|Sort CPU -Desc|Select -First 6"', 'query user')
        return {'name': self.name, 'ip': self.ip, 'top_processes': self._execute_command(cmd[0]), 'logged_in_users': self._execute_command(cmd[1])}


# --- 7. Flask 路由 (核心改动) ---

@app.context_processor
def inject_user():
    return dict(current_user=current_user)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        remember = 'remember' in request.form
        user_data = USERS_DB.get(username)
        if user_data and user_data['password'] == password:
            user = User(username)
            login_user(user, remember=remember)
            return redirect(url_for('index'))
        else:
            flash('无效的用户名或密码。', 'error')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user(); return redirect(url_for('login'))

@app.route('/health')
def health_check():
    return jsonify({"status": "ok"}), 200

@app.route('/')
@login_required
def index():
    return render_template('index.html')

@app.route('/api/stats')
@login_required
def api_stats():
    # 重大修改：从数据库动态加载服务器
    db = get_db()
    servers_from_db = db.execute('SELECT * FROM server ORDER BY name').fetchall()
    
    # 为每个服务器创建对象并获取状态
    all_stats = []
    for row in servers_from_db:
        # 注意：我们这里模拟离线服务器的方式改变了
        if row['ip'].startswith("192.168.1.100"):
            all_stats.append({'name': row['name'], 'ip': row['ip'], 'is_online': False})
        else:
            server_obj = Server(row['id'], row['name'], row['ip'], row['services_to_monitor'])
            all_stats.append(server_obj.get_stats())
            
    return jsonify(all_stats)
    
@app.route('/detail/<server_ip>')
@login_required
def detail(server_ip):
    # 重大修改：从数据库查找服务器
    db = get_db()
    server_row = db.execute('SELECT * FROM server WHERE ip = ?', (server_ip,)).fetchone()
    
    if server_row:
        server_obj = Server(server_row['id'], server_row['name'], server_row['ip'], server_row['services_to_monitor'])
        return render_template('detail.html', server=server_obj.get_details())
    else:
        return "Server not found", 404

# --- 8. 新增：Admin 后台路由 ---

@app.route('/admin')
@login_required
@admin_required # 使用我们自定义的装饰器
def admin():
    db = get_db()
    servers = db.execute('SELECT * FROM server ORDER BY id').fetchall()
    return render_template('admin.html', servers=servers)

@app.route('/admin/add', methods=['POST'])
@login_required
@admin_required
def add_server():
    name = request.form['name']
    ip = request.form['ip']
    services = request.form['services'] # "python,chrome"
    
    if not name or not ip:
        flash('名称和IP不能为空。', 'error')
    else:
        db = get_db()
        db.execute('INSERT INTO server (name, ip, services_to_monitor) VALUES (?, ?, ?)', (name, ip, services))
        db.commit()
        flash(f'服务器 {name} 已成功添加。', 'success')
        
    return redirect(url_for('admin'))

@app.route('/admin/delete/<int:server_id>', methods=['POST'])
@login_required
@admin_required
def delete_server(server_id):
    db = get_db()
    db.execute('DELETE FROM server WHERE id = ?', (server_id,))
    db.commit()
    flash('服务器已删除。', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/edit/<int:server_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_server(server_id):
    db = get_db()
    if request.method == 'POST':
        name = request.form['name']
        ip = request.form['ip']
        services = request.form['services']
        if not name or not ip:
            flash('名称和IP不能为空。', 'error')
        else:
            db.execute('UPDATE server SET name = ?, ip = ?, services_to_monitor = ? WHERE id = ?',
                       (name, ip, services, server_id))
            db.commit()
            flash('服务器已更新。', 'success')
            return redirect(url_for('admin'))
    
    server = db.execute('SELECT * FROM server WHERE id = ?', (server_id,)).fetchone()
    if server is None:
        flash('未找到服务器。', 'error')
        return redirect(url_for('admin'))
    
    return render_template('edit_server.html', server=server)
# --- 9. 新增：服务发现 API ---

@app.route('/api/discover_processes')
@login_required
@admin_required
def discover_processes():
    """
    扫描本地正在运行的所有进程，并返回一个去重后的唯一名称列表。
    在真实的多服务器环境中，这里会接收一个 server_id 并执行远程扫描。
    在我们的模拟中，它总是返回本机进程。
    """
    try:
        all_processes = set()
        for p in psutil.process_iter(['name']):
            all_processes.add(p.info['name'])
        
        # 返回一个排序后的列表
        return jsonify({"status": "success", "processes": sorted(list(all_processes))})
    except Exception as e:
        app.logger.error(f"发现进程失败: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500
# --- 启动 ---
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)