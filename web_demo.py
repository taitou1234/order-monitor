"""Order Monitor Web Demo

用 Flask 搭建的网页 Demo，直接读取 SQLite 数据库展示订单。
"""

from flask import Flask, jsonify, render_template_string, request
import sqlite3
from pathlib import Path

app = Flask(__name__)
DB_PATH = Path(__file__).parent / "data" / "orders.db"

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Order Monitor</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f5f5f5; color: #333; }
        .container { max-width: 1200px; margin: 0 auto; padding: 20px; }

        /* 顶栏 */
        .header { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 30px; border-radius: 12px; margin-bottom: 20px; }
        .header h1 { font-size: 28px; margin-bottom: 8px; }
        .header p { opacity: 0.9; font-size: 14px; }

        /* 统计卡片 */
        .stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-bottom: 20px; }
        .stat-card { background: white; padding: 20px; border-radius: 10px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); }
        .stat-card .label { font-size: 13px; color: #888; margin-bottom: 4px; }
        .stat-card .value { font-size: 28px; font-weight: bold; }
        .stat-card .value.green { color: #4CAF50; }
        .stat-card .value.blue { color: #2196F3; }
        .stat-card .value.orange { color: #FF9800; }
        .stat-card .value.purple { color: #9C27B0; }

        /* 搜索栏 */
        .search-bar { display: flex; gap: 12px; margin-bottom: 20px; flex-wrap: wrap; }
        .search-bar input, .search-bar select { padding: 10px 14px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px; background: white; }
        .search-bar input { flex: 1; min-width: 200px; }
        .search-bar select { min-width: 120px; }
        .search-bar button { padding: 10px 20px; background: #667eea; color: white; border: none; border-radius: 8px; cursor: pointer; font-size: 14px; }
        .search-bar button:hover { background: #5a6fd6; }

        /* 表格 */
        .table-container { background: white; border-radius: 10px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); overflow: hidden; }
        table { width: 100%; border-collapse: collapse; }
        th { background: #f8f9fa; padding: 12px 16px; text-align: left; font-size: 13px; color: #666; border-bottom: 2px solid #eee; }
        td { padding: 12px 16px; border-bottom: 1px solid #f0f0f0; font-size: 14px; }
        tr:hover { background: #f8f9ff; cursor: pointer; }
        tr:last-child td { border-bottom: none; }

        /* 状态标签 */
        .status { padding: 4px 10px; border-radius: 12px; font-size: 12px; font-weight: 500; }
        .status.new { background: #E8F5E9; color: #2E7D32; }
        .status.viewed { background: #E3F2FD; color: #1565C0; }
        .status.archived { background: #F5F5F5; color: #757575; }

        /* 金额 */
        .amount { font-weight: bold; color: #E65100; }

        /* 详情弹窗 */
        .modal { display: none; position: fixed; top: 0; left: 0; width: 100%; height: 100%; background: rgba(0,0,0,0.5); z-index: 1000; justify-content: center; align-items: center; }
        .modal.active { display: flex; }
        .modal-content { background: white; padding: 30px; border-radius: 12px; max-width: 600px; width: 90%; max-height: 80vh; overflow-y: auto; }
        .modal-content h2 { margin-bottom: 16px; font-size: 20px; }
        .modal-content .detail-row { display: flex; margin-bottom: 10px; }
        .modal-content .detail-label { width: 100px; color: #888; font-size: 13px; flex-shrink: 0; }
        .modal-content .detail-value { font-size: 14px; }
        .modal-content .raw-text { background: #FFF8E1; padding: 12px; border-radius: 8px; margin-top: 16px; font-size: 13px; white-space: pre-wrap; word-break: break-all; }
        .modal-content .close-btn { margin-top: 20px; padding: 10px 24px; background: #667eea; color: white; border: none; border-radius: 8px; cursor: pointer; }

        /* 分页 */
        .pagination { display: flex; justify-content: center; gap: 8px; margin-top: 20px; }
        .pagination button { padding: 8px 14px; border: 1px solid #ddd; background: white; border-radius: 6px; cursor: pointer; }
        .pagination button.active { background: #667eea; color: white; border-color: #667eea; }
        .pagination button:disabled { opacity: 0.5; cursor: not-allowed; }

        /* 空状态 */
        .empty { text-align: center; padding: 60px; color: #999; }
        .empty .icon { font-size: 48px; margin-bottom: 16px; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📊 Order Monitor</h1>
            <p>微信小程序订单大厅自动监控系统 — 实时数据面板</p>
        </div>

        <div class="stats">
            <div class="stat-card">
                <div class="label">总订单</div>
                <div class="value purple" id="stat-total">-</div>
            </div>
            <div class="stat-card">
                <div class="label">今日新增</div>
                <div class="value green" id="stat-today">-</div>
            </div>
            <div class="stat-card">
                <div class="label">待接单</div>
                <div class="value blue" id="stat-new">-</div>
            </div>
            <div class="stat-card">
                <div class="label">已归档</div>
                <div class="value orange" id="stat-archived">-</div>
            </div>
        </div>

        <div class="search-bar">
            <input type="text" id="keyword" placeholder="🔍 搜索订单标题或内容...">
            <select id="status-filter">
                <option value="">全部状态</option>
                <option value="new">待接单</option>
                <option value="viewed">已查看</option>
                <option value="archived">已归档</option>
            </select>
            <select id="sort-by">
                <option value="created_at">按时间</option>
                <option value="amount">按金额</option>
                <option value="scan_count">按扫描次数</option>
            </select>
            <button onclick="search()">搜索</button>
        </div>

        <div class="table-container">
            <table>
                <thead>
                    <tr>
                        <th>ID</th>
                        <th>标题</th>
                        <th>金额</th>
                        <th>状态</th>
                        <th>扫描次数</th>
                        <th>首次发现</th>
                        <th>最后发现</th>
                    </tr>
                </thead>
                <tbody id="order-list"></tbody>
            </table>
            <div class="empty" id="empty-state" style="display:none;">
                <div class="icon">📭</div>
                <div>暂无订单数据</div>
            </div>
        </div>

        <div class="pagination" id="pagination"></div>
    </div>

    <!-- 详情弹窗 -->
    <div class="modal" id="detail-modal">
        <div class="modal-content">
            <h2 id="detail-title">订单详情</h2>
            <div id="detail-body"></div>
            <button class="close-btn" onclick="closeModal()">关闭</button>
        </div>
    </div>

    <script>
        let currentPage = 0;
        const pageSize = 50;

        function loadStats() {
            fetch('/api/stats')
                .then(r => r.json())
                .then(data => {
                    document.getElementById('stat-total').textContent = data.total;
                    document.getElementById('stat-today').textContent = data.today;
                    document.getElementById('stat-new').textContent = data.new;
                    document.getElementById('stat-archived').textContent = data.archived || 0;
                });
        }

        function search() {
            currentPage = 0;
            loadOrders();
        }

        function loadOrders() {
            const keyword = document.getElementById('keyword').value;
            const status = document.getElementById('status-filter').value;
            const sortBy = document.getElementById('sort-by').value;

            const params = new URLSearchParams({
                keyword, status, sort_by: sortBy,
                limit: pageSize, offset: currentPage * pageSize
            });

            fetch('/api/orders?' + params)
                .then(r => r.json())
                .then(data => {
                    renderOrders(data.orders);
                    renderPagination(data.total);
                });
        }

        function renderOrders(orders) {
            const tbody = document.getElementById('order-list');
            const empty = document.getElementById('empty-state');

            if (orders.length === 0) {
                tbody.innerHTML = '';
                empty.style.display = 'block';
                return;
            }
            empty.style.display = 'none';

            tbody.innerHTML = orders.map(o => `
                <tr onclick="showDetail(${o.id})">
                    <td>${o.id}</td>
                    <td><strong>${escapeHtml(o.title)}</strong></td>
                    <td class="amount">${o.amount != null ? '¥' + o.amount.toFixed(2) : '-'}</td>
                    <td><span class="status ${o.status}">${statusLabel(o.status)}</span></td>
                    <td>${o.scan_count}</td>
                    <td>${formatTime(o.first_seen_at)}</td>
                    <td>${formatTime(o.last_seen_at)}</td>
                </tr>
            `).join('');
        }

        function renderPagination(total) {
            const pages = Math.ceil(total / pageSize);
            const div = document.getElementById('pagination');
            if (pages <= 1) { div.innerHTML = ''; return; }

            let html = `<button ${currentPage === 0 ? 'disabled' : ''} onclick="goPage(${currentPage - 1})">上一页</button>`;
            for (let i = 0; i < pages && i < 10; i++) {
                html += `<button class="${i === currentPage ? 'active' : ''}" onclick="goPage(${i})">${i + 1}</button>`;
            }
            html += `<button ${currentPage >= pages - 1 ? 'disabled' : ''} onclick="goPage(${currentPage + 1})">下一页</button>`;
            div.innerHTML = html;
        }

        function goPage(page) {
            currentPage = page;
            loadOrders();
        }

        function showDetail(id) {
            fetch('/api/orders/' + id)
                .then(r => r.json())
                .then(o => {
                    document.getElementById('detail-title').textContent = o.title;
                    document.getElementById('detail-body').innerHTML = `
                        <div class="detail-row"><div class="detail-label">ID</div><div class="detail-value">${o.id}</div></div>
                        <div class="detail-row"><div class="detail-label">金额</div><div class="detail-value amount">${o.amount != null ? '¥' + o.amount.toFixed(2) : '-'}</div></div>
                        <div class="detail-row"><div class="detail-label">状态</div><div class="detail-value"><span class="status ${o.status}">${statusLabel(o.status)}</span></div></div>
                        <div class="detail-row"><div class="detail-label">Hash</div><div class="detail-value" style="font-family:monospace;font-size:12px;word-break:break-all;">${o.hash}</div></div>
                        <div class="detail-row"><div class="detail-label">扫描次数</div><div class="detail-value">${o.scan_count}</div></div>
                        <div class="detail-row"><div class="detail-label">首次发现</div><div class="detail-value">${o.first_seen_at}</div></div>
                        <div class="detail-row"><div class="detail-label">最后发现</div><div class="detail-value">${o.last_seen_at}</div></div>
                        <div class="detail-row"><div class="detail-label">订单内容</div><div class="detail-value">${escapeHtml(o.content || '-')}</div></div>
                        ${o.raw_text && o.raw_text !== o.content ? `<div class="raw-text"><strong>OCR 原文：</strong><br>${escapeHtml(o.raw_text)}</div>` : ''}
                    `;
                    document.getElementById('detail-modal').classList.add('active');
                });
        }

        function closeModal() {
            document.getElementById('detail-modal').classList.remove('active');
        }

        function statusLabel(s) {
            return {new: '待接单', viewed: '已查看', archived: '已归档'}[s] || s;
        }

        function formatTime(t) {
            if (!t) return '-';
            return t.replace('T', ' ').substring(0, 19);
        }

        function escapeHtml(s) {
            if (!s) return '';
            return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
        }

        // 回车搜索
        document.getElementById('keyword').addEventListener('keyup', e => {
            if (e.key === 'Enter') search();
        });

        // 点击弹窗外关闭
        document.getElementById('detail-modal').addEventListener('click', e => {
            if (e.target === e.currentTarget) closeModal();
        });

        // 初始加载
        loadStats();
        loadOrders();

        // 每 10 秒自动刷新
        setInterval(() => { loadStats(); loadOrders(); }, 10000);
    </script>
</body>
</html>
"""


def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


@app.route("/")
def index():
    return render_template_string(HTML_TEMPLATE)


@app.route("/api/stats")
def stats():
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    today = conn.execute(
        "SELECT COUNT(*) FROM orders WHERE DATE(created_at) = DATE('now','localtime')"
    ).fetchone()[0]
    new = conn.execute(
        "SELECT COUNT(*) FROM orders WHERE status = 'new'"
    ).fetchone()[0]
    archived = conn.execute(
        "SELECT COUNT(*) FROM orders WHERE status = 'archived'"
    ).fetchone()[0]
    conn.close()
    return jsonify({"total": total, "today": today, "new": new, "archived": archived})


@app.route("/api/orders")
def orders():
    keyword = request.args.get("keyword", "")
    status = request.args.get("status", "")
    sort_by = request.args.get("sort_by", "created_at")
    limit = int(request.args.get("limit", 50))
    offset = int(request.args.get("offset", 0))

    conditions = []
    params = []

    if keyword:
        conditions.append("(title LIKE ? OR content LIKE ?)")
        params.extend([f"%{keyword}%", f"%{keyword}%"])
    if status:
        conditions.append("status = ?")
        params.append(status)

    where = " AND ".join(conditions) if conditions else "1=1"

    allowed = {"created_at", "updated_at", "amount", "scan_count", "title"}
    if sort_by not in allowed:
        sort_by = "created_at"

    conn = get_db()

    total = conn.execute(
        f"SELECT COUNT(*) FROM orders WHERE {where}", params
    ).fetchone()[0]

    rows = conn.execute(
        f"SELECT * FROM orders WHERE {where} ORDER BY {sort_by} DESC LIMIT ? OFFSET ?",
        params + [limit, offset],
    ).fetchall()

    conn.close()
    return jsonify({
        "total": total,
        "orders": [dict(r) for r in rows],
    })


@app.route("/api/orders/<int:order_id>")
def order_detail(order_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    conn.close()
    if row:
        return jsonify(dict(row))
    return jsonify({"error": "not found"}), 404


if __name__ == "__main__":
    print("🚀 Order Monitor Web Demo")
    print(f"📊 Database: {DB_PATH}")
    print("🌐 Open: http://localhost:5000")
    app.run(host="0.0.0.0", port=5000, debug=False)
