import sqlite3
import time
import json  # 导入json库

DB_NAME = 'samples.db'


def init_db():
    """初始化数据库，创建样品表（已升级，增加图片字段）"""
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
        tracking_number TEXT,

        sample_name TEXT,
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
        updated_at INTEGER,

        sample_image TEXT,
        invoice_image TEXT
    )
    ''')
    conn.commit()
    conn.close()
    print("数据库和样品表已成功初始化或已存在。")


def batch_add_samples(sample_list, initiator_userid):
    """批量添加样品记录到数据库"""
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        new_ids = []
        for sample in sample_list:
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
                sample.get('trackingNumber')
            ))
            new_ids.append(cursor.lastrowid)

        conn.commit()
        conn.close()
        print(f"成功将 {len(sample_list)} 条样品数据存入数据库。IDs: {new_ids}")
        return True, f"成功提交 {len(sample_list)} 条样品记录。", new_ids
    except Exception as e:
        print(f"数据库操作失败: {e}")
        return False, str(e), []


# === [修改] 更新函数以接收和存储图片路径的JSON字符串 ===
def update_sample_details(task_id, details):
    """根据任务ID，更新样品的详细信息"""
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()

        # 将图片URL数组转换为JSON字符串以便存储
        sample_images_json = json.dumps(details.get('sample_image', []))
        invoice_images_json = json.dumps(details.get('invoice_image', []))

        cursor.execute('''
            UPDATE samples SET
                sample_name = ?, tracking_number = ?, unit_price = ?, quantity = ?,
                specification = ?, purpose = ?, inventory_status = ?, status_detail = ?,
                handler_name = ?, handler_userid = ?, custodian_name = ?, custodian_userid = ?,
                user_name = ?, user_userid = ?, remarks = ?,
                sample_image = ?, invoice_image = ?,
                status = ?, updated_at = ?
            WHERE id = ?
        ''', (
            details.get('sampleName'), details.get('trackingNumber'), details.get('unitPrice'), details.get('quantity'),
            details.get('specification'), details.get('purpose'), details.get('status'), details.get('statusDetail'),
            details.get('handlerName'), details.get('handlerUserId'), details.get('custodianName'),
            details.get('custodianUserId'),
            details.get('userName'), details.get('userUserId'), details.get('remarks'),
            sample_images_json, invoice_images_json,  # 存入JSON字符串
            'completed',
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
            SELECT id, initiator_userid, created_at, tracking_number FROM samples 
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
        cursor.execute("SELECT * FROM samples WHERE id = ? AND recipient_userid = ?", (task_id, user_id))
        sample = cursor.fetchone()
        conn.close()

        if not sample:
            return None

        # 将数据库中的JSON字符串转换回Python列表
        sample_dict = dict(sample)
        try:
            sample_dict['sample_image'] = json.loads(sample_dict['sample_image']) if sample_dict['sample_image'] else []
        except (json.JSONDecodeError, TypeError):
            # 兼容旧的、非JSON格式的单张图片URL
            sample_dict['sample_image'] = [sample_dict['sample_image']] if sample_dict['sample_image'] else []

        try:
            sample_dict['invoice_image'] = json.loads(sample_dict['invoice_image']) if sample_dict[
                'invoice_image'] else []
        except (json.JSONDecodeError, TypeError):
            sample_dict['invoice_image'] = [sample_dict['invoice_image']] if sample_dict['invoice_image'] else []

        return sample_dict
    except Exception as e:
        print(f"查询样品详情失败: {e}")
        return None


def update_image_path(task_id, image_type, file_path):
    """更新指定任务的图片路径 (此函数在新流程中不再直接使用，但保留)"""
    conn = None
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()

        sql = ""
        if image_type == 'sample':
            sql = "UPDATE samples SET sample_image = ? WHERE id = ?"
        elif image_type == 'invoice':
            sql = "UPDATE samples SET invoice_image = ? WHERE id = ?"
        else:
            return False, "无效的图片类型"

        cursor.execute(sql, (file_path, task_id))
        conn.commit()
        print(f"任务 {task_id} 的 {image_type} 图片路径已更新为 {file_path}")
        return True, "图片路径更新成功"
    except Exception as e:
        print(f"数据库更新图片路径失败: {e}")
        return False, str(e)
    finally:
        if conn:
            conn.close()
