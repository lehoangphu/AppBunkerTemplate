"""Tracking, wake gating, protocol and app registration contracts without live services."""
import base64
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from flask import Blueprint, Flask
from presentation1 import bp
from presentation1.deck import LEGACY_DEMO as DEFAULT_DECK, Tracker, validate_deck
from presentation1.stream import PresentationState, authorized, bridge


class PresentationTests(unittest.TestCase):
    def test_deck_rejects_bad_shape_and_limits(self):
        for bad in (None,[],[{}],['slide'],[dict(DEFAULT_DECK[0],title='')],[dict(DEFAULT_DECK[0],script='x'*5001)],DEFAULT_DECK*11):
            with self.subTest(bad=str(bad)[:35]), self.assertRaises(ValueError):validate_deck(bad)
        self.assertEqual(validate_deck(DEFAULT_DECK),DEFAULT_DECK)

    def test_next_cue_follows_only_one_slide(self):
        tracker=Tracker(DEFAULT_DECK)
        self.assertIsNone(tracker.feed('You stay in control'))
        self.assertEqual(tracker.feed('Now let your voice lead the presentation')['index'],1)
        self.assertIsNone(tracker.feed('Let your voice lead'))
        self.assertEqual(tracker.feed('A quiet copilot stays in the background')['index'],2)

    def test_script_matches_when_cue_is_not_spoken(self):
        deck=[DEFAULT_DECK[0],dict(DEFAULT_DECK[1],cue='a totally different cue')]
        self.assertEqual(Tracker(deck).feed('The app listens to my speech and follows the prepared script')['index'],1)

    def test_common_short_phrase_cannot_advance(self):
        self.assertIsNone(Tracker([DEFAULT_DECK[0],dict(DEFAULT_DECK[1],cue='next slide')]).feed('next slide'))

    def test_wake_split_across_deltas_and_answer_timeout(self):
        state=PresentationState(DEFAULT_DECK)
        self.assertFalse(state.audio_allowed(1))
        self.assertEqual(state.feed('Hey Co',1),[])
        self.assertTrue(state.feed('pilot, why?',2)[0]['enabled'])
        self.assertTrue(state.audio_allowed(3))
        self.assertEqual(state.feed(' More of the question.',3),[])
        self.assertFalse(state.tick(48)['enabled'])
        self.assertFalse(state.audio_allowed(48))

    def test_bare_copilot_is_not_wake_phrase(self):
        state=PresentationState(DEFAULT_DECK)
        self.assertEqual(state.feed('Our Copilot helps with presentations.',1),[])
        self.assertFalse(state.audio_allowed(2))

    def test_manual_blocks_script_tracking_but_not_questions(self):
        state=PresentationState(DEFAULT_DECK)
        state.control({'type':'mode','manual':True,'index':1,'revision':8})
        self.assertEqual(state.feed('A quiet copilot stays in the background',1),[])
        event=state.feed(' Hey Copilot, explain this.',2)[0]
        self.assertTrue(event['enabled']);self.assertEqual(event['revision'],8)
        self.assertEqual(state.tracker.index,1)

    def test_question_cannot_change_slide_and_quiet_revokes_audio(self):
        state=PresentationState(DEFAULT_DECK)
        events=state.feed('Hey Copilot, what does let your voice lead mean?',1)
        self.assertEqual([event['t'] for event in events],['answer'])
        state.control({'type':'quiet','revision':4})
        self.assertFalse(state.audio_allowed(2));self.assertEqual(state.revision,4)

    def test_mute_and_mode_switch_revoke_answer(self):
        state=PresentationState(DEFAULT_DECK)
        state.feed('Hey Copilot',1)
        state.control({'type':'mic','enabled':False,'revision':1})
        self.assertFalse(state.audio_allowed(2));self.assertEqual(state.feed('hey copilot',3),[])
        state.control({'type':'mic','enabled':True,'revision':2})
        self.assertTrue(state.feed('Hey Copilot',4)[0]['enabled'])
        state.control({'type':'mode','manual':True,'index':2,'revision':3})
        self.assertFalse(state.audio_allowed(5))

    def test_answer_returns_to_quiet_after_audio_gap(self):
        state=PresentationState(DEFAULT_DECK);state.feed('Hey Copilot',1);state.last_audio=2
        self.assertIsNone(state.tick(3));self.assertFalse(state.tick(4.3)['enabled'])

    def test_origin_and_csrf_both_required(self):
        self.assertTrue(authorized('https://example.com','example.com','secret','secret'))
        for origin,token in [('https://evil.com','secret'),('https://example.com','wrong'),('', 'secret'),('https://example.com.evil.com','secret')]:
            self.assertFalse(authorized(origin,'example.com',token,'secret'))

    def test_page_configure_and_escaped_bootstrap(self):
        app=Flask(__name__,template_folder=str(Path(__file__).resolve().parents[2]/'templates'));app.secret_key='test';app.register_blueprint(bp)
        app.register_blueprint(Blueprint('feedback', __name__, static_folder='static'))
        from pwa import pwa_context
        app.context_processor(lambda:{'pwa':pwa_context('/presentation1/'),'auth_enabled':False})
        with patch('presentation1.live.configured',return_value=False):
            response=app.test_client().get('/presentation1/')
            self.assertEqual(response.status_code,200)
            self.assertIn(b'p1-start',response.data)
            self.assertEqual(app.test_client().get('/presentation1/config').json['liveConfigured'],False)

    def test_session_start_uses_live_protocol_and_bounded_handshake(self):
        from presentation1 import live
        env={'AZURE_OPENAI_GPT_LIVE_ENDPOINT':'https://example.openai.azure.com','AZURE_OPENAI_GPT_LIVE_KEY':'test-key','AZURE_OPENAI_GPT_LIVE_DEPLOYMENT':'gpt-live-1'}
        with patch.dict('os.environ',env),patch('websockets.sync.client.connect') as connect:
            conn=connect.return_value;conn.recv.return_value='{"type":"session.started"}'
            self.assertIs(live.open_session(DEFAULT_DECK),conn)
            self.assertEqual(connect.call_args.args[0],'wss://example.openai.azure.com/openai/v1/live/sessions')
            start=json.loads(conn.send.call_args.args[0]);self.assertEqual(start['type'],'session.start')
            self.assertIn('Hey Copilot',start['session']['instructions'])
            self.assertEqual(start['session']['audio']['format']['rate'],24000)
            conn.recv.side_effect=TimeoutError
            with self.assertRaises(TimeoutError):live.open_session(DEFAULT_DECK)
            conn.close.assert_called_once()

    def test_invalid_websocket_does_not_open_provider(self):
        app=Flask(__name__);app.secret_key='test'
        from unittest.mock import Mock
        ws=Mock();ws.receive.return_value=json.dumps({'csrf':'bad','deck':DEFAULT_DECK})
        with app.test_request_context('/presentation1/stream',headers={'Origin':'http://localhost'}),patch('presentation1.live.open_session') as open_session:
            from flask import session
            session['presentation1_csrf']='good';bridge(ws)
            open_session.assert_not_called();self.assertIn('Session expired',ws.send.call_args.args[0]);ws.close.assert_called_once()


if __name__=='__main__':unittest.main()
