from flask import Flask, request, jsonify, send_from_directory, make_response, session, redirect
from flask_session import Session  # 导入Session
from flask_cors import CORS
import os
import uuid
import database
import dingtalk_service
import config, time, random, string
from datetime import datetime
import json
import pandas as pd
from io import BytesIO
from urllib.parse import urlencode

app = Flask(__name__)
CORS(app, supports_credentials=True)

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


@app.route('/api/get_jsapi_config', methods=['POST'])
def get_jsapi_config():
    current_url = request.json.get('url')
    if not current_url:
        return jsonify({"error": "Missing url"}), 400
    access_token = dingtalk_service.get_access_token()
    if not access_token:
        return jsonify({"error": "Could not get access_token"}), 500
    jsapi_ticket = dingtalk_service.get_jsapi_ticket(access_token)
    if not jsapi_ticket:
        return jsonify({"error": "Could not get jsapi_ticket"}), 500
    timestamp = int(time.time())
    nonce_str = ''.join(random.choice(string.ascii_letters + string.digits) for _ in range(16))
    signature = dingtalk_service.generate_signature(jsapi_ticket, nonce_str, timestamp, current_url)
    config_data = {
        "corpId": config.CORP_ID,
        "agentId": config.AGENT_ID,
        "timeStamp": timestamp,
        "nonceStr": nonce_str,
        "signature": signature,
        "url": current_url
    }
    return jsonify(config_data)


@app.route('/api/login', methods=['POST'])
def login():
    auth_code = request.json.get('authCode')
    if not auth_code:
        return jsonify({"error": "Missing authCode"}), 400
    user_info = dingtalk_service.get_user_info_by_code(auth_code)
    if user_info:
        return jsonify(user_info)
    else:
        return jsonify({"error": "Failed to get user info from DingTalk"}), 500


@app.route('/api/check_permission', methods=['GET'])
def check_permission():
    user_id = request.args.get('userId')
    if not user_id:
        return jsonify({"error": "Missing userId"}), 400
    role = database.get_user_role(user_id)
    return jsonify({"role": role})


# === [新增] 管理员登录 - 获取登录信息 ===
@app.route('/api/admin/get_login_params')
def get_login_params():
    # **重要：请将下面的URL替换成您配置的回调地址**
    redirect_uri = "https://edde5d1d946c.ngrok-free.app/api/admin/callback"

    pc_login_params = {
        'appid': config.LOGIN_APP_ID,
        'response_type': 'code',
        'scope': 'snsapi_login',
        'state': 'STATE',
        'redirect_uri': redirect_uri
    }
    pc_login_url = f"https://login.dingtalk.com/oauth2/sns_authorize?{urlencode(pc_login_params)}"

    qr_login_params = {
        'appid': config.LOGIN_APP_ID,
        'response_type': 'code',
        'scope': 'snsapi_scan',
        'state': 'STATE',
        'redirect_uri': redirect_uri
    }
    qr_login_url = f"https://login.dingtalk.com/oauth2/qrconnect?{urlencode(qr_login_params)}"

    return jsonify({"pcLoginUrl": pc_login_url, "qrLoginUrl": qr_login_url})


# === [新增] 管理员登录 - 登录回调 ===
@app.route('/api/admin/callback')
def admin_callback():
    code = request.args.get('code')
    if not code:
        return "登录失败：缺少授权码", 400

    sns_user_info = dingtalk_service.get_user_info_by_sns_code(code)
    if not sns_user_info or 'unionid' not in sns_user_info:
        return "通过code获取用户信息失败", 500

    unionid = sns_user_info['unionid']
    user_id = dingtalk_service.get_userid_by_unionid(unionid)
    if not user_id:
        return f"该用户({sns_user_info.get('nick', '')})可能不在本企业组织架构内", 403

    role = database.get_user_role(user_id)
    if role != 'admin':
        return f"权限不足：用户 {sns_user_info.get('nick', '')} 不是管理员", 403

    session['user_id'] = user_id
    session['user_name'] = sns_user_info.get('nick')
    session['role'] = role

    return redirect('/admin')


# === [新增] 管理员登录 - 获取当前用户信息 ===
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


# === [新增] 管理员登录 - 退出登录 ===
@app.route('/api/admin/logout')
def admin_logout():
    session.clear()
    return jsonify({"success": True})


# === [修改] 所有管理员API都通过 session 验证权限 ===
@app.route('/api/admin/users', methods=['GET'])
def admin_get_users():
    if session.get('role') != 'admin':
        return jsonify({"error": "无权访问"}), 403
    users = database.get_all_users()
    return jsonify(users)


@app.route('/api/admin/set_role', methods=['POST'])
def admin_set_role():
    if session.get('role') != 'admin':
        return jsonify({"error": "无权访问"}), 403
    data = request.json
    target_user_id = data.get('targetUserId')
    new_role = data.get('newRole')
    success, message = database.set_user_role(target_user_id, new_role)
    if success:
        return jsonify({"success": True, "message": message})
    else:
        return jsonify({"success": False, "error": message}), 500


@app.route('/api/admin/all_samples', methods=['GET'])
def admin_get_all_samples():
    if session.get('role') != 'admin':
        return jsonify({"error": "无权访问"}), 403
    samples = database.get_all_samples()
    return jsonify(samples)


@app.route('/api/admin/export_excel', methods=['GET'])
def admin_export_excel():
    if session.get('role') != 'admin':
        return "无权访问", 403
    try:
        samples_data = database.get_all_samples()
        if not samples_data:
            return "没有数据可以导出", 404
        df = pd.DataFrame(samples_data)
        df['created_at'] = pd.to_datetime(df['created_at'], unit='s').dt.tz_localize('UTC').dt.tz_convert(
            'Asia/Shanghai').dt.strftime('%Y-%m-%d %H:%M:%S')
        df['updated_at'] = pd.to_datetime(df['updated_at'], unit='s', errors='coerce').dt.tz_localize(
            'UTC').dt.tz_convert('Asia/Shanghai').dt.strftime('%Y-%m-%d %H:%M:%S')
        output = BytesIO()
        writer = pd.ExcelWriter(output, engine='xlsxwriter')
        df.to_excel(writer, index=False, sheet_name='样品数据')
        writer.close()
        output.seek(0)
        response = make_response(output.getvalue())
        response.headers[
            "Content-Disposition"] = f"attachment; filename=samples_export_{datetime.now().strftime('%Y%m%d%H%M%S')}.xlsx"
        response.headers["Content-type"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        return response
    except Exception as e:
        print(f"导出Excel失败: {e}")
        return "服务器导出错误", 500


# ... 其他API接口保持不变 ...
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

            base_url = "https://edde5d1d946c.ngrok-free.app//"
            button_url = f"{base_url}?view=recipient"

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


@app.route('/api/samples/update', methods=['POST'])
def update_sample():
    data = request.json
    task_id = data.get('taskId')
    details = data.get('detailForm')
    user_id = data.get('userId')

    if not all([task_id, details, user_id]):
        return jsonify({"error": "缺少 taskId, detailForm 或 userId"}), 400

    old_sample_data = database.get_sample_detail_by_id(task_id, user_id)
    if not old_sample_data:
        return jsonify({"error": "任务不存在或无权操作"}), 404

    old_sample_images = set(old_sample_data.get('sample_image', []))
    old_invoice_images = set(old_sample_data.get('invoice_image', []))
    new_sample_images = set(details.get('sample_image', []))
    new_invoice_images = set(details.get('invoice_image', []))
    sample_images_to_delete = old_sample_images - new_sample_images
    invoice_images_to_delete = old_invoice_images - new_invoice_images
    all_images_to_delete = sample_images_to_delete.union(invoice_images_to_delete)

    for image_path in all_images_to_delete:
        try:
            filename = os.path.basename(image_path)
            full_path = os.path.join(UPLOAD_FOLDER, filename)
            if os.path.exists(full_path):
                os.remove(full_path)
                print(f"成功删除文件: {full_path}")
            else:
                print(f"文件不存在，无需删除: {full_path}")
        except Exception as e:
            print(f"删除文件 {image_path} 时出错: {e}")

    success, message = database.update_sample_details(task_id, details)
    if success:
        return jsonify({"success": True, "message": message})
    else:
        return jsonify({"error": "数据库更新失败", "details": message}), 500


@app.route('/api/samples/mytasks', methods=['GET'])
def get_my_tasks():
    user_id = request.args.get('userId')
    if not user_id:
        return jsonify({"error": "Missing userId"}), 400
    tasks = database.get_pending_samples_by_userid(user_id)
    for task in tasks:
        initiator_info = dingtalk_service.get_user_detail_by_id(task['initiator_userid'])
        task['initiator_name'] = initiator_info['name'] if initiator_info else '未知'
    return jsonify(tasks)


@app.route('/api/samples/detail/<int:task_id>', methods=['GET'])
def get_task_detail(task_id):
    user_id = request.args.get('userId')
    if not user_id:
        return jsonify({"error": "Missing userId"}), 400
    detail = database.get_sample_detail_by_id(task_id, user_id)
    if detail:
        return jsonify(detail)
    else:
        return jsonify({"error": "Task not found or permission denied"}), 404


@app.route('/api/samples/upload_direct', methods=['POST'])
def upload_direct():
    task_id = request.args.get('taskId')
    image_type = request.args.get('imageType')
    if not all([task_id, image_type]):
        return jsonify({"success": False, "error": "缺少 taskId 或 imageType 参数"}), 400
    if 'file' not in request.files:
        return jsonify({"success": False, "error": "请求中未找到文件部分"}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({"success": False, "error": "未选择任何文件"}), 400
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


if __name__ == '__main__':
    database.init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)
