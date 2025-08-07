from flask import Flask, request, jsonify, send_from_directory
import requests
import time
import random
import string
import hashlib

# --- 配置区 ---
# 这里已替换为您提供的凭证
CLIENT_ID = "dingzfrcjvqylhkt6skh"
CLIENT_SECRET = "jYv_xhGVGQ5U1ecWjoyt89AFTUwEj69YH0WNYQ-RvGUpp0em-967VDm2ddf0_YR1"
CORP_ID = "ding3e8670135c2adc04"

# --- 缓存区 (简单实现，用于存储Token和Ticket) ---
cache = {}

# --- 应用初始化 ---
app = Flask(__name__)


# --- 钉钉API封装函数 ---

def get_access_token():
    """获取并缓存 access_token"""
    if "access_token" in cache and cache.get("access_token_expires_at", 0) > time.time():
        return cache["access_token"]

    url = "https://api.dingtalk.com/v1.0/oauth2/accessToken"
    payload = {"appKey": CLIENT_ID, "appSecret": CLIENT_SECRET}
    try:
        response = requests.post(url, json=payload)
        response.raise_for_status()
        data = response.json()
        cache["access_token"] = data["accessToken"]
        cache["access_token_expires_at"] = time.time() + data["expireIn"] - 300
        print("重新获取了 access_token")
        return cache["access_token"]
    except requests.exceptions.RequestException as e:
        print(f"获取 access_token 失败: {e}")
        return None


def get_jsapi_ticket(access_token):
    """获取并缓存 jsapi_ticket"""
    if "jsapi_ticket" in cache and cache.get("jsapi_ticket_expires_at", 0) > time.time():
        return cache["jsapi_ticket"]

    url = "https://api.dingtalk.com/v1.0/oauth2/jsapiTickets"
    headers = {'x-acs-dingtalk-access-token': access_token}
    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        data = response.json()
        cache["jsapi_ticket"] = data["ticket"]
        cache["jsapi_ticket_expires_at"] = time.time() + data["expireIn"] - 300
        print("重新获取了 jsapi_ticket")
        return cache["jsapi_ticket"]
    except requests.exceptions.RequestException as e:
        print(f"获取 jsapi_ticket 失败: {e}")
        return None


def generate_signature(ticket, nonce_str, timestamp, url):
    """生成JSAPI签名"""
    s = f"jsapi_ticket={ticket}&noncestr={nonce_str}&timestamp={timestamp}&url={url}"
    return hashlib.sha1(s.encode('utf-8')).hexdigest()


# --- 路由定义 ---

@app.route('/')
def index():
    return send_from_directory('.', 'index.html')


@app.route('/api/get_jsapi_config', methods=['POST'])
def get_jsapi_config():
    """为前端提供JSAPI鉴权所需的配置信息"""
    current_url = request.json.get('url')
    if not current_url:
        return jsonify({"error": "Missing url"}), 400

    access_token = get_access_token()
    if not access_token:
        return jsonify({"error": "Could not get access_token"}), 500

    jsapi_ticket = get_jsapi_ticket(access_token)
    if not jsapi_ticket:
        return jsonify({"error": "Could not get jsapi_ticket"}), 500

    timestamp = int(time.time())
    nonce_str = ''.join(random.choice(string.ascii_letters + string.digits) for _ in range(16))
    signature = generate_signature(jsapi_ticket, nonce_str, timestamp, current_url)

    config_data = {
        "corpId": CORP_ID,
        "agentId": CLIENT_ID,
        "timeStamp": timestamp,
        "nonceStr": nonce_str,
        "signature": signature,
        "url": current_url
    }
    return jsonify(config_data)


@app.route('/api/login', methods=['POST'])
def login():
    """处理前端发送过来的免登授权码(authCode)，并换取用户信息。"""
    auth_code = request.json.get('authCode')
    if not auth_code:
        return jsonify({"error": "Missing authCode"}), 400

    access_token = get_access_token()
    if not access_token:
        return jsonify({"error": "Could not get access_token"}), 500

    user_info_url = f"https://api.dingtalk.com/v1.0/contact/users/me"
    headers = {'x-acs-dingtalk-access-token': access_token}
    try:
        user_response = requests.get(user_info_url, headers=headers)
        user_response.raise_for_status()
        return jsonify(user_response.json())
    except requests.exceptions.RequestException as e:
        print(f"获取用户信息失败: {e}")
        return jsonify({"error": "Failed to get user info from DingTalk", "details": str(e)}), 500


# --- 服务器启动 ---
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)