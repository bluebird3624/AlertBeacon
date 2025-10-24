import yaml
import asyncio
import aiohttp
from aiohttp import BasicAuth
import smtplib
from email.message import EmailMessage
import time
import traceback
import alert_persistence as ap


CONFIG_FILE = "alertbeacon.yml"
SENT_ALERTS_FILE = "sent_alerts.json"


def load_config(path):
    with open(path, 'r') as f:
        return yaml.safe_load(f)


def retry(max_attempts=3, delay=2, backoff=2):
    """Simple retry decorator with exponential backoff."""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            attempts = 0
            current_delay = delay
            while attempts < max_attempts:
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    attempts += 1
                    print(f"    Error: {e}. Retry {attempts}/{max_attempts} in {current_delay}s")
                    if attempts == max_attempts:
                        print("    Max retries reached. Giving up.")
                        traceback.print_exc()
                        return
                    await asyncio.sleep(current_delay)
                    current_delay *= backoff
        return wrapper
    return decorator


def format_alert_data(alert_json):
    """
    Extract key alert info and format a readable message.
    Handles the case of multiple alerts by summarizing them.
    """
    hits = alert_json.get('hits', {}).get('hits', [])
    if not hits:
        return "No active alerts found."

    messages = []
    for hit in hits:
        source = hit.get('_source', {})
        monitor_name = source.get('monitor.name', 'Unknown Monitor')
        alert_reason = source.get('kibana.alert.reason', 'No reason provided')
        alert_status = source.get('kibana.alert.status', 'unknown')
        alert_time = source.get('@timestamp', 'unknown time')

        msg = (
            f"Monitor: {monitor_name}\n"
            f"Status: {alert_status}\n"
            f"Time: {alert_time}\n"
            f"Reason: {alert_reason}\n"
            "--------------------------"
        )
        messages.append(msg)

    return "\n".join(messages)


class NotificationSender:
    """Base notification sender interface."""

    async def send(self, subject: str, body: str, recipients: list[str]):
        raise NotImplementedError


class EmailSender(NotificationSender):
    def __init__(self, smtp_server, smtp_port, smtp_username, smtp_password):
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.smtp_username = smtp_username
        self.smtp_password = smtp_password

    @retry(max_attempts=3, delay=2)
    async def send(self, subject: str, body: str, recipients: list[str]):
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._send_email_sync, subject, body, recipients)

    def _send_email_sync(self, subject, body, recipients):
        msg = EmailMessage()
        msg["From"] = self.smtp_username
        msg["To"] = ", ".join(recipients)
        msg["Subject"] = subject
        msg.set_content(body)

        with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
            server.starttls()
            server.login(self.smtp_username, self.smtp_password)
            server.send_message(msg)
        print(f"    Email sent to {recipients}")


def get_email_sender(config: dict):
    email_cfg = config.get('email')
    if not email_cfg:
        raise ValueError("Email config missing")
    return EmailSender(
        smtp_server=email_cfg['smtp_server'],
        smtp_port=email_cfg['smtp_port'],
        smtp_username=email_cfg['smtp_username'],
        smtp_password=email_cfg['smtp_password']
    )


def get_notification_senders(notification_methods_config):
    senders = []
    if not notification_methods_config:
        return senders

    if 'email' in notification_methods_config:
        senders.append(get_email_sender(notification_methods_config))
    # Add other senders here later
    return senders


def get_notify_emails(global_emails, server_emails):
    if not server_emails:
        return global_emails
    return server_emails


async def poll_elastic(session, server):
    url = server['endpoint']
    auth = aiohttp.BasicAuth(server['username'], server['password'])
    payload = {
        "query": {
            "bool": {
                "must": [
                    { "term": { "kibana.alert.status": "active" } }
                ]
            }
        }
    }
    try:
        async with session.post(url, auth=auth, json=payload) as response:
            response.raise_for_status()
            resp_json = await response.json()
            return resp_json
    except Exception as e:
        print(f"  Failed to poll {server['name']}: {e}")
        return None


async def notify_alerts(server, alert_data, recipients, notification_senders):
    subject = f"Alert from {server['name']}"
    body = format_alert_data(alert_data)
    for sender in notification_senders:
        await sender.send(subject, body, recipients)


async def poll_server(server, global_emails, global_notification_methods, session):
    print(f"Polling server: {server['name']} ...")
    resp_json = await poll_elastic(session, server)
    if resp_json is None:
        return

    total_alerts = resp_json.get('hits', {}).get('total', {}).get('value', 0)
    notify_emails = get_notify_emails(global_emails, server.get('notify_emails'))

    server_methods_cfg = server.get('notification_methods') or global_notification_methods
    notification_senders = get_notification_senders(server_methods_cfg)

    if total_alerts > 0:
        print(f"  ALERT FOUND on {server['name']}! Notifying: {notify_emails}")
        await notify_alerts(server, resp_json, notify_emails, notification_senders)
    else:
        print(f"  No alerts found on {server['name']}.")


async def main():
    config = load_config(CONFIG_FILE)
    alert_tracker = ap.AlertTracker(SENT_ALERTS_FILE)
    await alert_tracker.load()
    
    global_emails = config.get('global_notify_emails', [])
    global_notification_methods = config.get('global_notification_methods', {})

    async with aiohttp.ClientSession() as session:
        tasks = [
            poll_server(server, global_emails, global_notification_methods, session)
            for server in config.get('servers', [])
        ]
        await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(main())
