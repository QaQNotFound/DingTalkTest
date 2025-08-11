import requests
import time
import random
import string
import hashlib
import config  # 导入我们的密钥文件

# --- 缓存区 ---
cache = {}


def get_access_token():
    """获取并缓存 access_token (v1.0 新版接口)"""
    if "access_token" in cache and cache.get("access_token_expires_at", 0) > time.time():
        return cache["access_token"]

    url = "https://api.dingtalk.com/v1.0/oauth2/accessToken"
    payload = {
        "appKey": config.CLIENT_ID,
        "appSecret": config.CLIENT_SECRET
    }
    try:
        response = requests.post(url, json=payload)
        response.raise_for_status()
        data = response.json()
        access_token = data.get("accessToken")
        expires_in = data.get("expireIn")
        if access_token and expires_in:
            cache["access_token"] = access_token
            cache["access_token_expires_at"] = time.time() + expires_in - 300
            print("通过新版v1.0接口，重新获取了 access_token")
            return access_token
        else:
            print(f"获取 access_token 失败: {data}")
            return None
    except requests.exceptions.RequestException as e:
        print(f"获取 access_token 网络请求失败: {e}")
        return None


def get_jsapi_ticket(access_token):
    """获取并缓存 jsapi_ticket (v1.0 新版接口)"""
    if "jsapi_ticket" in cache and cache.get("jsapi_ticket_expires_at", 0) > time.time():
        return cache["jsapi_ticket"]

    url = "https://api.dingtalk.com/v1.0/oauth2/jsapiTickets"
    headers = {'x-acs-dingtalk-access-token': access_token}
    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        data = response.json()
        ticket = data.get("ticket")
        expires_in = data.get("expireIn")
        if ticket and expires_in:
            cache["jsapi_ticket"] = ticket
            cache["jsapi_ticket_expires_at"] = time.time() + expires_in - 300
            print("通过新版v1.0接口，重新获取了 jsapi_ticket")
            return ticket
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


def get_user_info_by_code(auth_code):
    """根据免登授权码获取用户详细信息"""
    access_token = get_access_token()
    if not access_token:
        return None

    url = "https://api.dingtalk.com/v1.0/contact/users/me"
    headers = {'x-acs-dingtalk-access-token': access_token}
    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        user_info = response.json()
        print(f"通过新版v1.0接口，成功获取用户信息: {user_info}")
        return user_info
    except requests.exceptions.RequestException as e:
        print(f"获取用户信息网络请求失败: {e}")
        return None