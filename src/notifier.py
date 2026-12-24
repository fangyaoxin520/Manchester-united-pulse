"""推送模块：企业微信机器人、ntfy、邮件三种渠道。"""
import json
import smtplib
from email.header import Header
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import requests


def push_wecom(webhook, markdown_text):
    """企业微信机器人 webhook（也兼容钉钉/飞书需另做适配）。"""
    payload = {
        "msgtype": "markdown",
        "markdown": {"content": markdown_text},
    }
    resp = requests.post(webhook, json=payload, timeout=20)
    resp.raise_for_status()
    print(f"[push] 企业微信返回: {resp.text[:200]}")


def push_ntfy(topic, title, text):
    """ntfy.sh 推送：浏览器/手机 App 通知，无需注册。

    - 正文用 UTF-8 的 data；标题含中文/emoji，HTTP 头只能 latin-1，
      因此按 RFC 2047 编码（ntfy 会自动解码回原文），避免乱码或报错。
    - Markdown: yes 让「查看原文」等链接在 App 里可直接点击。
    - 正文超过 4096 bytes 会被 ntfy 当成附件，这里按行安全裁剪。
    """
    url = f"https://ntfy.sh/{topic}"
    encoded_title = Header(title, "utf-8").encode()
    body = text.encode("utf-8")
    if len(body) > 4090:
        lines = text.split("\n")
        while lines and len("\n".join(lines).encode("utf-8")) > 4090:
            lines.pop()
        body = "\n".join(lines).encode("utf-8")[:4090].decode("utf-8", errors="ignore").encode("utf-8")
        body += "\n…（更多内容已省略）".encode("utf-8")
        if len(body) > 4096:
            body = body[:4090]
    resp = requests.post(
        url,
        data=body,
        headers={
            "Title": encoded_title,
            "Tags": "soccer,red_circle",
            "Markdown": "yes",
        },
        timeout=20,
    )
    resp.raise_for_status()
    print(f"[push] ntfy 返回: {resp.status_code} (Markdown, {len(body)} bytes)")


def push_email(cfg, subject, html_body):
    """邮件推送（SMTP）。"""
    receivers = cfg.get("receivers", [])
    if not receivers:
        return
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = cfg["sender"]
    msg["To"] = ", ".join(receivers)
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    with smtplib.SMTP_SSL(cfg["smtp_host"], int(cfg["smtp_port"]), timeout=20) as server:
        server.login(cfg["sender"], cfg["password"])
        server.sendmail(cfg["sender"], receivers, msg.as_string())
    print(f"[push] 邮件已发送给 {len(receivers)} 人")


def push_all(config, title, markdown_text, html_body):
    """调用所有已配置的渠道。返回成功推送的渠道列表。"""
    ch = config.get("push_channels", {})
    pushed = []
    if ch.get("wecom_webhook"):
        try:
            push_wecom(ch["wecom_webhook"], markdown_text)
            pushed.append("企业微信")
        except Exception as e:
            print(f"[push] 企业微信失败: {e}")
    if ch.get("ntfy_topic"):
        try:
            push_ntfy(ch["ntfy_topic"], title, markdown_text)
            pushed.append("ntfy")
        except Exception as e:
            print(f"[push] ntfy 失败: {e}")
    email_cfg = ch.get("email", {})
    if email_cfg.get("enabled"):
        try:
            push_email(email_cfg, title, html_body)
            pushed.append("邮件")
        except Exception as e:
            print(f"[push] 邮件失败: {e}")
    return pushed
