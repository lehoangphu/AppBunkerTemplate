import json
import unittest
from pathlib import Path
from flask import Flask, url_for
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import freshness

class FreshnessTests(unittest.TestCase):
    def test_document_asset_and_release_policy(self):
        root=Path(__file__).resolve().parents[2]
        app=Flask(__name__,static_folder=str(root/'static'));freshness.init_app(app)
        @app.get('/')
        def index():return '<html>fresh</html>'
        @app.get('/private')
        def private():return 'private',200,{'Cache-Control':'no-store'}
        client=app.test_client()
        self.assertIn('no-cache',client.get('/').headers['Cache-Control'])
        self.assertEqual(client.get('/private').headers['Cache-Control'],'no-store')
        with app.test_request_context():
            url=url_for('static',filename='js/launcher.js')
        self.assertIn('rev=',url)
        with client.get(url) as response:
            self.assertEqual(response.headers['Cache-Control'],'no-cache')
        self.assertEqual(client.get('/static/release.json').headers['Cache-Control'],'no-store')
