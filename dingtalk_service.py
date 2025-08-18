import requests
import time
import random
import string
import hashlib
import config
import json
import hmac
import base64

# cache
cache={}

def get_access_token():
    """获取并缓存 H5微应用 的 access_token"""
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
            return access_token
        else:
            print(f"获取 H5 access_token 失败: {data}")
            return None
    except requests.exceptions.RequestException as e:
        print(f"获取 H5 access_token 网络请求失败: {e}")
        return None

# === [核心修改] 简化并修正 get_sso_token 函数 ===
def get_sso_token():
    """获取企业内部应用-管理后台免登的SSO access_token"""
    url = "https://oapi.dingtalk.com/sso/gettoken"
    params = { "corpid": config.CORP_ID, "corpsecret": config.SSO_SECRET }
    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        if data.get("errcode") == 0:
            print("成功获取 SSO Token。")
            return True, data.get("access_token")
        else:
            print(f"获取 SSO access_token 失败: {data}")
            return False, data # 返回原始错误信息
    except requests.exceptions.RequestException as e:
        print(f"获取 SSO access_token 网络请求失败: {e}")
        return False, {"error": "request_failed", "message": str(e)}

def get_sso_user_info(sso_token, code):
    """使用SSO Token和免登码获取用户信息"""
    url = f"https://oapi.dingtalk.com/sso/getuserinfo?access_token={sso_token}&code={code}"
    try:
        response = requests.get(url)
        response.raise_for_status()
        data = response.json()
        if data.get("errcode") == 0:
            return True, data
        else:
            print(f"通过 SSO code 获取用户信息失败: {data}")
            return False, data # 返回原始错误信息
    except requests.exceptions.RequestException as e:
        print(f"通过 SSO code 获取用户信息网络请求失败: {e}")
        return False, {"error": "request_failed", "message": str(e)}


# ... 以下是H5微应用所需的其他函数，保持不变 ...
def get_jsapi_ticket(access_token):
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
            return ticket
        else:
            return None
    except requests.exceptions.RequestException:
        return None

def generate_signature(ticket, nonce_str, timestamp, url):
    s = f"jsapi_ticket={ticket}&noncestr={nonce_str}&timestamp={timestamp}&url={url}"
    return hashlib.sha1(s.encode('utf-8')).hexdigest()

def get_user_info_by_code(auth_code):
    access_token = get_access_token()
    if not access_token: return None
    try:
        user_id_url = f"https://oapi.dingtalk.com/user/getuserinfo?access_token={access_token}&code={auth_code}"
        user_id_response = requests.get(user_id_url)
        user_id_data = user_id_response.json()
        if user_id_data.get("errcode") != 0: return None
        userid = user_id_data["userid"]
        user_detail_url = f"https://oapi.dingtalk.com/topapi/v2/user/get?access_token={access_token}"
        detail_payload = {"userid": userid}
        user_detail_response = requests.post(user_detail_url, json=detail_payload)
        user_detail_data = user_detail_response.json()
        if user_detail_data.get("errcode") == 0:
            return {"nick": user_detail_data["result"]["name"], "unionId": user_detail_data["result"]["unionid"],
                    "userId": user_detail_data["result"]["userid"]}
        else:
            return None
    except Exception:
        return None

def send_work_notification(user_id, title, markdown_content, button_title, button_url):
    access_token = get_access_token()
    if not access_token:
        return None
    url = f"https://oapi.dingtalk.com/topapi/message/corpconversation/asyncsend_v2?access_token={access_token}"
    msg_content = {
        "msgtype": "action_card",
        "action_card": { "title": title, "markdown": markdown_content, "single_title": button_title, "single_url": button_url }
    }
    payload = { "agent_id": config.AGENT_ID, "userid_list": user_id, "msg": msg_content }
    try:
        response = requests.post(url, json=payload)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"发送oapi卡片式工作通知时网络请求失败: {e}")
        return None

def get_user_detail_by_id(user_id):
    access_token = get_access_token()
    if not access_token:
        return None
    try:
        user_detail_url = f"https://oapi.dingtalk.com/topapi/v2/user/get?access_token={access_token}"
        detail_payload = {"userid": user_id}
        user_detail_response = requests.post(user_detail_url, json=detail_payload)
        user_detail_response.raise_for_status()
        user_detail_data = user_detail_response.json()
        if user_detail_data.get("errcode") == 0:
            return { "name": user_detail_data["result"]["name"], "userid": user_detail_data["result"]["userid"] }
        else:
            print(f"获取用户详情失败 (UserID: {user_id}): {user_detail_data}")
            return None
    except Exception as e:
        print(f"获取用户详情网络请求失败: {e}")
        return None
