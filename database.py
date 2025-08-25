import sqlite3
import time
import json
import config
import dingtalk_service

DB_NAME = 'samples.db'
# push

def init_db():
    """初始化数据库，创建样品表和用户表"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute('''
    CREATE TABLE IF NOT EXISTS samples (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        express_type TEXT, 
        recipient_name TEXT NOT NULL,
        recipient_userid TEXT,
        payment_type TEXT,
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
        invoice_image TEXT,
        factory_contact_person TEXT,
        factory_contact_method TEXT,
        reimbursement_amount REAL,
        reimbursement_date TEXT,
        reimbursement_company TEXT
    )
    ''')

    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        user_id TEXT PRIMARY KEY,
        user_name TEXT,
        role TEXT NOT NULL DEFAULT 'recipient'
    )
    ''')

    conn.commit()
    conn.close()
    print("数据库和所有表已成功初始化或已存在。")

    initialize_admins()


def initialize_admins():
    """将config中定义的用户设置为管理员"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    for user_id in config.INITIAL_ADMIN_USER_IDS:
        cursor.execute("SELECT role FROM users WHERE user_id = ?", (user_id,))
        user = cursor.fetchone()

        user_info = dingtalk_service.get_user_detail_by_id(user_id)
        user_name = user_info['name'] if user_info else '未知管理员'

        if user:
            if user[0] != 'admin':
                cursor.execute("UPDATE users SET role = ?, user_name = ? WHERE user_id = ?",
                               ('admin', user_name, user_id))
                print(f"用户 {user_name} ({user_id}) 的角色已更新为管理员。")
        else:
            cursor.execute("INSERT INTO users (user_id, user_name, role) VALUES (?, ?, ?)",
                           (user_id, user_name, 'admin'))
            print(f"初始管理员 {user_name} ({user_id}) 已添加。")
    conn.commit()
    conn.close()


def get_user_role(user_id):
    """获取指定用户的角色，如果用户不存在则创建"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT role, user_name FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()

    if user:
        conn.close()
        return user[0]
    else:
        user_info = dingtalk_service.get_user_detail_by_id(user_id)
        user_name = user_info['name'] if user_info else '未知用户'
        role = 'recipient'
        cursor.execute("INSERT INTO users (user_id, user_name, role) VALUES (?, ?, ?)", (user_id, user_name, role))
        conn.commit()
        conn.close()
        print(f"新用户 {user_name} ({user_id}) 已自动添加到用户表。")
        return role


def get_all_users():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT user_id, user_name, role FROM users")
    users = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return users


def set_user_role(user_id, role):
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET role = ? WHERE user_id = ?", (role, user_id))
        conn.commit()
        conn.close()
        return True, "角色更新成功"
    except Exception as e:
        return False, str(e)


def get_all_samples(search_query=None, status_filter=None, payment_type_filter=None, express_type_filter=None):
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    query = "SELECT * FROM samples"
    conditions = []
    params = []

    if status_filter:
        conditions.append("status = ?")
        params.append(status_filter)

    if payment_type_filter:
        conditions.append("payment_type = ?")
        params.append(payment_type_filter)

    # ▼▼▼ 【核心修改2】增加对 express_type_filter 的处理逻辑 ▼▼▼
    if express_type_filter:
        conditions.append("express_type = ?")
        params.append(express_type_filter)

    if search_query:
        search_condition = """
        (sample_name LIKE ? OR 
         tracking_number LIKE ? OR 
         recipient_name LIKE ? OR
         reimbursement_company LIKE ? OR
         reimbursement_date LIKE ? OR
         status_detail LIKE ?)
        """
        conditions.append(search_condition)
        search_term = f"%{search_query}%"
        params.extend([search_term, search_term, search_term, search_term, search_term, search_term])

    if conditions:
        query += " WHERE " + " AND ".join(conditions)

    query += " ORDER BY created_at DESC"

    cursor.execute(query, params)
    samples_raw = cursor.fetchall()
    conn.close()

    samples_processed = []
    for sample in samples_raw:
        sample_dict = dict(sample)
        try:
            sample_dict['sample_image'] = json.loads(sample_dict['sample_image']) if sample_dict['sample_image'] else []
        except (json.JSONDecodeError, TypeError):
            sample_dict['sample_image'] = [sample_dict['sample_image']] if sample_dict['sample_image'] else []
        try:
            sample_dict['invoice_image'] = json.loads(sample_dict['invoice_image']) if sample_dict[
                'invoice_image'] else []
        except (json.JSONDecodeError, TypeError):
            sample_dict['invoice_image'] = [sample_dict['invoice_image']] if sample_dict['invoice_image'] else []
        samples_processed.append(sample_dict)

    return samples_processed


def get_sample_by_id_for_admin(task_id):
    """根据任务ID获取单个样品的详细信息，无用户权限限制"""
    try:
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM samples WHERE id = ?", (task_id,))
        sample = cursor.fetchone()
        conn.close()
        return dict(sample) if sample else None
    except Exception as e:
        print(f"管理员查询样品详情失败: {e}")
        return None


# ▼▼▼ 【核心修改 1】修改批量添加样品的函数 ▼▼▼
def batch_add_samples(sample_list, initiator_userid):
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        new_ids = []
        for sample in sample_list:
            # 不再接收 expressType，该字段默认为 NULL
            cursor.execute('''
                INSERT INTO samples (recipient_name, recipient_userid, status, initiator_userid, created_at, tracking_number, payment_type, express_type)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                sample.get('recipient'),
                sample.get('recipientUserId'),
                'pending_info',  # 初始状态为待接收人处理
                initiator_userid,
                int(time.time()),
                sample.get('trackingNumber'),
                '',  # payment_type 初始值为空
                ''  # express_type 初始值为空
            ))
            new_ids.append(cursor.lastrowid)
        conn.commit()
        conn.close()
        return True, f"成功提交 {len(sample_list)} 条记录。", new_ids
    except Exception as e:
        return False, str(e), []


# ▼▼▼ 【核心修改 2】更新详情时，将快递类型标记为“样品” ▼▼▼
def update_sample_details(task_id, details):
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        sample_images_json = json.dumps(details.get('sample_image', []))
        invoice_images_json = json.dumps(details.get('invoice_image', []))
        cursor.execute('''
            UPDATE samples SET
                sample_name = ?, tracking_number = ?, unit_price = ?, quantity = ?,
                specification = ?, purpose = ?, inventory_status = ?, status_detail = ?,
                handler_name = ?, handler_userid = ?, custodian_name = ?, custodian_userid = ?,
                user_name = ?, user_userid = ?, remarks = ?,
                sample_image = ?, invoice_image = ?,
                factory_contact_person = ?, factory_contact_method = ?,
                payment_type = ?,
                express_type = ?, -- <--- 新增此行
                status = ?, updated_at = ?
            WHERE id = ?
        ''', (
            details.get('sampleName'), details.get('trackingNumber'), details.get('unitPrice'), details.get('quantity'),
            details.get('specification'), details.get('purpose'), details.get('status'), details.get('statusDetail'),
            details.get('handlerName'), details.get('handlerUserId'), details.get('custodianName'),
            details.get('custodianUserId'),
            details.get('userName'), details.get('userUserId'), details.get('remarks'),
            sample_images_json, invoice_images_json,
            details.get('factoryContactPerson'), details.get('factoryContactMethod'),
            details.get('paymentType'),
            '样品',  # <--- 标记为“样品”
            'completed',
            int(time.time()),
            task_id
        ))
        conn.commit()
        conn.close()
        return True, "更新成功"
    except Exception as e:
        return False, str(e)


def get_pending_samples_by_userid(user_id):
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
        return []


def get_sample_detail_by_id(task_id, user_id):
    try:
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM samples WHERE id = ? AND recipient_userid = ?", (task_id, user_id))
        sample = cursor.fetchone()
        conn.close()
        if not sample:
            return None
        sample_dict = dict(sample)
        try:
            sample_dict['sample_image'] = json.loads(sample_dict['sample_image']) if sample_dict['sample_image'] else []
        except (json.JSONDecodeError, TypeError):
            sample_dict['sample_image'] = [sample_dict['sample_image']] if sample_dict['sample_image'] else []
        try:
            sample_dict['invoice_image'] = json.loads(sample_dict['invoice_image']) if sample_dict[
                'invoice_image'] else []
        except (json.JSONDecodeError, TypeError):
            sample_dict['invoice_image'] = [sample_dict['invoice_image']] if sample_dict['invoice_image'] else []
        return sample_dict
    except Exception as e:
        return None


def create_new_sample(user_id, user_name):
    """由接收人主动创建一条样品记录"""
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        current_time = int(time.time())
        cursor.execute('''
            INSERT INTO samples (recipient_name, recipient_userid, status, initiator_userid, created_at, payment_type, express_type)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (user_name, user_id, 'pending_info', user_id, current_time, '', '样品'))  # 主动创建的默认为样品
        new_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return True, new_id
    except Exception as e:
        print(f"主动创建样品失败: {e}")
        return False, str(e)


# ▼▼▼ 【核心修改 3】查询已完成列表时，带上 express_type 和 updated_at 字段 ▼▼▼
def get_completed_samples_by_userid(user_id):
    """获取指定接收人已完成的列表（包括样品和其他快递）"""
    try:
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, sample_name, created_at, tracking_number, express_type, updated_at AS completed_at 
            FROM samples 
            WHERE recipient_userid = ? AND status = ? ORDER BY updated_at DESC
        ''', (user_id, 'completed'))
        samples = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return samples
    except Exception as e:
        print(f"获取已完成列表失败: {e}")
        return []


# ▼▼▼ 【核心修改 4】新增一个函数，用于处理“其他快递” ▼▼▼
def classify_as_other(task_id, user_id):
    """将一个待办任务分类为“其他快递”并完成它"""
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        # 增加 user_id 校验，确保只有接收人自己能操作
        cursor.execute('''
            UPDATE samples SET
                express_type = ?,
                status = ?,
                updated_at = ?
            WHERE id = ? AND recipient_userid = ?
        ''', ('其他快递', 'completed', int(time.time()), task_id, user_id))

        # 检查是否有行被更新
        if cursor.rowcount == 0:
            conn.close()
            return False, "任务不存在或无权操作"

        conn.commit()
        conn.close()
        return True, "操作成功"
    except Exception as e:
        print(f"分类为“其他快递”失败: {e}")
        return False, str(e)


def update_financial_details(task_id, details, admin_user_id):
    """更新指定样品的财务审批详情"""
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE samples SET
                reimbursement_amount = ?,
                reimbursement_date = ?,
                reimbursement_company = ?,
                updated_at = ?
            WHERE id = ?
        ''', (
            details.get('amount'),
            details.get('date'),
            details.get('company'),
            int(time.time()),
            task_id
        ))
        conn.commit()
        conn.close()
        print(f"管理员 {admin_user_id} 更新了样品 {task_id} 的财务信息。")
        return True, "财务信息更新成功"
    except Exception as e:
        print(f"更新财务信息失败: {e}")
        return False, str(e)