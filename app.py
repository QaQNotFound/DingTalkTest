from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
# 从我们自己的模块中导入函数
import database
import dingtalk_service
import config,time,random,string

app = Flask(__name__)
CORS(app)  # 启用CORS


@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

# 新增一个路由，用于提供 'Pic' 文件夹下的静态文件
# 当浏览器请求 /Pic/scan.png 时，这个函数会被触发
@app.route('/Pic/<path:filename>')
def serve_pic(filename):
    # Flask会从名为 'Pic' 的文件夹中寻找并返回请求的文件
    return send_from_directory('Pic', filename)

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
            # 保存样品信息和它的数据库ID
            recipient_groups[recipient_name].append({'data': sample, 'id': sample_id})

    notification_success_count = 0
    for name, samples_info in recipient_groups.items():
        recipient_userid = dingtalk_service.get_userid_by_name(name)

        if recipient_userid:
            sample_count = len(samples_info)

            title = f"您有 {sample_count} 个新样品待处理"
            markdown_text = (
                f"### 样品签收提醒\n\n"
                f"您有 **{sample_count}** 个新的样品已由 **{initiator_username}** 签收登记。\n\n"
                f"> 请及时在样品管理应用中，补充这些样品的详细信息。"
            )
            button_title = "立即处理"


            first_task_id = samples_info[0]['id']
            # 注意：这里的URL是硬编码的，实际部署时需要修改
            base_url = "https://edde5d1d946c.ngrok-free.app//"
            button_url = f"{base_url}/?view=recipient&taskId={first_task_id}"

            if dingtalk_service.send_work_notification(recipient_userid, title, markdown_text, button_title,
                                                       button_url):
                notification_success_count += 1

    final_message = f"{message} 已成功通知 {notification_success_count} 位接收人。"
    return jsonify({"success": True, "message": final_message})

@app.route('/api/samples/update', methods=['POST'])
def update_sample():
    """接收人提交补充的样品详情"""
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
    """获取当前登录用户的待办任务列表"""
    user_id = request.args.get('userId')  # 从前端获取当前用户的ID
    if not user_id:
        return jsonify({"error": "Missing userId"}), 400

    tasks = database.get_pending_samples_by_userid(user_id)
    # 为了前端显示方便，我们在这里把发起人的名字也查出来
    for task in tasks:
        initiator_info = dingtalk_service.get_user_detail_by_id(task['initiator_userid'])
        task['initiator_name'] = initiator_info['name'] if initiator_info else '未知'
    return jsonify(tasks)


@app.route('/api/samples/detail/<int:task_id>', methods=['GET'])
def get_task_detail(task_id):
    """获取单个待办任务的详情"""
    user_id = request.args.get('userId')
    if not user_id:
        return jsonify({"error": "Missing userId"}), 400

    detail = database.get_sample_detail_by_id(task_id, user_id)
    if detail:
        return jsonify(detail)
    else:
        return jsonify({"error": "Task not found or permission denied"}), 404


if __name__ == '__main__':
    database.init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)