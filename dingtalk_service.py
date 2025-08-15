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


def send_work_notification(user_id, title, markdown_content, button_title, button_url):
    access_token = get_access_token()
    if not access_token:
        return None
    url = f"https://oapi.dingtalk.com/topapi/message/corpconversation/asyncsend_v2?access_token={access_token}"
    msg_content = {
        "msgtype": "action_card",
        "action_card": {"title": title, "markdown": markdown_content, "single_title": button_title,
                        "single_url": button_url}
    }
    payload = {"agent_id": config.AGENT_ID, "userid_list": user_id, "msg": msg_content}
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
            return {"name": user_detail_data["result"]["name"], "userid": user_detail_data["result"]["userid"]}
        else:
            print(f"获取用户详情失败 (UserID: {user_id}): {user_detail_data}")
            return None
    except Exception as e:
        print(f"获取用户详情网络请求失败: {e}")
        return None


# === [新增] 通过SNS临时授权码获取用户信息（用于扫码登录） ===
def get_user_info_by_sns_code(tmp_auth_code):
    """使用扫码登录获取的临时授权码，获取用户unionid"""
    url = "https://oapi.dingtalk.com/sns/getuserinfo_bycode"
    timestamp = str(int(time.time() * 1000))

    # 构造签名
    signature = hmac.new(
        config.LOGIN_APP_SECRET.encode('utf-8'),
        timestamp.encode('utf-8'),
        hashlib.sha256
    ).digest()
    signature_base64 = base64.b64encode(signature).decode('utf-8')

    params = {
        "accessKey": config.LOGIN_APP_ID,
        "timestamp": timestamp,
        "signature": signature_base64
    }
    data = {"tmp_auth_code": tmp_auth_code}

    try:
        response = requests.post(url, params=params, headers={'Content-Type': 'application/json'},
                                 data=json.dumps(data))
        response.raise_for_status()
        result = response.json()
        if result.get("errcode") == 0:
            return result.get("user_info")
        else:
            print(f"通过sns_code获取用户信息失败: {result}")
            return None
    except requests.exceptions.RequestException as e:
        print(f"通过sns_code获取用户信息网络请求失败: {e}")
        return None


# === [新增] 通过 unionid 获取用户的 userid ===
def get_userid_by_unionid(unionid):
    access_token = get_access_token()
    if not access_token:
        return None
    url = f"https://oapi.dingtalk.com/topapi/user/getbyunionid?access_token={access_token}"
    params = {"unionid": unionid}
    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        if data.get("errcode") == 0:
            return data.get("result", {}).get("userid")
        else:
            print(f"通过unionid获取userid失败: {data}")
            return None
    except requests.exceptions.RequestException as e:
        print(f"通过unionid获取userid网络请求失败: {e}")
        return None
