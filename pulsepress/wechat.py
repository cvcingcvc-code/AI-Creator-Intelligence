"""Explicit user-initiated WeChat official-account draft creation only."""

import json
import os
from threading import Lock
from time import monotonic

import httpx

import db as d
import draft_history as history
import verification
from collector import TLS
from exports import html
from visuals import render

BASE = "https://api.weixin.qq.com/cgi-bin/"
_token = ""
_expiry = 0
lock = Lock()


def configured():
    return bool(os.getenv("WECHAT_APPID") and os.getenv("WECHAT_SECRET"))


def call(path, method="POST", token=None, **kwargs):
    params = {"access_token": token} if token else {}
    if "extra_type" in kwargs:
        params["type"] = kwargs.pop("extra_type")
    try:
        r = httpx.request(method, BASE + path, params=params, verify=TLS, timeout=20, **kwargs)
        if r.status_code != 200:
            raise ValueError("微信 HTTP " + str(r.status_code))
        data = r.json()
    except (httpx.HTTPError, json.JSONDecodeError) as e:
        raise ValueError("微信网络或响应异常，请在官方后台核实") from e
    code = data.get("errcode", 0)
    if code:
        if code in (42001, 40014):
            global _expiry
            _expiry = 0
        hints = {
            48001: "缺少接口权限",
            40164: "请检查公众号 IP 白名单",
            40013: "请核对 AppID",
            40125: "请核对密钥",
            45009: "超过接口频率限制",
        }
        raise ValueError(f"微信错误 {code} · " + hints.get(code, "请在官方后台核查"))
    return data


def token():
    global _token, _expiry
    if not configured():
        raise ValueError("请先配置微信凭证")
    if monotonic() >= _expiry:
        result = call(
            "stable_token",
            json={
                "grant_type": "client_credential",
                "appid": os.environ["WECHAT_APPID"],
                "secret": os.environ["WECHAT_SECRET"],
            },
        )
        if not result.get("access_token"):
            raise ValueError("微信没有返回有效令牌")
        _token = result["access_token"]
        _expiry = monotonic() + max(0, result.get("expires_in", 0) - 300)
    return _token


def check():
    with lock:
        result = call("draft/count", "GET", token())
        if "total_count" not in result:
            raise ValueError("未确认草稿读取权限")
    return {"message": "草稿读取可用，写入权限仍需实际提交验证"}


def submit(aid, rev):
    if not configured():
        raise ValueError("未配置公众号凭证，请使用手动分发")
    with lock:
        with d.engine.begin() as c:
            a = d.one(c, d.articles, id=aid)
            if (
                not a
                or a["platform"] != "微信"
                or a["rev"] != rev
                or a["state"] != "已确认"
                or a["fact_check"] != "已核验"
            ):
                raise ValueError("仅可提交当前已确认的微信稿")
            a = history.acquire(c, aid, rev)
            if a["state"] != "已确认" or a["fact_check"] != "已核验":
                raise ValueError("稿件确认状态已改变")
            verification.require_resolved(c, a)
            if d.one(c, d.distribution, article=aid, channel="微信草稿"):
                raise ValueError("已有提交记录，请到官方后台核对，禁止重复发送")
            view = history.book(c, a)
            images = view["assets"]
            if not images or images[0]["kind"] != "封面":
                raise ValueError("请先生成封面")
            if len(a["title"]) > 64:
                raise ValueError("请将标题缩短至 64 字以内")
            watermark = view["watermark"]
            jid = d.add(
                c, d.distribution, article=aid, channel="微信草稿", rev=rev, status="上传中", updated=d.now()
            )
        attempted = False
        try:
            access = token()
            urls = {}
            for v in images:
                files = {"media": ("pulse.png", render(v, "微信", watermark), "image/png")}
                if v["kind"] == "封面":
                    cover = call("material/add_material", token=access, files=files, extra_type="image")[
                        "media_id"
                    ]
                else:
                    urls[v["id"]] = call("media/uploadimg", token=access, files=files)["url"]
            with d.engine.connect() as c:
                current = d.one(c, d.articles, id=aid)
                if current["rev"] != rev or current["state"] != "已确认":
                    raise ValueError("稿件已改变，停止提交")
                doc = html(c, a, True, urls)
            payload = {
                "articles": [
                    {"title": a["title"], "content": doc, "digest": a["intro"][:100], "thumb_media_id": cover}
                ]
            }
            attempted = True
            remote = call(
                "draft/add",
                token=access,
                content=json.dumps(payload, ensure_ascii=False).encode(),
                headers={"Content-Type": "application/json"},
            )["media_id"]
            if not remote:
                raise ValueError("无法确认微信侧结果")
        except Exception as exc:
            error = str(exc) if isinstance(exc, ValueError) else "上传失败，请检查接口响应"
            with d.engine.begin() as c:
                d.edit(
                    c,
                    d.distribution,
                    jid,
                    status="结果待核实" if attempted else "失败",
                    error=error,
                    updated=d.now(),
                )
            raise ValueError(error) from exc
        with d.engine.begin() as c:
            d.edit(c, d.distribution, jid, status="已入微信草稿箱", remote_id=remote, updated=d.now())
            if d.one(c, d.articles, id=aid)["rev"] == rev:
                d.edit(c, d.articles, aid, state="待手动发布", updated=d.now())
                d.put(c, d.drafts, dict(article=aid), rev=rev, status="待手动发布", updated=d.now())
        return {"message": "已保存到公众号草稿箱，未发布"}
