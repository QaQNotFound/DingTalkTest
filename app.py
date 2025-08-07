from flask import Flask, request, jsonify, send_from_directory
import requests
import time
import random
import string
import hashlib

# --- 配置区 ---
CLIENT_ID = "dingzfrcjvqylhkt6skh"
CLIENT_SECRET = "jYv_xhGVGQ5U1ecWjoyt89AFTUwEj69YH0WNYQ-RvGUpp0em-967VDm2ddf0_YR1"
CORP_ID = "ding3e8670135c2adc04"

# --- 缓存区 ---
cache = {}

# --- 应用初始化 ---
app = Flask(__name__)


# --- 钉钉API封装函数 ---

def get_access_token():
    """获取并缓存 access_token"""
    if "access_token" in cache and cache.get("access_token_expires_at", 0) > time.time():
        return cache["access_token"]
    url = "https://oapi.dingtalk.com/gettoken"
    params = {"appkey": CLIENT_ID, "appsecret": CLIENT_SECRET}
    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        if data.get("errcode") == 0:
            cache["access_token"] = data["access_token"]
            cache["access_token_expires_at"] = time.time() + data["expires_in"] - 300
            print("重新获取了 access_token")
            return cache["access_token"]
        else:
            print(f"获取 access_token 失败: {data}")
            return None
    except requests.exceptions.RequestException as e:
        print(f"获取 access_token 网络请求失败: {e}")
        return None


def get_jsapi_ticket(access_token):
    """获取并缓存 jsapi_ticket (已修正)"""
    if "jsapi_ticket" in cache and cache.get("jsapi_ticket_expires_at", 0) > time.time():
        return cache["jsapi_ticket"]

    # --- 这里是主要修改的部分 ---
    # 使用了钉钉稳定且公开的 oapi 地址，并通过params传递access_token
    url = "https://oapi.dingtalk.com/get_jsapi_ticket"
    params = {"access_token": access_token}
    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        if data.get("errcode") == 0:
            cache["jsapi_ticket"] = data["ticket"]
            cache["jsapi_ticket_expires_at"] = time.time() + data["expires_in"] - 300
            print("重新获取了 jsapi_ticket")
            return cache["jsapi_ticket"]
        else:
            print(f"获取 jsapi_ticket 失败: {data}")
            return None
    except requests.exceptions.RequestException as e:
        print(f"获取 jsapi_ticket 网络请求失败: {e}")
        return None


def generate_signature(ticket, nonce_str, timestamp, url):
    """生成JSAPI签名"""
    s = f"jsapi_ticket={ticket}&noncestr={nonce_str}&timestamp={timestamp}&url={url}"
    return hashlib.sha1(s.encode('utf-8')).hexdigest()


# --- 路由定义 (保持不变) ---
@app.route('/')
def index():
    return send_from_directory('.', 'index.html')


@app.route('/api/get_jsapi_config', methods=['POST'])
def get_jsapi_config():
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
    auth_code = request.json.get('authCode')
    if not auth_code:
        return jsonify({"error": "Missing authCode"}), 400

    # --- 这里也做了修改，使用了更稳定 oapi 地址来获取用户信息 ---
    access_token = get_access_token()
    if not access_token:
        return jsonify({"error": "Could not get access_token"}), 500

    user_id_url = f"https://oapi.dingtalk.com/user/getuserinfo?access_token={access_token}&code={auth_code}"
    try:
        user_id_response = requests.get(user_id_url)
        user_id_response.raise_for_status()
        user_id_data = user_id_response.json()
        if user_id_data.get("errcode") != 0:
            return jsonify({"error": "Failed to get user id", "details": user_id_data}), 500

        userid = user_id_data["userid"]

        user_detail_url = f"https://oapi.dingtalk.com/topapi/v2/user/get?access_token={access_token}"
        detail_payload = {"userid": userid}
        user_detail_response = requests.post(user_detail_url, json=detail_payload)
        user_detail_response.raise_for_status()
        user_detail_data = user_detail_response.json()

        if user_detail_data.get("errcode") == 0:
            # 构造一个和之前v1.0接口类似的返回格式，方便前端处理
            result = {
                "nick": user_detail_data["result"]["name"],
                "unionId": user_detail_data["result"]["unionid"],
                "userId": user_detail_data["result"]["userid"]
            }
            return jsonify(result)
        else:
            return jsonify({"error": "Failed to get user detail", "details": user_detail_data}), 500

    except requests.exceptions.RequestException as e:
        print(f"获取用户信息失败: {e}")
        return jsonify({"error": "Failed to get user info from DingTalk", "details": str(e)}), 500


# --- 服务器启动 ---
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)