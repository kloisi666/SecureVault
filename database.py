import sqlite3
import os
from datetime import datetime


class DatabaseManager:
    def __init__(self):
        self.db_name = "securevault.db"
        self.init_database()

    def init_database(self):
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('''CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            site_name TEXT NOT NULL,
            login_enc TEXT NOT NULL, 
            password_enc TEXT NOT NULL, 
            category TEXT NOT NULL, 
            url TEXT, 
            notes TEXT,
            favorite BOOLEAN DEFAULT FALSE, 
            created_date TEXT NOT NULL, 
            modified_date TEXT NOT NULL
        )''')

        cursor.execute('''CREATE TABLE IF NOT EXISTS recovery_phrase (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phrase_enc TEXT NOT NULL,
            created_date TEXT NOT NULL
        )''')

        conn.commit()
        conn.close()

    def load_accounts(self, encryption_manager):
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute(
            'SELECT site_name, login_enc, password_enc, category, url, notes, favorite, created_date, modified_date '
            'FROM accounts ORDER BY site_name')
        rows = cursor.fetchall()
        accounts = []
        for row in rows:
            account = {
                'site_name': row[0],
                'login': encryption_manager.decrypt_data(row[1]),
                'password': encryption_manager.decrypt_data(row[2]),
                'category': row[3],
                'url': row[4],
                'notes': row[5],
                'favorite': bool(row[6]),
                'created_date': row[7],
                'modified_date': row[8]
            }
            accounts.append(account)
        conn.close()
        return accounts

    def save_accounts(self, accounts, encryption_manager):
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('DELETE FROM accounts')
        for acc in accounts:
            cursor.execute(
                'INSERT INTO accounts '
                '(site_name, login_enc, password_enc, category, url, notes, favorite, created_date, modified_date) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (acc['site_name'], encryption_manager.encrypt_data(acc['login']),
                 encryption_manager.encrypt_data(acc['password']), acc['category'], acc['url'], acc['notes'],
                 acc['favorite'], acc['created_date'], acc['modified_date']))
        conn.commit()
        conn.close()

    def database_exists_and_has_data(self):
        if not os.path.exists(self.db_name):
            return False
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM accounts")
        count = cursor.fetchone()[0]
        conn.close()
        return count > 0

    def save_recovery_phrase(self, phrase_hash):
        """Сохранить хэш мнемонической фразы"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('DELETE FROM recovery_phrase')
        cursor.execute(
            'INSERT INTO recovery_phrase (phrase_enc, created_date) VALUES (?, ?)',
            (phrase_hash, datetime.now().isoformat())
        )
        conn.commit()
        conn.close()

    def get_recovery_phrase(self):
        """Получить хэш мнемонической фразы"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('SELECT phrase_enc FROM recovery_phrase LIMIT 1')
        result = cursor.fetchone()
        conn.close()
        return result[0] if result else None

    def reset_database(self):
        if os.path.exists(self.db_name):
            os.remove(self.db_name)
        if os.path.exists("salt.bin"):
            os.remove("salt.bin")
        self.init_database()
        return True
