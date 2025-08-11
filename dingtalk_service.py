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


def get_all_users():
    """获取并缓存全公司所有员工的列表"""
    if "all_users" in cache and cache.get("all_users_expires_at", 0) > time.time():
        return cache["all_users"]

    access_token = get_access_token()
    if not access_token:
        return []

    all_users = []

    try:
        # 1. 获取所有部门列表
        dept_list_url = f"https://oapi.dingtalk.com/topapi/v2/department/listsub?access_token={access_token}"
        dept_response = requests.post(dept_list_url, json={})
        dept_response.raise_for_status()
        departments = dept_response.json().get("result", [])

        # 2. 遍历每个部门，获取该部门下的员工
        user_list_url = f"https://oapi.dingtalk.com/topapi/v2/user/list?access_token={access_token}"
        for dept in departments:
            dept_id = dept["dept_id"]
            cursor = 0
            while True:
                user_response = requests.post(user_list_url, json={"dept_id": dept_id, "cursor": cursor, "size": 100})
                user_response.raise_for_status()
                user_data = user_response.json().get("result", {})
                all_users.extend(user_data.get("list", []))

                cursor = user_data.get("next_cursor")
                if not cursor:
                    break

        cache["all_users"] = all_users
        cache["all_users_expires_at"] = time.time() + 600  # 缓存10分钟
        print(f"成功获取并缓存了 {len(all_users)} 位员工信息。")
        return all_users

    except Exception as e:
        print(f"获取全公司员工列表时出错: {e}")
        return []


def get_userid_by_name(name):
    """根据员工姓名获取UserID（支持全公司范围搜索）"""
    all_users = get_all_users()

    for user in all_users:
        if user["name"] == name:
            print(f"成功根据姓名 '{name}' 找到了 userid: {user['userid']}")
            return user["userid"]

    print(f"警告：在全公司范围内，未能根据姓名 '{name}' 找到对应的员工。")
    return None


def send_work_notification(user_id, message_content):
    """发送工作通知 (保持不变)"""
    access_token = get_access_token()
    if not access_token:
        return False

    url = f"https://oapi.dingtalk.com/topapi/message/corpconversation/async_send_v2?access_token={access_token}"
    payload = {
        "agent_id": config.AGENT_ID,
        "userid_list": user_id,
        "msg": {
            "msgtype": "text",
            "text": {
                "content": message_content
            }
        }
    }
    try:
        response = requests.post(url, json=payload)
        data = response.json()
        if data.get("errcode") == 0:
            print(f"成功向 UserID:{user_id} 发送了工作通知。")
            return True
        else:
            print(f"向 UserID:{user_id} 发送工作通知失败: {data}")
            return False
    except Exception as e:
        print(f"发送工作通知时网络请求失败: {e}")
        return False