from datetime import datetime, timedelta
from unittest.mock import MagicMock
import unittest
from newsinshorts.discovery import IST, keywords, next_slot, fresh, weights
from newsinshorts.performance import choose, snapshot
from newsinshorts.mirror import metadata, sync


class TestDiscovery(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 21, 7, tzinfo=IST)
        self.item = dict(id="abc", lang="en", hook="India's answer to GPS is back.",
                         text="ISRO announced that NavIC uses NVS-03.", group="Tech", domain="Space",
                         sources=[dict(publisher="ISRO", date="18 Dec 2026", url="https://www.isro.gov.in/")],
                         added=self.now.timestamp(), youtube="queued", ytAuto=True)

    def test_copy(self):
        for lang in ["en","hi","bn"]:
            s = dict(self.item, lang=lang)
            self.assertIn("NavIC", keywords(s))
            self.assertIn("NVS-03", keywords(s))
            self.assertIn("NavIC", metadata(s, "private")["snippet"]["title"])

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
        self.assertEqual(weights([feed["shorts"][0]["ytSamples"]["7"]]*3)["Space"],1)
