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


# 在 app.py 中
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

    # --- 按人分组逻辑 (保持不变) ---
    recipient_groups = {}
    for sample in sample_list:
        recipient_name = sample.get('recipient')
        if recipient_name:
            if recipient_name not in recipient_groups:
                recipient_groups[recipient_name] = 0
            recipient_groups[recipient_name] += 1

    # --- vvv 这里是核心修改 vvv ---
    # --- 遍历分组发送简化的纯文本通知 ---
    notification_success_count = 0
    for name, sample_count in recipient_groups.items():
        recipient_userid = dingtalk_service.get_userid_by_name(name)

        if recipient_userid:
            # 构造最简单的文本消息
            notification_message = f"测试消息：您有 {sample_count} 个新样品待处理，由 {initiator_username} 提交。"

            # 调用简化版的通知函数
            if dingtalk_service.send_work_notification(recipient_userid, notification_message):
                notification_success_count += 1

    final_message = f"{message} 已成功通知 {notification_success_count} 位接收人。"
    return jsonify({"success": True, "message": final_message})

if __name__ == '__main__':
    database.init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)