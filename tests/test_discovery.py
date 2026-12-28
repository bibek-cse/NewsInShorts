from datetime import datetime, timedelta
from unittest.mock import MagicMock
import unittest
from newsinshorts.discovery import IST, keywords, fresh, weights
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
        from newsinshorts.slots import next_release, WINDOWS, now_india
        import random, time
        now, taken = self.now.timestamp(), []
        for n in range(40):
            at = next_release(("en", "hi", "bn")[n % 3], taken, now, rng=random.Random(n))
            if at:
                self.assertTrue(now < at < now + 16 * 3600 and all(abs(at - x) >= 2.25 * 3600 for x in taken))
                taken.append(at)
        days = [time.strftime("%d", now_india(x)) for x in taken]
        self.assertTrue(len(taken) >= 3 and max(days.count(d) for d in days) <= 5)
        self.assertLess(next_release("en", [], now, soon=True), now + 3600)
        feed = dict(shorts=[dict(self.item, ytAuto=False), dict(self.item, paid=True)])
        self.assertIsNone(choose(feed,self.now,[],{})[0])
        feed["shorts"].append(self.item)
        self.assertEqual(choose(feed,self.now,[],{})[0], self.item)
        # English leads. After three English shorts the Hindi version of another story goes next, once a day.
        hindi = dict(self.item, id="other-hi", lang="hi", pair="other")
        done = [dict(self.item, id=f"done{i}", pair=f"done{i}", domain=d, youtube="ABCDEFGHIJK", ytAt=int(now) - 3600) for i, d in enumerate(["World", "World", "World"])]
        feed["shorts"] = [*done[:1], self.item, hindi]
        self.assertEqual(choose(feed,self.now,[],{})[0]["id"], self.item["id"])
        feed["shorts"] = [*done, self.item, hindi]
        self.assertEqual(choose(feed,self.now,[],{})[0]["id"], "other-hi")
        feed["shorts"] = [*done, dict(hindi, id="was-hi", pair="was", youtube="ABCDEFGHIJK", ytAt=int(now) - 3600), self.item, hindi]
        self.assertEqual(choose(feed,self.now,[],{})[0]["id"], self.item["id"])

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
                patch("newsinshorts.performance.datetime") as clock, patch("newsinshorts.performance.trending_now",return_value=[]), \
                patch.dict("os.environ",{"YT_PLAYLISTS":"","YT_ANALYTICS_OAUTH":"","YT_TRIAL_END":""}):
            clock.now.return_value = self.now
            (Path(tmp)/"media").mkdir()
            (Path(tmp)/"media"/"abc.mp4").write_bytes(b"video")
            sync(Path(tmp),api,"public",MagicMock(),MagicMock(),feed,automatic=True)
        insert.assert_called_once()
        status = insert.call_args.kwargs["body"]["status"]
        self.assertRegex(status["publishAt"], r"^2026-12-2[12]T[0-9:]{8}Z$")
        self.assertGreater(item["ytAt"], self.now.timestamp())
        self.assertEqual(status["privacyStatus"],"private")
        self.assertEqual(feed["shorts"][0]["youtube"],"queued")
        self.assertEqual(item["youtube"],"12345678901")
        self.assertEqual(api.playlistItems().insert.call_args.kwargs["body"]["snippet"]["playlistId"],"ai")
