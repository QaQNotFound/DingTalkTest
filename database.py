import sqlite3
import time

DB_NAME = 'samples.db'


def init_db():
    """初始化数据库，创建样品表"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS samples (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        recipient_name TEXT NOT NULL,
        recipient_userid TEXT,
        payment_type TEXT NOT NULL,
        payment_amount REAL,
        status TEXT NOT NULL,
        initiator_userid TEXT NOT NULL,
        created_at INTEGER NOT NULL
    )
    ''')
    conn.commit()
    conn.close()
    print("数据库和样品表已成功初始化或已存在。")


def batch_add_samples(sample_list, initiator_userid):
    """批量添加样品记录到数据库，并返回新记录的ID列表"""
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        new_ids = []
        for sample in sample_list:
            cursor.execute('''
                INSERT INTO samples (recipient_name, recipient_userid, payment_type, payment_amount, status, initiator_userid, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                sample.get('recipient'),
                sample.get('recipientUserId'),
                sample.get('paymentType'),
                sample.get('paymentAmount'),
                'pending_info',
                initiator_userid,
                int(time.time())
            ))
            new_ids.append(cursor.lastrowid)  # 记录刚刚插入行的ID

        conn.commit()
        conn.close()
        print(f"成功将 {len(sample_list)} 条样品数据存入数据库。IDs: {new_ids}")

        # v-- 这里是核心修正：确保这里返回了三个值 --v
        return True, f"成功提交 {len(sample_list)} 条样品记录。", new_ids

    except Exception as e:
        print(f"数据库操作失败: {e}")
        # v-- 异常情况下也要返回三个值，保持结构一致 --v
        return False, str(e), []