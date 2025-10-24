import asyncio
import json
import traceback
import requests  # using requests inside the sync part

class ZohoEmailSender:
    def __init__(self, api_key, from_address, base_url):
        self.api_key = api_key
        self.from_address = from_address
        self.base_url = base_url

    async def send(self, subject: str, body: str, recipients: list[str]):
        print("Send called")
        # Run blocking API send in executor to not block event loop
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._send_email_sync, subject, body, recipients)

    def _send_email_sync(self, subject, body, recipients):
        print("Send executor called")
        payload = {
            "from": {"address": self.from_address},
            "to": [
                {"email_address": {"address": r, "name": r}}
                for r in recipients
            ],
            "subject": subject,
            "htmlbody": body
        }

        headers = {
            "Authorization": f"Zoho-enczapikey {self.api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json"
        }

        try:
            response = requests.post(self.base_url, headers=headers, data=json.dumps(payload))
            if response.status_code == 200:
                print(f"    Email sent to {recipients}")
            else:
                print(f"    Failed to send email to {recipients}")
                print(f"    Response ({response.status_code}): {response.text}")
        except Exception:
            print(f"    Failed to send email to {recipients}")
            traceback.print_exc()
