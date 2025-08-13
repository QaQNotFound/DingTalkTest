import requests
import time
import random
import string
import hashlib
import config
import json

# cache
cache={}

# ... (get_access_token, get_jsapi_ticket, etc. 函数保持不变) ...

def get_access_token():
    if "access_token" in cache and cache.get("access_token_expires_at", 0) > time.time():
        return cache["access_token"]
    url = "https://oapi.dingtalk.com/gettoken"
    params = {"appkey": config.CLIENT_ID, "appsecret": config.CLIENT_SECRET}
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
    s = f"jsapi_ticket={ticket}&noncestr={nonce_str}&timestamp={timestamp}&url={url}"
    return hashlib.sha1(s.encode('utf-8')).hexdigest()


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


def get_userid_by_name(name):
    all_users = get_all_users()
    for user in all_users:
        if user["name"] == name: return user["userid"]
    return None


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
    """发送卡片式工作通知（已增加详细日志）"""
    access_token = get_access_token()
    if not access_token:
        return False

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
        "msg": json.dumps(msg_content)
    }

    try:
        # --- vvv 这里是核心修改 vvv ---
        # 在发送请求前，打印所有关键信息
        print("----------- [发送工作通知] 实际请求数据 -----------")
        print(f"请求 URL: {url}")
        print(f"请求 Payload: {json.dumps(payload, indent=2, ensure_ascii=False)}")
        print("----------------------------------------------------")

        response = requests.post(url, json=payload)
        response.raise_for_status()
        data = response.json()

        if data.get("errcode") == 0:
            print(f"成功向 UserID:{user_id} 发送了oapi卡片式工作通知。")
            return True
        else:
            print(f"向 UserID:{user_id} 发送oapi卡片式工作通知失败: {data}")
            return False
    except Exception as e:
        print(f"发送oapi卡片式工作通知时网络请求失败: {e}")
        return False

# 在 dingtalk_service.py 文件末尾添加

def get_user_detail_by_id(user_id):
    """根据UserID获取用户详细信息"""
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
            # 只返回我们需要的核心信息
            return {
                "name": user_detail_data["result"]["name"],
                "userid": user_detail_data["result"]["userid"]
            }
        else:
            print(f"获取用户详情失败 (UserID: {user_id}): {user_detail_data}")
            return None
    except Exception as e:
        print(f"获取用户详情网络请求失败: {e}")
        return None