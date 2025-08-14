import sqlite3
import time

DB_NAME = 'samples.db'


def init_db():
    """初始化数据库，创建样品表（已升级）"""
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
        created_at INTEGER NOT NULL,

        -- vvv 以下是为接收人详情表单新增的字段 vvv
        sample_name TEXT,
        tracking_number TEXT,
        unit_price REAL,
        quantity INTEGER,
        specification TEXT,
        purpose TEXT,
        inventory_status TEXT,
        status_detail TEXT,
        handler_name TEXT,
        handler_userid TEXT,
        custodian_name TEXT,
        custodian_userid TEXT,
        user_name TEXT,
        user_userid TEXT,
        remarks TEXT,
        updated_at INTEGER
    )
    ''')
    conn.commit()
    conn.close()
    print("数据库和样品表已成功初始化或已存在。")


def batch_add_samples(sample_list, initiator_userid):
    """批量添加样品记录到数据库 (已更新，支持快递单号)"""
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        new_ids = []
        for sample in sample_list:
            # 在INSERT语句中增加了 tracking_number 字段
            cursor.execute('''
                INSERT INTO samples (recipient_name, recipient_userid, payment_type, payment_amount, status, initiator_userid, created_at, tracking_number)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                sample.get('recipient'),
                sample.get('recipientUserId'),
                sample.get('paymentType'),
                sample.get('paymentAmount'),
                'pending_info',
                initiator_userid,
                int(time.time()),
                sample.get('trackingNumber') # 从前端提交的数据中获取快递单号
            ))
            new_ids.append(cursor.lastrowid)

        conn.commit()
        conn.close()
        print(f"成功将 {len(sample_list)} 条样品数据存入数据库。IDs: {new_ids}")
        return True, f"成功提交 {len(sample_list)} 条样品记录。", new_ids
    except Exception as e:
        print(f"数据库操作失败: {e}")
        return False, str(e), []


def update_sample_details(task_id, details):
    """根据任务ID，更新样品的详细信息"""
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE samples SET
                sample_name = ?, tracking_number = ?, unit_price = ?, quantity = ?,
                specification = ?, purpose = ?, inventory_status = ?, status_detail = ?,
                handler_name = ?, handler_userid = ?, custodian_name = ?, custodian_userid = ?,
                user_name = ?, user_userid = ?, remarks = ?,
                status = ?, updated_at = ?
            WHERE id = ?
        ''', (
            details.get('sampleName'), details.get('trackingNumber'), details.get('unitPrice'), details.get('quantity'),
            details.get('specification'), details.get('purpose'), details.get('status'), details.get('statusDetail'),
            details.get('handlerName'), details.get('handlerUserId'), details.get('custodianName'),
            details.get('custodianUserId'),
            details.get('userName'), details.get('userUserId'), details.get('remarks'),
            'completed',  # 更新后状态变为已完成
            int(time.time()),
            task_id
        ))

        conn.commit()
        conn.close()
        print(f"成功更新了样品ID: {task_id} 的数据。")
        return True, "更新成功"
    except Exception as e:
        print(f"数据库更新失败: {e}")
        return False, str(e)

def get_pending_samples_by_userid(user_id):
    """根据用户ID查询其待处理的样品列表"""
    try:
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, initiator_userid, created_at FROM samples 
            WHERE recipient_userid = ? AND status = ? ORDER BY created_at DESC
        ''', (user_id, 'pending_info'))
        samples = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return samples
    except Exception as e:
        print(f"查询待办样品失败: {e}")
        return []

def get_sample_detail_by_id(task_id, user_id):
    """根据任务ID获取单个样品的详细信息，并验证权限"""
    try:
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        # 增加 user_id 校验，确保用户只能查询自己的任务
        cursor.execute("SELECT * FROM samples WHERE id = ? AND recipient_userid = ?", (task_id, user_id))
        sample = cursor.fetchone()
        conn.close()
        return dict(sample) if sample else None
    except Exception as e:
        print(f"查询样品详情失败: {e}")
        return None