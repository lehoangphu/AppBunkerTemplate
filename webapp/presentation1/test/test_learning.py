import copy
import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from presentation1.deck import DEFAULT_DECK,LEGACY_DEMO,Tracker,validate_deck
from presentation1.learning import deck_key,profile_cues
from presentation1.stream import PresentationState

class LearningTests(unittest.TestCase):
    def profile(self,cues):return {'version':1,'deckKey':deck_key(LEGACY_DEMO),'cues':cues}
    def test_transcript_plan_uses_edited_order(self):
        from presentation1.learning import transcript_plan
        deck = validate_deck(DEFAULT_DECK)
        rows = [
            {"kind": "topic", "cue": "Azure keeps useful services together"},
            {"kind": "slide", "index": 3},
            {"kind": "topic", "cue": "Create a private project first"},
            {"kind": "slide", "index": 4},
        ]
        plan = transcript_plan({"deckKey": deck_key(deck), "rows": rows}, deck)
        state = PresentationState(deck, plan=plan)
        self.assertEqual(state.feed("Create a private project first", 1), [])
        self.assertEqual(state.feed(" Azure keeps useful services together", 2)[0]["index"], 3)
        self.assertEqual(state.feed("Create a private project first", 3)[0]["index"], 4)
        moved = [rows[0], rows[2], rows[1], rows[3]]
        self.assertEqual(transcript_plan({"deckKey": deck_key(deck), "rows": moved}, deck), [])
        moved = [rows[0], rows[2], rows[1]]
        state = PresentationState(deck, plan=transcript_plan({"deckKey": deck_key(deck), "rows": moved}, deck))
        self.assertEqual(state.feed("Azure keeps useful services together", 1), [])
        self.assertEqual(state.feed("Create a private project first", 2)[0]["index"], 3)

    def test_authored_talk_is_complete_and_valid(self):
        deck=validate_deck(DEFAULT_DECK)
        self.assertEqual(len(deck),28)
        self.assertEqual(len({s['group'] for s in deck}),18)
        self.assertEqual([s['part'] for s in deck if s['group']=='playbook'],list(range(6)))
        self.assertTrue(all(s['script'] and s['cue'] for s in deck))
        self.assertFalse(any(slide["visual"] == "tokens" for slide in deck))

    def test_opening_reveals_three_topic_agenda_on_cue(self):
        deck = validate_deck(DEFAULT_DECK)
        hook, agenda = deck[:2]
        self.assertEqual((hook['group'], agenda['group']), ('opening', 'opening'))
        self.assertEqual((agenda['visual'], agenda['part'], agenda['parts']), ('agenda', 1, 2))
        self.assertEqual(len(agenda['body'].splitlines()), 3)
        self.assertTrue(agenda['script'].startswith(agenda['cue']))
        self.assertEqual(Tracker(deck).feed("Today's agenda has three topics")['index'], 1)

    def test_credit_activation_is_the_first_setup_slide_and_has_a_cue(self):
        deck = validate_deck(DEFAULT_DECK)
        activation = deck[2]
        self.assertEqual(activation["title"], "Step 0: Activate $150 Azure Credit")
        self.assertEqual((activation["visual"], activation["topic"]), ("activation", 1))
        tracker = Tracker(deck, index=1)
        self.assertEqual(tracker.feed("Step zero: activate your Azure credit.")["index"], 2)
        self.assertEqual(tracker.feed("Let's start with the setup.")["index"], 3)

    def test_setup_follows_each_step_without_extra_reveals(self):
        deck = validate_deck(DEFAULT_DECK)
        self.assertEqual([slide["visual"] for slide in deck[3:8]], ["pipeline", "foundry", "harness-intro", "terminal", "bridge"])
        self.assertEqual(deck[6]["label"], "Let the agent guide setup")
        foundry = deck[4]
        self.assertEqual((foundry["topic"], foundry["section"]), (1, "Part 1: Step 1 / Microsoft Foundry"))
        tracker = Tracker(deck, index=3)
        self.assertEqual(tracker.feed("Step one: allocate your first Azure Foundry resource.")["index"], 4)
        self.assertEqual(tracker.feed("Step two: hook that model up to an agent harness.")["index"], 5)
        self.assertEqual(tracker.feed("Step three: connect your agent to your Azure subscription.")["index"], 6)
        self.assertEqual(tracker.feed("So that's the setup.")["index"], 7)

    def test_authored_scenes_follow_the_three_agenda_topics(self):
        groups = (
            ("activation", "setup", "model", "harness", "cli", "bridge"),
            ("foundation", "playbook", "app-store", "cost-control", "subapps", "more-app-demos"),
            ("remote-build", "master-builder-story", "native-builds", "builder", "ending"),
        )
        topics = {"opening": None}
        topics.update((group, topic) for topic, chapter in enumerate(groups, 1) for group in chapter)
        deck = validate_deck(DEFAULT_DECK)
        for slide in deck:
            topic = topics[slide["group"]]
            self.assertEqual(slide.get("topic"), topic)
            if topic is not None:
                self.assertTrue(slide["section"].startswith(f"Part {topic}: "))
        self.assertEqual(deck[3]["section"], "Part 1: The setup to turn $150 into intelligence")

    def test_topic_metadata_validates_without_changing_cue_fingerprint(self):
        untinted = [DEFAULT_DECK[0]]
        for topic in (1, 2, 3):
            themed = [dict(untinted[0], topic=topic)]
            self.assertEqual(validate_deck(themed)[0]["topic"], topic)
            self.assertEqual(deck_key(themed), deck_key(untinted))
        for topic in (True, 1.0, "2", None, 0, 4):
            with self.subTest(topic=topic), self.assertRaisesRegex(ValueError, "slide topic"):
                validate_deck([dict(untinted[0], topic=topic)])

    def test_deck_change_invalidates_learning(self):
        cues=[{'index':1,'anchor':'these are my distinctive final spoken words'}]
        profile=self.profile(cues);self.assertTrue(profile_cues(profile,LEGACY_DEMO))
        changed=copy.deepcopy(LEGACY_DEMO);changed[0]['script']+=' Extra words.'
        self.assertNotEqual(deck_key(changed),deck_key(LEGACY_DEMO))
        self.assertEqual(profile_cues(profile,changed),{})

    def test_bad_profile_cannot_drive_navigation(self):
        for cues in ([{'index':1,'anchor':'these are distinctive final spoken words'},{'index':2,'anchor':'these are distinctive final spoken words'}],[{'index':True,'anchor':'these are distinctive final spoken words'}],[{'index':99,'anchor':'these are distinctive final spoken words'}],[{'index':1,'anchor':'next slide'}],[{'index':1,'anchor':'these are distinctive final spoken words'}]*2):
            with self.subTest(cues=cues):self.assertEqual(profile_cues(self.profile(cues),LEGACY_DEMO),{})

    def test_learned_cue_owns_the_transition_point(self):
        cues=profile_cues(self.profile([{'index':1,'anchor':'these are my distinctive final spoken words'}]),LEGACY_DEMO)
        tracker=Tracker(LEGACY_DEMO,learned=cues)
        self.assertIsNone(tracker.feed('let your voice lead the presentation'))
        self.assertEqual(tracker.feed('these are my distinctive final spoken words')['index'],1)
        self.assertEqual(tracker.feed('a quiet copilot stays in the background')['index'],2)

    def test_rehearsal_is_silent_and_never_automatically_navigates(self):
        state=PresentationState(LEGACY_DEMO,rehearsal=True)
        self.assertEqual(state.feed('Hey Copilot explain this and let your voice lead the presentation',1),[])
        self.assertFalse(state.audio_allowed(2));self.assertEqual(state.tracker.index,0)

    def test_visual_metadata_is_validated(self):
        for slide in (dict(DEFAULT_DECK[0],visual=['bad']),dict(DEFAULT_DECK[0],part=True),dict(DEFAULT_DECK[0],group='x'*81)):
            with self.assertRaises(ValueError):validate_deck([slide])

    def test_animation_metadata_round_trips_without_invalidating_spoken_cues(self):
        for effect in ('scatter','cascade','glide','fade','none'):
            changed=copy.deepcopy(DEFAULT_DECK);changed[0]['transition']=effect
            self.assertEqual(validate_deck(changed)[0]['transition'],effect)
            self.assertEqual(deck_key(changed),deck_key(DEFAULT_DECK))
        for effect in ('unknown',None,['scatter'],True):
            with self.subTest(effect=effect):
                with self.assertRaises(ValueError):validate_deck([dict(DEFAULT_DECK[0],transition=effect)])
