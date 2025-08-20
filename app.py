from flask import Flask, request, jsonify, send_from_directory, make_response, session, redirect
from flask_session import Session  # 导入Session
from flask_cors import CORS
import os
import uuid
import database
import dingtalk_service
import config, time, random, string
from datetime import datetime
import pandas as pd
from io import BytesIO

app = Flask(__name__)
CORS(app, supports_credentials=True)  # 允许跨域携带cookie

# === [新增] Session 配置 ===
app.config["SECRET_KEY"] = os.urandom(24)
app.config["SESSION_TYPE"] = "filesystem"
UPLOAD_FOLDER = 'uploads'  # 确保 UPLOAD_FOLDER 在 Session(app) 之前定义
Session(app)

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)
    print(f"创建上传文件夹: {UPLOAD_FOLDER}")


@app.route('/')
def index():
    return send_from_directory('.', 'index.html')


@app.route('/admin')
def admin_page():
    return send_from_directory('.', 'admin.html')


@app.route('/Pic/<path:filename>')
def serve_pic(filename):
    return send_from_directory('Pic', filename)


@app.route('/uploads/<path:filename>')
def serve_upload(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)


# --- H5微应用相关API (保持不变) ---
@app.route('/api/get_jsapi_config', methods=['POST'])
def get_jsapi_config():
    current_url = request.json.get('url')
    if not current_url: return jsonify({"error": "Missing url"}), 400
    access_token = dingtalk_service.get_access_token()
    if not access_token: return jsonify({"error": "Could not get access_token"}), 500
    jsapi_ticket = dingtalk_service.get_jsapi_ticket(access_token)
    if not jsapi_ticket: return jsonify({"error": "Could not get jsapi_ticket"}), 500
    timestamp = int(time.time())
    nonce_str = ''.join(random.choice(string.ascii_letters + string.digits) for _ in range(16))
    signature = dingtalk_service.generate_signature(jsapi_ticket, nonce_str, timestamp, current_url)
    config_data = {
        "corpId": config.CORP_ID, "agentId": config.AGENT_ID, "timeStamp": timestamp,
        "nonceStr": nonce_str, "signature": signature, "url": current_url
    }
    return jsonify(config_data)


@app.route('/api/login', methods=['POST'])
def login():
    auth_code = request.json.get('authCode')
    if not auth_code: return jsonify({"error": "Missing authCode"}), 400
    user_info = dingtalk_service.get_user_info_by_code(auth_code)
    if user_info:
        return jsonify(user_info)
    else:
        return jsonify({"error": "Failed to get user info from DingTalk"}), 500


@app.route('/api/check_permission', methods=['GET'])
def check_permission():
    user_id = request.args.get('userId')
    if not user_id: return jsonify({"error": "Missing userId"}), 400
    role = database.get_user_role(user_id)
    return jsonify({"role": role})


# --- 管理员后台相关API ---
@app.route('/api/admin/login', methods=['POST'])
def admin_sso_login():
    code = request.json.get('code')
    if not code:
        return jsonify({"success": False, "error": "缺少免登授权码"}), 400

    # 1. 获取SSO Token
    sso_success, sso_result = dingtalk_service.get_sso_token()
    if not sso_success:
        return jsonify({"success": False, "error": "获取SSO Token失败", "details": sso_result}), 500
    sso_token = sso_result

    # 2. 获取用户信息
    user_success, user_info_response = dingtalk_service.get_sso_user_info(sso_token, code)

    # 校验返回结果的结构
    if not user_success or 'user_info' not in user_info_response or 'userid' not in user_info_response['user_info']:
        return jsonify({"success": False, "error": "获取用户信息失败", "details": user_info_response}), 500

    # 从 'user_info' 这个内层对象中提取信息
    user_details = user_info_response['user_info']
    user_id = user_details['userid']
    user_name = user_details.get('name', '未知用户')

    # 3. 检查角色权限
    role = database.get_user_role(user_id)
    if role != 'admin':
        return jsonify({"success": False, "error": f"用户 {user_name} 权限不足"}), 403

    # 4. 登录成功，写入session
    session['user_id'] = user_id
    session['user_name'] = user_name
    session['role'] = role

    return jsonify({
        "success": True,
        "userId": user_id,
        "userName": user_name
    })


# === [新增] 获取当前登录管理员信息 ===
@app.route('/api/admin/me')
def get_current_admin():
    if 'user_id' in session and session.get('role') == 'admin':
        return jsonify({
            "isLoggedIn": True,
            "userId": session['user_id'],
            "userName": session['user_name']
        })
    else:
        return jsonify({"isLoggedIn": False})


# === [新增] 退出登录 ===
@app.route('/api/admin/logout')
def admin_logout():
    session.clear()
    return jsonify({"success": True})


# === [修改] 所有管理员API都通过 session 验证权限 ===
@app.route('/api/admin/users', methods=['GET'])
def admin_get_users():
    if session.get('role') != 'admin': return jsonify({"error": "无权访问"}), 403
    users = database.get_all_users()
    return jsonify(users)

@app.route('/api/admin/all_samples', methods=['GET'])
def admin_get_all_samples():
    if session.get('role') != 'admin': return jsonify({"error": "无权访问"}), 403
    samples = database.get_all_samples()
    return jsonify(samples)

@app.route('/api/admin/set_role', methods=['POST'])
def admin_set_role():
    if session.get('role') != 'admin':
        return jsonify({"success": False, "error": "会话无效或权限不足"}), 403

    data = request.json
    admin_id = data.get('adminId')
    target_user_id = data.get('targetUserId')
    new_role = data.get('newRole')

    if admin_id != session.get('user_id'):
        return jsonify({"success": False, "error": "操作员身份验证失败"}), 403

    # 增加角色合法性校验
    if new_role not in ['admin', 'recipient']:
        return jsonify({"success": False, "error": "设置了无效的角色"}), 400

    success, message = database.set_user_role(target_user_id, new_role)
    if success:
        return jsonify({"success": True, "message": message})
    else:
        return jsonify({"success": False, "error": message}), 500


@app.route('/api/admin/export_excel', methods=['GET'])
def admin_export_excel():
    if session.get('role') != 'admin': return "无权访问", 403

    COLUMN_MAP = {
        'id': 'ID',
        'express_type': '快递类型',
        'status': '流程状态', 'sample_name': '样品名称', 'payment_type': '样品类型',
        'tracking_number': '样品快递单号', 'unit_price': '样品单价', 'quantity': '样品数量',
        'total_amount': '样品总金额',
        'inventory_status': '在库状态', 'status_detail': '具体去向', 'specification': '样品规格',
        'purpose': '样品用途', 'handler_name': '经办人', 'custodian_name': '保管人',
        'user_name': '使用人', 'remarks': '备注说明', 'recipient_name': '接收人',
        'created_at': '登记时间', 'updated_at': '更新时间', 'factory_contact_person': '工厂联系人',
        'factory_contact_method': '联系方式',
        'sample_image': '样品图片链接', 'invoice_image': '发票/截图链接',
        'reimbursement_amount': '报销金额',
        'reimbursement_date': '报销日期',
        'reimbursement_company': '报销公司'
    }

    search_query = request.args.get('searchQuery', None)
    status_filter = request.args.get('status', None)
    payment_type_filter = request.args.get('payment_type', None)
    selected_fields_str = request.args.get('fields', None)

    selected_fields = selected_fields_str.split(',') if selected_fields_str else []

    try:
        samples_data = database.get_all_samples(
            search_query=search_query,
            status_filter=status_filter,
            payment_type_filter=payment_type_filter
        )

        if not samples_data:
            return "没有符合条件的数据可以导出", 404

        df = pd.DataFrame(samples_data)

        # === [核心修改] 开始：在数据处理阶段计算总金额 ===
        if 'unit_price' in df.columns and 'quantity' in df.columns:
            # 将列转换为数字类型，非数字的会变成NaN
            df['unit_price'] = pd.to_numeric(df['unit_price'], errors='coerce')
            df['quantity'] = pd.to_numeric(df['quantity'], errors='coerce')
            # 计算总金额，然后用fillna(0)将NaN值替换为0
            df['total_amount'] = (df['unit_price'] * df['quantity']).fillna(0)
        # === [核心修改] 结束 ===

        base_url = config.BASE_URL.rstrip('/')

        def format_urls_with_comma(path_list):
            if not isinstance(path_list, list):
                return ""
            full_urls = [f"{base_url}/{path}" for path in path_list]
            return ", ".join(full_urls)

        if 'sample_image' in df.columns:
            df['sample_image'] = df['sample_image'].apply(format_urls_with_comma)

        if 'invoice_image' in df.columns:
            df['invoice_image'] = df['invoice_image'].apply(format_urls_with_comma)

        if selected_fields:
            # 确保 total_amount 也在可选字段中
            if 'total_amount' in selected_fields and 'total_amount' not in df.columns:
                # 如果用户想导出总金额但我们没算出来，就添加一个空列
                df['total_amount'] = 0
            valid_fields = [field for field in selected_fields if field in df.columns]
            df = df[valid_fields]

        if 'payment_type' in df.columns:
            payment_map = {'prepaid': '寄付件', 'cod': '到付件', 'purchase': '采购件'}
            df['payment_type'] = df['payment_type'].map(payment_map).fillna(df['payment_type'])

        if 'inventory_status' in df.columns:
            inventory_map = {'in_company': '在公司', 'to_factory': '已寄给工厂', 'to_customer': '已寄给客人'}
            df['inventory_status'] = df['inventory_status'].map(inventory_map).fillna(df['inventory_status'])

        df.rename(columns=COLUMN_MAP, inplace=True)

        if '登记时间' in df.columns:
            df['登记时间'] = pd.to_datetime(df['登记时间'], unit='s').dt.tz_localize('UTC').dt.tz_convert(
                'Asia/Shanghai').dt.strftime('%Y-%m-%d %H:%M:%S')
        if '更新时间' in df.columns:
            df['更新时间'] = pd.to_datetime(df['更新时间'], unit='s', errors='coerce').dt.tz_localize('UTC').dt.tz_convert(
                'Asia/Shanghai').dt.strftime('%Y-%m-%d %H:%M:%S')

        output = BytesIO()
        writer = pd.ExcelWriter(output, engine='xlsxwriter')
        df.to_excel(writer, index=False, sheet_name='样品数据')

        workbook = writer.book
        worksheet = writer.sheets['样品数据']

        for i, col in enumerate(df.columns):
            column_len = df[col].astype(str).map(
                lambda x: sum(2 if '\u4e00' <= char <= '\u9fff' else 1 for char in x)).max()
            header_len = sum(2 if '\u4e00' <= char <= '\u9fff' else 1 for char in col)
            width = max(column_len, header_len) + 2
            worksheet.set_column(i, i, width)

        writer.close()
        output.seek(0)

        response = make_response(output.getvalue())

        export_time = datetime.now().strftime('%Y%m%d%H%M%S')
        filename = f"样品数据导出_{export_time}.xlsx"

        from urllib.parse import quote
        response.headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(filename)}"

        response.headers["Content-type"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        return response

    except Exception as e:
        print(f"导出Excel失败: {e}")
        return "服务器导出错误", 500


# === [新增] 管理员发送提醒的API接口 ===
@app.route('/api/admin/send_reminder', methods=['POST'])
def admin_send_reminder():
    if session.get('role') != 'admin':
        return jsonify({"success": False, "error": "无权访问"}), 403

    data = request.json
    task_id = data.get('taskId')
    admin_name = session.get('user_name', '管理员')

    if not task_id:
        return jsonify({"success": False, "error": "缺少任务ID"}), 400

    sample = database.get_sample_by_id_for_admin(task_id)
    if not sample:
        return jsonify({"success": False, "error": "找不到该样品记录"}), 404

    recipient_userid = sample.get('recipient_userid')
    if not recipient_userid:
        return jsonify({"success": False, "error": "该样品没有指定接收人ID"}), 400

    # === [核心修改] 获取当前时间并加入到消息中 ===
    title = "样品处理提醒"
    tracking_number = sample.get('tracking_number') or '未填写'
    reminder_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    markdown_text = (
        f"### 样品处理提醒\n\n"
        f"您有一个样品（快递单号: **{tracking_number}**）长时间未处理。\n\n"
        f"**提醒时间**: {reminder_time}\n\n"
        f"> **{admin_name}** 提醒您尽快在样品管理应用中，补充该样品的详细信息。"
    )
    button_title = "立即处理"
    button_url = f"{config.BASE_URL}?view=recipient&taskId={task_id}"

    response_data = dingtalk_service.send_work_notification(
        recipient_userid, title, markdown_text, button_title, button_url
    )

    if response_data and response_data.get("errcode") == 0:
        return jsonify({"success": True, "message": "提醒发送成功"})
    else:
        return jsonify({"success": False, "error": "发送通知失败", "details": response_data}), 500

# [新增] 管理员更新财务详情的API接口
@app.route('/api/admin/sample/<int:task_id>/financial_details', methods=['POST'])
def admin_update_financial_details(task_id):
    if session.get('role') != 'admin':
        return jsonify({"success": False, "error": "无权访问"}), 403

    data = request.json
    admin_user_id = session.get('user_id')

    # 校验传入的数据
    if not all(k in data for k in ['amount', 'date', 'company']):
         return jsonify({"success": False, "error": "缺少财务信息参数"}), 400

    success, message = database.update_financial_details(task_id, data, admin_user_id)

    if success:
        return jsonify({"success": True, "message": message})
    else:
        return jsonify({"success": False, "error": message}), 500

# 下面为基本用户的功能
@app.route('/api/samples/batch_initiate', methods=['POST'])
def batch_initiate_samples():
    data = request.json
    sample_list = data.get('sampleList')
    initiator_userid = data.get('initiatorUserId')
    initiator_username = data.get('initiatorUserName', '未知')

    if not sample_list or not initiator_userid:
        return jsonify({"error": "Missing sampleList or initiatorUserId"}), 400

    success, message, new_ids = database.batch_add_samples(sample_list, initiator_userid)
    if not success:
        return jsonify({"error": "Database operation failed", "details": message}), 500

    samples_with_ids = list(zip(sample_list, new_ids))

    recipient_groups = {}
    for sample, sample_id in samples_with_ids:
        recipient_name = sample.get('recipient')
        if recipient_name:
            if recipient_name not in recipient_groups:
                recipient_groups[recipient_name] = []
            recipient_groups[recipient_name].append({'data': sample, 'id': sample_id})

    notification_success_count = 0
    for name, samples_info in recipient_groups.items():
        recipient_userid = samples_info[0]['data'].get('recipientUserId')

        if recipient_userid:
            sample_count = len(samples_info)
            title = f"您有 {sample_count} 个新样品待处理"
            submission_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            markdown_text = (
                f"### 样品签收提醒\n\n"
                f"您有 **{sample_count}** 个新的样品已由 **{initiator_username}** 签收登记。\n\n"
                f"**登记时间**: {submission_time}\n\n"
                f"> 请及时在样品管理应用中，补充这些样品的详细信息。"
            )
            button_title = "立即处理"

            button_url = f"{config.BASE_URL}?view=recipient"

            response_data = dingtalk_service.send_work_notification(
                recipient_userid, title, markdown_text, button_title, button_url
            )

            print("--------------------------------------------------")
            if response_data and response_data.get("errcode") == 0:
                notification_success_count += 1
                official_task_id = response_data.get("task_id")
                print(f"成功向用户 '{name}' (UserID: {recipient_userid}) 发送通知。")
                print(f"钉钉接口返回的 Task ID 是: {official_task_id}")
            else:
                print(f"未能向用户 '{name}' (UserID: {recipient_userid}) 发送通知。钉钉返回: {response_data}")
            print("--------------------------------------------------")

    final_message = f"{message} 已成功通知 {notification_success_count} 位接收人。"
    return jsonify({"success": True, "message": final_message})


# === [核心逻辑] 增加了物理删除文件的逻辑 ===
@app.route('/api/samples/update', methods=['POST'])
def update_sample():
    data = request.json
    task_id = data.get('taskId')
    details = data.get('detailForm')
    user_id = data.get('userId')  # 从前端获取当前用户ID

    if not all([task_id, details, user_id]):
        return jsonify({"error": "缺少 taskId, detailForm 或 userId"}), 400

    # 1. 获取旧的图片列表以作比较
    old_sample_data = database.get_sample_detail_by_id(task_id, user_id)
    if not old_sample_data:
        return jsonify({"error": "任务不存在或无权操作"}), 404

    old_sample_images = set(old_sample_data.get('sample_image', []))
    old_invoice_images = set(old_sample_data.get('invoice_image', []))

    new_sample_images = set(details.get('sample_image', []))
    new_invoice_images = set(details.get('invoice_image', []))

    # 2. 找出被删除的图片
    sample_images_to_delete = old_sample_images - new_sample_images
    invoice_images_to_delete = old_invoice_images - new_invoice_images
    all_images_to_delete = sample_images_to_delete.union(invoice_images_to_delete)

    # 3. 从服务器物理删除文件
    for image_path in all_images_to_delete:
        try:
            # 从 'uploads/xxxx.jpg' 这样的路径中提取文件名
            filename = os.path.basename(image_path)
            full_path = os.path.join(UPLOAD_FOLDER, filename)
            if os.path.exists(full_path):
                os.remove(full_path)
                print(f"成功删除文件: {full_path}")
            else:
                print(f"文件不存在，无需删除: {full_path}")
        except Exception as e:
            print(f"删除文件 {image_path} 时出错: {e}")

    # 4. 更新数据库
    success, message = database.update_sample_details(task_id, details)

    if success:
        return jsonify({"success": True, "message": message})
    else:
        return jsonify({"error": "数据库更新失败", "details": message}), 500


@app.route('/api/samples/mytasks', methods=['GET'])
def get_my_tasks():
    user_id = request.args.get('userId')
    if not user_id: return jsonify({"error": "Missing userId"}), 400
    tasks = database.get_pending_samples_by_userid(user_id)
    for task in tasks:
        initiator_info = dingtalk_service.get_user_detail_by_id(task['initiator_userid'])
        task['initiator_name'] = initiator_info['name'] if initiator_info else '未知'
    return jsonify(tasks)

# [新增] 获取用户已完成任务的API
@app.route('/api/samples/my_completed_tasks', methods=['GET'])
def get_my_completed_tasks():
    user_id = request.args.get('userId')
    if not user_id:
        return jsonify({"error": "Missing userId"}), 400

    tasks = database.get_completed_samples_by_userid(user_id)
    return jsonify(tasks)

@app.route('/api/samples/detail/<int:task_id>', methods=['GET'])
def get_task_detail(task_id):
    user_id = request.args.get('userId')
    if not user_id: return jsonify({"error": "Missing userId"}), 400
    detail = database.get_sample_detail_by_id(task_id, user_id)
    if detail:
        return jsonify(detail)
    else:
        return jsonify({"error": "Task not found or permission denied"}), 404


@app.route('/api/samples/upload_direct', methods=['POST'])
def upload_direct():
    task_id = request.args.get('taskId')
    image_type = request.args.get('imageType')
    if not all([task_id, image_type]): return jsonify({"success": False, "error": "缺少 taskId 或 imageType 参数"}), 400
    if 'file' not in request.files: return jsonify({"success": False, "error": "请求中未找到文件部分"}), 400
    file = request.files['file']
    if file.filename == '': return jsonify({"success": False, "error": "未选择任何文件"}), 400
    if file:
        filename = f"{uuid.uuid4().hex}.jpg"
        file_path = os.path.join(UPLOAD_FOLDER, filename)
        try:
            file.save(file_path)
        except Exception as e:
            return jsonify({"success": False, "error": "服务器保存文件失败"}), 500
        url_path = f"uploads/{filename}"
        return jsonify({"success": True, "message": "上传成功", "imageUrl": url_path})
    return jsonify({"success": False, "error": "未知错误"}), 500


@app.route('/api/samples/create_new', methods=['POST'])
def create_new_sample_task():
    data = request.json
    user_id = data.get('userId')
    user_name = data.get('userName')
    if not all([user_id, user_name]):
        return jsonify({"success": False, "error": "缺少用户信息"}), 400

    success, new_id_or_error = database.create_new_sample(user_id, user_name)
    if success:
        return jsonify({"success": True, "new_task_id": new_id_or_error})
    else:
        return jsonify({"success": False, "error": new_id_or_error}), 500


if __name__ == '__main__':
    database.init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)
