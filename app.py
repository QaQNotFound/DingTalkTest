from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
# 从我们自己的模块中导入函数
import database
import dingtalk_service
import time,random,string
import config

app = Flask(__name__)
CORS(app)  # 启用CORS


@app.route('/')
def index():
    # return send_from_directory('.', 'index.html')
    return send_from_directory('.', 'test.html')  # 改为返回我们新的测试dd对象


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
        "agentId": config.CLIENT_ID,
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

    if not sample_list or not initiator_userid:
        return jsonify({"error": "Missing sampleList or initiatorUserId"}), 400

    success, message = database.batch_add_samples(sample_list, initiator_userid)

    if success:
        return jsonify({"success": True, "message": message})
    else:
        return jsonify({"error": "Database operation failed", "details": message}), 500


if __name__ == '__main__':
    database.init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)