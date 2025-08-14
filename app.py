from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import os
import uuid
import database
import dingtalk_service
import config, time, random, string

app = Flask(__name__)
CORS(app)

UPLOAD_FOLDER = 'uploads'
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)
    print(f"创建上传文件夹: {UPLOAD_FOLDER}")


@app.route('/')
def index():
    return send_from_directory('.', 'index.html')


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
    if user_id in config.FRONT_DESK_USER_IDS:
        return jsonify({"role": "front_desk"})
    else:
        return jsonify({"role": "recipient"})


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
            markdown_text = (
                f"### 样品签收提醒\n\n"
                f"您有 **{sample_count}** 个新的样品已由 **{initiator_username}** 签收登记。\n\n"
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
    if not task_id or not details:
        return jsonify({"error": "Missing taskId or detailForm"}), 400
    success, message = database.update_sample_details(task_id, details)
    if success:
        return jsonify({"success": True, "message": message})
    else:
        return jsonify({"error": "Database update failed", "details": message}), 500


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


# === [新增] 接收前端直传文件的新接口 ===
@app.route('/api/samples/upload_direct', methods=['POST'])
def upload_direct():
    # 1. 从URL查询参数中获取业务数据
    task_id = request.args.get('taskId')
    image_type = request.args.get('imageType')

    if not all([task_id, image_type]):
        return jsonify({"success": False, "error": "缺少 taskId 或 imageType 参数"}), 400

    # 2. 检查文件是否存在
    if 'file' not in request.files:
        return jsonify({"success": False, "error": "请求中未找到文件部分"}), 400

    file = request.files['file']

    if file.filename == '':
        return jsonify({"success": False, "error": "未选择任何文件"}), 400

    # 3. 保存文件
    if file:
        filename = f"{uuid.uuid4().hex}.jpg"
        file_path = os.path.join(UPLOAD_FOLDER, filename)
        try:
            file.save(file_path)
        except Exception as e:
            print(f"保存文件失败: {e}")
            return jsonify({"success": False, "error": "服务器保存文件失败"}), 500

        # 4. 更新数据库
        url_path = f"uploads/{filename}"
        success, message = database.update_image_path(task_id, image_type, url_path)
        if not success:
            return jsonify({"success": False, "error": "数据库更新失败", "details": message}), 500

        # 5. 返回成功响应给前端
        print(f"文件 {filename} 上传成功并保存。")
        return jsonify({"success": True, "message": "上传成功", "imageUrl": url_path})

    return jsonify({"success": False, "error": "未知错误"}), 500


if __name__ == '__main__':
    database.init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)
