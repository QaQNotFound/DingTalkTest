from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
# 从我们自己的模块中导入函数
import database
import dingtalk_service
import config
import time,random,string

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
    # 为了保持代码简洁，将随机字符串的生成移到 dingtalk_service 中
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


# --- vvv 这里是核心修改过的函数 vvv ---
@app.route('/api/samples/batch_initiate', methods=['POST'])
def batch_initiate_samples():
    data = request.json
    sample_list = data.get('sampleList')
    initiator_userid = data.get('initiatorUserId')
    initiator_username = data.get('initiatorUserName', '未知')

    if not sample_list or not initiator_userid:
        return jsonify({"error": "Missing sampleList or initiatorUserId"}), 400

    # 数据库函数现在会返回三个值
    success, message, new_ids = database.batch_add_samples(sample_list, initiator_userid)

    if not success:
        return jsonify({"error": "Database operation failed", "details": message}), 500

    # --- 按人分组逻辑 ---
    samples_with_ids = list(zip(sample_list, new_ids))
    recipient_groups = {}
    for sample, sample_id in samples_with_ids:
        recipient_name = sample.get('recipient')
        if recipient_name:
            if recipient_name not in recipient_groups:
                recipient_groups[recipient_name] = []
            # 保存样品信息和它的数据库ID
            recipient_groups[recipient_name].append({'data': sample, 'id': sample_id})

    # --- 遍历分组发送卡片通知 ---
    notification_success_count = 0
    for name, samples_info in recipient_groups.items():
        recipient_userid = dingtalk_service.get_userid_by_name(name)

        if recipient_userid:
            sample_count = len(samples_info)

            # 1. 构造卡片通知所需的各个参数
            title = f"您有 {sample_count} 个新样品待处理"
            markdown_text = (
                f"### 样品签收提醒\n\n"
                f"您有 **{sample_count}** 个新的样品已由 **{initiator_username}** 签收登记。\n\n"
                f"> 请及时在样品管理应用中，补充这些样品的详细信息。"
            )
            button_title = "立即处理"
            # 让按钮能跳转到我们的应用
            button_url = f"dingtalk://dingtalkclient/action/open_app?appId={config.AGENT_ID}&corpId={config.CORP_ID}"

            # 2. 以正确的参数调用我们最终版的卡片通知函数
            if dingtalk_service.send_work_notification(recipient_userid, title, markdown_text, button_title,
                                                       button_url):
                notification_success_count += 1

    final_message = f"{message} 已成功通知 {notification_success_count} 位接收人。"
    return jsonify({"success": True, "message": final_message})


if __name__ == '__main__':
    database.init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)