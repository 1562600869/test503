#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import json
import random
import sqlite3
import os
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'seating.db')


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS students
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS config
                 (id INTEGER PRIMARY KEY, rows INTEGER NOT NULL, cols INTEGER NOT NULL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS history
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  result TEXT NOT NULL,
                  created_at TEXT NOT NULL)''')
    c.execute('SELECT COUNT(*) FROM config')
    if c.fetchone()[0] == 0:
        c.execute('INSERT INTO config (id, rows, cols) VALUES (1, 5, 6)')
    conn.commit()
    conn.close()


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, data, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def _send_html(self, content, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(content.encode('utf-8'))

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == '/' or path == '/index.html':
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'index.html'), 'r', encoding='utf-8') as f:
                self._send_html(f.read())
            return

        if path == '/api/students':
            conn = get_db()
            students = [row['name'] for row in conn.execute('SELECT name FROM students ORDER BY id').fetchall()]
            conn.close()
            self._send_json({'students': students})
            return

        if path == '/api/config':
            conn = get_db()
            row = conn.execute('SELECT rows, cols FROM config WHERE id=1').fetchone()
            conn.close()
            self._send_json({'rows': row['rows'], 'cols': row['cols']})
            return

        if path == '/api/history':
            conn = get_db()
            rows = conn.execute('SELECT id, result, created_at FROM history ORDER BY id DESC LIMIT 5').fetchall()
            history = []
            for row in rows:
                created_at = row['created_at']
                if len(created_at) >= 16:
                    created_at = created_at[:16]
                history.append({
                    'id': row['id'],
                    'result': json.loads(row['result']),
                    'created_at': created_at
                })
            conn.close()
            self._send_json({'history': history})
            return

        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length).decode('utf-8')
        data = json.loads(body) if body else {}

        if path == '/api/students':
            students = data.get('students', [])
            conn = get_db()
            conn.execute('DELETE FROM students')
            for name in students:
                name = name.strip()
                if name:
                    conn.execute('INSERT INTO students (name) VALUES (?)', (name,))
            conn.commit()
            saved = [row['name'] for row in conn.execute('SELECT name FROM students ORDER BY id').fetchall()]
            conn.close()
            self._send_json({'students': saved})
            return

        if path == '/api/config':
            rows = int(data.get('rows', 5))
            cols = int(data.get('cols', 6))
            conn = get_db()
            conn.execute('UPDATE config SET rows=?, cols=? WHERE id=1', (rows, cols))
            conn.commit()
            row = conn.execute('SELECT rows, cols FROM config WHERE id=1').fetchone()
            conn.close()
            self._send_json({'rows': row['rows'], 'cols': row['cols']})
            return

        if path == '/api/draw':
            conn = get_db()
            students = [row['name'] for row in conn.execute('SELECT name FROM students ORDER BY id').fetchall()]
            config = conn.execute('SELECT rows, cols FROM config WHERE id=1').fetchone()
            rows, cols = config['rows'], config['cols']

            shuffled = students[:]
            random.shuffle(shuffled)

            total_seats = rows * cols
            seats = []
            idx = 0
            for r in range(rows):
                row_seats = []
                for c in range(cols):
                    if idx < len(shuffled):
                        row_seats.append(shuffled[idx])
                    else:
                        row_seats.append('')
                    idx += 1
                seats.append(row_seats)

            result = {'rows': rows, 'cols': cols, 'seats': seats, 'students': students}

            conn.execute('BEGIN')
            conn.execute('INSERT INTO history (result, created_at) VALUES (?, ?)',
                         (json.dumps(result, ensure_ascii=False), datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
            count = conn.execute('SELECT COUNT(*) FROM history').fetchone()[0]
            if count > 5:
                conn.execute('DELETE FROM history WHERE id IN (SELECT id FROM history ORDER BY id ASC LIMIT ?)', (count - 5,))
            conn.execute('COMMIT')

            conn.close()
            self._send_json(result)
            return

        self.send_response(404)
        self.end_headers()

    def log_message(self, format, *args):
        print(f"[{self.log_date_time_string()}] {format % args}")


def main():
    init_db()
    host = 'localhost'
    port = 8080
    print(f"座位抽签工具启动: http://{host}:{port}")
    print("按 Ctrl+C 停止")
    server = HTTPServer((host, port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
        server.server_close()


if __name__ == '__main__':
    main()
