import requests
import time
import random
import string
import hashlib
import config  # 确保config.py在同级目录下

# --- 缓存区 ---
cache = {}


def get_access_token():
    """获取并缓存 access_token (使用稳定的oapi接口)"""
    if "access_token" in cache and cache.get("access_token_expires_at", 0) > time.time():
        return cache["access_token"]

    url = "https://oapi.dingtalk.com/gettoken"
    params = {"appkey": config.CLIENT_ID, "appsecret": config.CLIENT_SECRET}
    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        if data.get("errcode") == 0:
            access_token = data["access_token"]
            expires_in = data["expires_in"]
            cache["access_token"] = access_token
            cache["access_token_expires_at"] = time.time() + expires_in - 300
            print("通过oapi接口，重新获取了 access_token")
            return access_token
        else:
            print(f"获取 access_token 失败: {data}")
            return None
    except requests.exceptions.RequestException as e:
        print(f"获取 access_token 网络请求失败: {e}")
        return None


def get_jsapi_ticket(access_token):
    """获取并缓存 jsapi_ticket (使用稳定的oapi接口)"""
    if "jsapi_ticket" in cache and cache.get("jsapi_ticket_expires_at", 0) > time.time():
        return cache["jsapi_ticket"]

    url = "https://oapi.dingtalk.com/get_jsapi_ticket"
    params = {"access_token": access_token}
    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        if data.get("errcode") == 0:
            ticket = data["ticket"]
            expires_in = data["expires_in"]
            cache["jsapi_ticket"] = ticket
            cache["jsapi_ticket_expires_at"] = time.time() + expires_in - 300
            print("通过oapi接口，重新获取了 jsapi_ticket")
            return ticket
        else:
            print(f"获取 jsapi_ticket 失败: {data}")
            return None
    except requests.exceptions.RequestException as e:
        print(f"获取 jsapi_ticket 网络请求失败: {e}")
        return None


def generate_signature(ticket, nonce_str, timestamp, url):
    """生成JSAPI签名 (此函数无需改变)"""
    s = f"jsapi_ticket={ticket}&noncestr={nonce_str}&timestamp={timestamp}&url={url}"
    return hashlib.sha1(s.encode('utf-8')).hexdigest()


def get_user_info_by_code(auth_code):
    """根据免登授权码获取用户详细信息 (使用稳定的oapi接口)"""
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
            # 构造一个统一的返回格式，方便前端处理
            result = {
                "nick": user_detail_data["result"]["name"],
                "unionId": user_detail_data["result"]["unionid"],
                "userId": user_detail_data["result"]["userid"]
            }
            print(f"通过oapi接口，成功获取用户信息: {result}")
            return result
        else:
            print(f"获取用户详情失败: {user_detail_data}")
            return None

    except requests.exceptions.RequestException as e:
        print(f"获取用户信息网络请求失败: {e}")
        return None