import json
import os
import asyncio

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