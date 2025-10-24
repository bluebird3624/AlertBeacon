import yaml
import aiohttp
from aiohttp import BasicAuth
import asyncio
import smtplib
from email.message import EmailMessage
import json
import os
import traceback
import zohomail as zoho

BASE_DIR = os.path.dirname(__file__)
CONFIG_FILE = os.path.join(BASE_DIR, "config", "alertbeacon.yml")
SENT_ALERTS_FILE = os.path.join(BASE_DIR, "sent_alerts.json")


class ConfigLoader:
    @staticmethod
    def load(path):
        with open(path, 'r') as f:
            return yaml.safe_load(f)


class EmailSender:
    def __init__(self, smtp_server, smtp_port, smtp_username, smtp_password):
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.smtp_username = smtp_username
        self.smtp_password = smtp_password

    async def send(self, subject: str, body: str, recipients: list[str]):
        # Run blocking email send in executor to not block event loop
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._send_email_sync, subject, body, recipients)

    def _send_email_sync(self, subject, body, recipients):
        msg = EmailMessage()
        msg["From"] = self.smtp_username
        msg["To"] = ", ".join(recipients)
        msg["Subject"] = subject
        msg.set_content("This email requires an HTML-capable email client.")
        msg.add_alternative(body, subtype='html')

        try:
            with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                server.starttls()
                server.login(self.smtp_username, self.smtp_password)
                server.send_message(msg)
            print(f"    Email sent to {recipients}")
        except Exception:
            print(f"    Failed to send email to {recipients}")
            traceback.print_exc()


def retry(max_attempts=3, delay=2, backoff=2):
    """Retry decorator for async functions with exponential backoff."""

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


class NotificationManager:
    def __init__(self, config):
        self.global_emails = config.get('global_notify_emails', [])
        self.global_notification_methods = config.get('global_notification_methods', {})
        self.email_sender = None
        if 'email' in self.global_notification_methods:
            self.email_sender = EmailSender(
                smtp_server=self.global_notification_methods['email']['smtp_server'],
                smtp_port=self.global_notification_methods['email']['smtp_port'],
                smtp_username=self.global_notification_methods['email']['smtp_username'],
                smtp_password=self.global_notification_methods['email']['smtp_password'],
            )
        elif 'zoho' in self.global_notification_methods:
            self.email_sender = zoho.ZohoEmailSender(
                api_key=self.global_notification_methods['zoho']['api_key'],
                from_address=self.global_notification_methods['zoho']['from_address'],
                base_url=self.global_notification_methods['zoho']['base_url']
            )

    def get_emails_for_server(self, server):
        server_emails = server.get('notify_emails')
        if server_emails is None or len(server_emails) == 0:
            return self.global_emails
        return server_emails

    def get_senders_for_server(self, server):
        notification_methods = server.get('notification_methods', self.global_notification_methods)
        senders = []
        # Add SMTP sender if configured
        if 'email' in notification_methods:
            senders.append(EmailSender(
                smtp_server=notification_methods['email']['smtp_server'],
                smtp_port=notification_methods['email']['smtp_port'],
                smtp_username=notification_methods['email']['smtp_username'],
                smtp_password=notification_methods['email']['smtp_password'],
            ))
        # Add Zoho sender if configured
        if 'zoho' in notification_methods:
            senders.append(zoho.ZohoEmailSender(
                api_key=notification_methods['zoho']['api_key'],
                from_address=notification_methods['zoho']['from_address'],
                base_url=notification_methods['zoho']['base_url']
            ))
        return senders

    @retry(max_attempts=3, delay=2)
    async def send_notifications(self, subject, body, recipients, senders):
        for sender in senders:
            await sender.send(subject, body, recipients)


class AlertTracker:
    def __init__(self, filename):
        self.filename = filename
        self.sent_alerts = set()
        self.lock = asyncio.Lock()

    async def load(self):
        if os.path.exists(self.filename):
            try:
                with open(self.filename, 'r') as f:
                    data = json.load(f)
                self.sent_alerts = set(data)
                print(f"Loaded {len(self.sent_alerts)} sent alert IDs from {self.filename}")
            except Exception as e:
                print(f"Failed to load sent alerts from file: {e}")
                self.sent_alerts = set()
        else:
            self.sent_alerts = set()

    async def save(self):
        async with self.lock:
            try:
                with open(self.filename, 'w') as f:
                    json.dump(list(self.sent_alerts), f)
                print(f"Saved {len(self.sent_alerts)} sent alert IDs to {self.filename}")
            except Exception as e:
                print(f"Failed to save sent alerts to file: {e}")

    async def filter_new_alerts(self, alert_json):
        new_alerts = []
        async with self.lock:
            hits = alert_json.get('hits', {}).get('hits', [])
            for hit in hits:
                alert_uuid = hit.get('_source', {}).get('kibana.alert.uuid')
                if alert_uuid and alert_uuid not in self.sent_alerts:
                    new_alerts.append(hit)
                    self.sent_alerts.add(alert_uuid)

        if new_alerts:
            await self.save()
        return new_alerts


def format_alert_data(alert_hits):
    if not alert_hits:
        return "No new active alerts found."

    status_colors = {
        "active": "#ff4c4c",    # red for active alerts (critical)
        "warning": "#ffcc00",   # yellow for warning
        "resolved": "#4caf50",  # green for resolved
        "unknown": "#999999",   # grey for unknown
    }

    def get_status_color(status):
        return status_colors.get(status.lower(), status_colors["unknown"])
    

    messages = []
    for hit in alert_hits:
        source = hit.get('_source', {})
        monitor_name = source.get('monitor.name', 'Unknown Monitor')
        alert_reason = source.get('kibana.alert.reason', 'No reason provided')
        alert_status = source.get('kibana.alert.status', 'unknown')
        alert_time = source.get('@timestamp', 'unknown time')

        

        color = get_status_color(alert_status)

        if alert_status.lower() == "active":
            display_msg = "Service down"
        else:
            display_msg = alert_status

        msg = f"""
        <div style="border:1px solid #ddd; padding:15px; margin-bottom:10px; border-radius:8px; font-family: Arial, sans-serif;">
            <h3 style="margin: 0 0 10px 0; color: {color};">{monitor_name}</h3>
            <p style="margin: 5px 0;"><strong>Status:</strong> <span style="color: {color}; text-transform: capitalize;">{display_msg}</span></p>
            <p style="margin: 5px 0;"><strong>Time:</strong> {alert_time}</p>
            <p style="margin: 5px 0;"><strong>Reason:</strong> {alert_reason}</p>
        </div>
        """
        messages.append(msg)

        html_output = f"""
        <div style="max-width: 600px; margin: auto;">
        {''.join(messages)}
        </div>
        """

    return html_output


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


async def poll_server(server, notification_manager, alert_tracker, session):
    print(f"Polling server: {server['name']} ...")
    resp_json = await poll_elastic(session, server)
    if resp_json is None:
        return

    new_alert_hits = await alert_tracker.filter_new_alerts(resp_json)

    if not new_alert_hits:
        print(f"  No new alerts found on {server['name']}.")
        return

    notify_emails = notification_manager.get_emails_for_server(server)
    senders = notification_manager.get_senders_for_server(server)

    print(f"  NEW ALERTS on {server['name']}! Notifying: {notify_emails}")

    subject = f"Alert from {server['name']}"
    body = format_alert_data(new_alert_hits)

    await notification_manager.send_notifications(subject, body, notify_emails, senders)


async def poll_servers_continuously(config, alert_tracker, notification_manager, poll_interval):
    print(f"Starting continuous polling (interval: {poll_interval} seconds)...")
    try:
        while True:
            async with aiohttp.ClientSession() as session:
                tasks = [
                    poll_server(server, notification_manager, alert_tracker, session)
                    for server in config.get('servers', [])
                ]
                await asyncio.gather(*tasks)
            
            print(f"\nWaiting {poll_interval} seconds before next poll...")
            try:
                await asyncio.sleep(poll_interval)
            except asyncio.CancelledError:
                print("\nPolling interrupted. Shutting down gracefully...")
                break
    except KeyboardInterrupt:
        print("\nPolling interrupted. Shutting down gracefully...")
    except Exception as e:
        print(f"\nUnexpected error during polling: {e}")
        traceback.print_exc()


async def main():
    config = ConfigLoader.load(CONFIG_FILE)
    
    # Get poll interval from config or use default (300 seconds = 5 minutes)
    poll_interval = config.get('poll_interval_seconds', 300)
    print(f"Poll interval set to {poll_interval} seconds")

    alert_tracker = AlertTracker(SENT_ALERTS_FILE)
    await alert_tracker.load()

    notification_manager = NotificationManager(config)

    try:
        await poll_servers_continuously(config, alert_tracker, notification_manager, poll_interval)
    except KeyboardInterrupt:
        print("\nApplication interrupted. Goodbye!")
    except Exception as e:
        print(f"\nApplication error: {e}")
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
