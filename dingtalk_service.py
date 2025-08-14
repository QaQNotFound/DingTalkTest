import requests
import time
import random
import string
import hashlib
import config
import json

# cache
cache={}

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
            print("通过oapi接口，获取了 access_token")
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
            print("通过oapi接口，获取了 jsapi_ticket")
            return ticket
        else:
            print(f"获取 jsapi_ticket 失败: {data}")
            return None
    except requests.exceptions.RequestException as e:
        print(f"获取 jsapi_ticket 网络请求失败: {e}")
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

# === [核心修改] 函数现在返回完整的响应字典或None ===
def send_work_notification(user_id, title, markdown_content, button_title, button_url):
    """发送工作通知，并返回钉钉的响应数据"""
    access_token = get_access_token()
    if not access_token:
        return None

    url = f"https://oapi.dingtalk.com/topapi/message/corpconversation/asyncsend_v2?access_token={access_token}"

    msg_content = {
        "msgtype": "action_card",
        "action_card": {
            "title": title,
            "markdown": markdown_content,
            "single_title": button_title,
            "single_url": button_url
        }
    }

    payload = {
        "agent_id": config.AGENT_ID,
        "userid_list": user_id,
        "msg": msg_content
    }

    try:
        response = requests.post(url, json=payload)
        response.raise_for_status()
        data = response.json()
        # 不论成功失败，都返回响应数据
        return data
    except Exception as e:
        print(f"发送oapi卡片式工作通知时网络请求失败: {e}")
        return None

# ... 以下其他函数保持不变 ...
def get_userid_by_name(name):
    all_users = get_all_users()
    for user in all_users:
        if user["name"] == name: return user["userid"]
    return None

def get_all_users():
    if "all_users" in cache and cache.get("all_users_expires_at", 0) > time.time(): return cache["all_users"]
    access_token = get_access_token()
    if not access_token: return []
    all_users = []
    try:
        dept_list_url = f"https://oapi.dingtalk.com/topapi/v2/department/listsub?access_token={access_token}"
        dept_response = requests.post(dept_list_url, json={})
        departments = dept_response.json().get("result", [])
        user_list_url = f"https://oapi.dingtalk.com/topapi/v2/user/list?access_token={access_token}"
        for dept in departments:
            dept_id = dept["dept_id"]
            cursor = 0
            while True:
                user_response = requests.post(user_list_url, json={"dept_id": dept_id, "cursor": cursor, "size": 100})
                user_data = user_response.json().get("result", {})
                all_users.extend(user_data.get("list", []))
                cursor = user_data.get("next_cursor")
                if not cursor: break
        cache["all_users"] = all_users;
        cache["all_users_expires_at"] = time.time() + 600
        return all_users
    except Exception:
        return []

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

def download_media_file(media_id):
    access_token = get_access_token()
    if not access_token:
        print("下载文件失败：无法获取access_token")
        return None
    url = f"https://oapi.dingtalk.com/media/get"
    params = { "access_token": access_token, "media_id": media_id }
    try:
        response = requests.get(url, params=params, stream=True)
        response.raise_for_status()
        if 'application/json' in response.headers.get('Content-Type', ''):
            error_data = response.json()
            print(f"下载文件失败，钉钉返回错误: {error_data}")
            return None
        print(f"成功从钉钉下载媒体文件，Media ID: {media_id}")
        return response.content
    except requests.exceptions.RequestException as e:
        print(f"下载钉钉媒体文件时网络请求失败: {e}")
        return None
