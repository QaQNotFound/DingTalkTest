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
    """获取并缓存 jsapi_ticket"""
    if "jsapi_ticket" in cache and cache.get("jsapi_ticket_expires_at", 0) > time.time():
        return cache["jsapi_ticket"]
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


def get_user_info_by_code(auth_code):
    """根据免登授权码获取用户详细信息"""
    access_token = get_access_token()
    if not access_token:
        return None

    try:
        # 1. code换userid
        user_id_url = f"https://oapi.dingtalk.com/user/getuserinfo?access_token={access_token}&code={auth_code}"
        user_id_response = requests.get(user_id_url)
        user_id_response.raise_for_status()
        user_id_data = user_id_response.json()
        if user_id_data.get("errcode") != 0:
            print(f"获取 userid 失败: {user_id_data}")
            return None

        userid = user_id_data["userid"]

        # 2. userid换用户详情
        user_detail_url = f"https://oapi.dingtalk.com/topapi/v2/user/get?access_token={access_token}"
        detail_payload = {"userid": userid}
        user_detail_response = requests.post(user_detail_url, json=detail_payload)
        user_detail_response.raise_for_status()
        user_detail_data = user_detail_response.json()

        if user_detail_data.get("errcode") == 0:
            # 构造一个和之前v1.0接口类似的返回格式
            result = {
                "nick": user_detail_data["result"]["name"],
                "unionId": user_detail_data["result"]["unionid"],
                "userId": user_detail_data["result"]["userid"]
            }
            return result
        else:
            print(f"获取用户详情失败: {user_detail_data}")
            return None

    except requests.exceptions.RequestException as e:
        print(f"获取用户信息网络请求失败: {e}")
        return None