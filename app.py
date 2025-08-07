import requests
from flask import Flask, request, jsonify,send_from_directory

# --- 配置区 ---
# 请将下面的占位符替换为您自己的真实凭证
# 这是我们之前从钉钉开发者后台获取的
CLIENT_ID = "dingzfrcjvqylhkt6skh"
CLIENT_SECRET = "jYv_xhGVGQ5U1ecWjoyt89AFTUwEj69YH0WNYQ-RvGUpp0em-967VDm2ddf0_YR1"

# --- 应用初始化 ---
app = Flask(__name__)


# --- 路由定义 ---

@app.route('/')
def index():
    """
    当访问根目录时，返回我们的前端主页面 index.html
    """
    return send_from_directory('.', 'index.html')


@app.route('/api/login', methods=['POST'])
def login():
    """
    处理前端发送过来的免登授权码(authCode)，并换取用户信息。
    """
    auth_code = request.json.get('authCode')
    if not auth_code:
        return jsonify({"error": "Missing authCode"}), 400

    print(f"收到的临时授权码 (authCode): {auth_code}")

    # 1. 获取 access_token
    token_url = "https://api.dingtalk.com/v1.0/oauth2/accessToken"
    token_payload = {
        "appKey": CLIENT_ID,
        "appSecret": CLIENT_SECRET
    }
    token_response = requests.post(token_url, json=token_payload)
    if token_response.status_code != 200 or "accessToken" not in token_response.json():
        return jsonify({"error": "Failed to get access token", "details": token_response.text}), 500

    access_token = token_response.json()["accessToken"]
    print(f"获取到的 access_token: {access_token[:10]}...")

    # 2. 调用钉钉API，换取用户信息
    user_info_url = "https://api.dingtalk.com/v1.0/contact/users/me"
    headers = {
        'x-acs-dingtalk-access-token': access_token
    }

    user_response = requests.get(user_info_url, headers=headers)

    # 3. 处理钉钉返回的结果
    if user_response.status_code == 200:
        user_info = user_response.json()
        print(f"成功获取用户信息: {user_info}")
        return jsonify(user_info)
    else:
        print(f"获取用户信息失败: {user_response.text}")
        return jsonify({"error": "Failed to get user info from DingTalk", "details": user_response.text}), 500


# --- 服务器启动 ---
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)