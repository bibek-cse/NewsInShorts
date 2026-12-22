from datetime import datetime, timedelta
from unittest.mock import MagicMock
import unittest
from newsinshorts.discovery import IST, keywords, next_slot, fresh, weights
from newsinshorts.performance import choose, snapshot
from newsinshorts.mirror import metadata, sync


class TestDiscovery(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 21, 7, tzinfo=IST)
        self.item = dict(id="abc", lang="en", hook="A new interface for every answer.",
                         text="OpenAI announced that ChatGPT uses Intelligent UI.", group="AI", domain="AI",
                         sources=[dict(publisher="OpenAI", title="ChatGPT updates", date="18 Dec 2026", url="https://openai.com/")],
                         added=self.now.timestamp(), youtube="queued", ytAuto=True)

    def test_copy(self):
        for lang in ["en","hi","bn"]:
            s = dict(self.item, lang=lang)
            self.assertIn("ChatGPT", keywords(s))
            self.assertIn("Intelligent UI", keywords(s))
            self.assertIn("ChatGPT", metadata(s, "private")["snippet"]["title"])

    def test_schedule(self):
        slots = []
        for hour in (8,13,19):
            slots.append(next_slot(self.now, slots))
            self.assertEqual(slots[-1].hour, hour)
        self.assertIsNone(next_slot(self.now, slots))
        feed = dict(shorts=[dict(self.item, ytAuto=False), dict(self.item, paid=True)])
        self.assertIsNone(choose(feed,self.now,[],{})[0])
        feed["shorts"].append(self.item)
        self.assertEqual(choose(feed,self.now,[],{})[0], self.item)

    def test_fresh(self):
        self.assertFalse(fresh(self.item,self.now+timedelta(days=9)))
        self.assertFalse(fresh(dict(self.item,group="Explore",hook="Kolkata in 2022"), self.now))

    def test_interruption(self):
        api = MagicMock()
        api.channels().list().execute.return_value = {"items":[{"id":"target","contentDetails":{"relatedPlaylists":{"uploads":"p"}}}]}
        api.playlistItems().list().execute.return_value = {"items":[{"snippet":{
            "description":"https://bibek-cse.github.io/NewsInShorts/#abc",
            "resourceId":{"videoId":"known"}}}]}
        feed = dict(shorts=[dict(self.item,youtube="sending")])
        sync(None,api,"private",MagicMock(),MagicMock(),feed)
        self.assertEqual(feed["shorts"][0]["youtube"], "uploaded")
        api.videos().insert.assert_not_called()

    def test_metrics(self):
        feed = dict(shorts=[dict(self.item,youtube="ABCDEFGHIJK")])
        api = MagicMock()
        api.videos().list().execute.return_value = {"items":[dict(id="ABCDEFGHIJK",
            snippet=dict(publishedAt=(self.now-timedelta(days=7)).isoformat(),title="Test"),
            status=dict(privacyStatus="public"),statistics=dict(viewCount="150",likeCount="6"))]}
        taken, result = snapshot(api,feed,self.now)
        self.assertEqual(len(taken),1)
        self.assertFalse(result)
        self.assertEqual(weights([feed["shorts"][0]["ytSamples"]["7"]]*3)["AI"],1)

    def test_automatic_release(self):
        from unittest.mock import patch
        import tempfile
        from pathlib import Path
        from newsinshorts import mirror
        api = MagicMock()
        api.channels().list().execute.return_value = {"items":[{"id":"target"}]}
        insert = api.videos().insert
        insert.return_value.execute.return_value = {"id":"12345678901","status":{"privacyStatus":"private","publishAt":"2026-12-21T02:30:00Z"}}
        api.playlists().list().execute.return_value = {"items":[{"id":"ai","snippet":{"title":"AI & Technology Explained | NewsInShorts"}}]}
        item = dict(self.item, domain="AI")
        feed = dict(shorts=[dict(item, id="old",ytAuto=False),item])
        with tempfile.TemporaryDirectory() as tmp, patch.object(mirror,"on_channel",return_value={"prior":"known"}), \
                patch("newsinshorts.performance.datetime") as clock, patch("newsinshorts.performance.trending_india",return_value=[]), \
                patch.dict("os.environ",{"YT_PLAYLISTS":"","YT_ANALYTICS_OAUTH":"","YT_TRIAL_END":"2027-01-04"}):
            clock.now.return_value = self.now
            (Path(tmp)/"media").mkdir()
            (Path(tmp)/"media"/"abc.mp4").write_bytes(b"video")
            sync(Path(tmp),api,"public",MagicMock(),MagicMock(),feed,automatic=True)
        insert.assert_called_once()
        status = insert.call_args.kwargs["body"]["status"]
        self.assertEqual(status["publishAt"], "2026-12-21T02:30:00Z")
        self.assertEqual(status["privacyStatus"],"private")
        self.assertEqual(feed["shorts"][0]["youtube"],"queued")
        self.assertEqual(item["youtube"],"12345678901")
        self.assertEqual(api.playlistItems().insert.call_args.kwargs["body"]["snippet"]["playlistId"],"ai")
