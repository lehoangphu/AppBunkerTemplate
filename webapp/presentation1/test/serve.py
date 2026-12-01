"""Isolated actual-template/socket fixture: never calls AI services or a database."""
import json
import os
import queue
import sys
import threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from flask import Blueprint,Flask,jsonify,request
from flask_sock import Sock
import auth
import freshness
from pwa import pwa_context
from presentation1 import bp
from presentation1 import live
import presentation1
from presentation1.deck import LEGACY_DEMO
if os.getenv('PRESENTATION1_TEST_DECK')!='azure':presentation1.DEFAULT_DECK=LEGACY_DEMO
from presentation1.stream import register_stream

app=Flask(__name__,template_folder=str(Path(__file__).resolve().parents[2]/'templates'),static_folder=str(Path(__file__).resolve().parents[2]/'static'))
freshness.init_app(app)
auth.init_app(app);app.register_blueprint(bp);register_stream(Sock(app))
app.register_blueprint(Blueprint("feedback", __name__, static_folder=str(Path(__file__).resolve().parents[2]/"feedback"/"static")))
providers=[]
class Fixture:
    def __init__(self):self.events=queue.Queue();self.closed=False;self.audio=0;providers.append(self)
    def send(self,raw):
        data=json.loads(raw)
        if data.get('type')=='session.input_audio.append':self.audio+=1
    def recv(self,timeout=None):
        if self.closed:return '{"type":"session.closed"}'
        try:return json.dumps(self.events.get(timeout=timeout))
        except queue.Empty:raise TimeoutError
    def close(self):self.closed=True
live.configured=lambda:request.args.get('disabled')!='1'
live.open_session=lambda deck:Fixture()
@app.context_processor
def context():return {'pwa':pwa_context('/presentation1/'),'auth_enabled':False}
@app.post('/__test/event')
def emit():
    active=[p for p in providers if not p.closed]
    if not active:return jsonify(error='No provider'),409
    active[-1].events.put(request.json);return jsonify(ok=True)
@app.get('/__test/state')
def state():return jsonify(active=sum(not p.closed for p in providers),audio=sum(p.audio for p in providers))
@app.get('/privacy')
def privacy():return 'Test privacy'
@app.get('/sw.js')
def worker():
    return app.send_static_file('sw.js')

fresh_version = 1
@app.post('/__test/version')
def set_fresh_version():
    global fresh_version
    fresh_version += 1
    return jsonify(version=fresh_version)

@app.get('/static/__freshness.js')
@app.get('/presentation1/static/js/__freshness.js')
def fresh_test_asset():
    response = app.response_class(f'window.fixtureVersion={fresh_version};', mimetype='application/javascript')
    response.headers['Cache-Control'] = 'public, max-age=31536000'
    return response

if __name__=='__main__':app.run(host='127.0.0.1',port=int(os.getenv('PRESENTATION1_TEST_PORT','8087')),threaded=True,use_reloader=False)
