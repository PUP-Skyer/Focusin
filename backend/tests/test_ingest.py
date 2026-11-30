import datetime
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import db
import ingest


class ScheduleTimeBaseTests(unittest.TestCase):
    def setUp(self):
        repo_root = Path(__file__).resolve().parents[2]
        self.tmp = tempfile.TemporaryDirectory(prefix=".qq-ingest-test-", dir=repo_root)
        self.addCleanup(self.tmp.cleanup)
        self.db_patch = mock.patch.object(db, "DB_PATH", str(Path(self.tmp.name) / "focusin.db"))
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)
        db.init()

    def event_start_at(self, ts):
        dedup_key = f"msg:{ts or 'empty'}"
        ingest.ingest("qq", "conv:时间锚", "时间锚群", "小明", ts, "明天下午3点开会", dedup_key)
        message = db.q("SELECT * FROM messages WHERE dedup_key=?", (dedup_key,))[0]
        rows = db.q("SELECT * FROM schedule_events WHERE source_msg_id=?", (message["id"],))
        self.assertEqual(len(rows), 1)
        return rows[0]["start_at"]

    def test_second_precision_timestamp_anchors_the_event(self):
        self.assertEqual(self.event_start_at("2020-03-05 08:00:00"), "2020-03-06 15:00")

    def test_minute_precision_timestamp_anchors_the_event(self):
        self.assertEqual(self.event_start_at("2020-03-05 08:00"), "2020-03-06 15:00")

    def test_unusable_timestamp_keeps_the_now_fallback(self):
        expected = (datetime.datetime.now() + datetime.timedelta(days=1)).strftime("%Y-%m-%d 15:00")
        for ts in ("", "2020-03-05T08:00:00", "昨天"):
            with self.subTest(ts=ts):
                self.assertEqual(self.event_start_at(ts), expected)


if __name__ == "__main__":
    unittest.main()
