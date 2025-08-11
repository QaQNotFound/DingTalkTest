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

    if not sample_list or not initiator_userid:
        return jsonify({"error": "Missing sampleList or initiatorUserId"}), 400

    # 先将数据存入数据库
    success, message = database.batch_add_samples(sample_list, initiator_userid)

    if not success:
        return jsonify({"error": "Database operation failed", "details": message}), 500

    # --- vvv 新增的通知逻辑 vvv ---
    # 数据入库成功后，开始发送通知
    notification_success_count = 0
    for sample in sample_list:
        recipient_name = sample.get('recipient')
        # 1. 根据姓名查找UserID
        recipient_userid = dingtalk_service.get_userid_by_name(recipient_name)

        if recipient_userid:
            # 2. 构造通知内容
            notification_message = f"您有一个新的样品待处理。\n发起人：{dingtalk_service.get_user_info_by_code(None)['nick'] if initiator_userid else '未知'}\n请及时在样品管理应用中完善信息。"  # 这里简化了发起人姓名的获取
            # 3. 发送通知
            if dingtalk_service.send_work_notification(recipient_userid, notification_message):
                notification_success_count += 1

    final_message = f"{message} 已成功通知 {notification_success_count} 位接收人。"
    return jsonify({"success": True, "message": final_message})


if __name__ == '__main__':
    database.init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)