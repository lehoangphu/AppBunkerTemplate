from dataclasses import dataclass


@dataclass(frozen=True)
class SubApp:
    """A sub-app surfaced on the home page.

    ``short_name`` and ``theme_color`` also feed the app's installable-PWA identity (see
    ``pwa.py``): ``short_name`` is the home-screen label and ``theme_color`` tints the icon and the
    standalone status bar. Both are optional — an app that omits them gets its full ``name`` and the
    platform default colour.

    ``owner`` is the Google account (email) that owns the app. New apps built through MasterBuilder
    inherit the email of whoever filed the task; every app that predates ownership is grandfathered
    to :data:`GRANDFATHER_OWNER`.
    """

    name: str
    description: str
    url: str
    tag: str = ""
    short_name: str = ""
    theme_color: str = ""
    owner: str = ""


# Apps that predate app-ownership are grandfathered to the platform's original owner.
GRANDFATHER_OWNER = "lehoangphu@gmail.com"


SUB_APPS: list[SubApp] = [
    SubApp(
        name="Vy Email System",
        description="Find public founder and CEO leads, then confirm a validated business email.",
        url="/vy_email_system",
        tag="New",
        short_name="Vy Email",
        theme_color="#0f766e",
        owner="vy@doventures.vc",
    ),
    SubApp(
        name="Second Brain",
        description="Private, source-grounded notes and answers for your workspace.",
        url="/secondbrain",
        tag="New",
        short_name="Second Brain",
        theme_color="#315efb",
        owner=GRANDFATHER_OWNER,
    ),
    SubApp(
        name="TranslatorDemo",
        description=(
            "Talk in your language and everyone else hears theirs — face to face on one "
            "device, or in an online meeting room."
        ),
        url="/translatordemo",
        short_name="Translator",
        theme_color="#2b7cd3",
        owner=GRANDFATHER_OWNER,
    ),
    SubApp(
        name="Translator for Vietnamese",
        description=(
            "A Vietnamese-first voice translator powered by the GPT realtime model, with a "
            "Vietnamese ⇄ English interface toggle."
        ),
        url="/vietnamese",
        short_name="Vietnamese",
        theme_color="#da251d",
        owner=GRANDFATHER_OWNER,
    ),
    SubApp(
        name="VoiceAssistant",
        description=(
            "Talk to a hands-free voice assistant powered by the GPT realtime model — it "
            "listens, answers out loud, and remembers your conversation."
        ),
        url="/voiceassistant",
        tag="In development",
        short_name="Voice",
        theme_color="#6b5bd6",
        owner=GRANDFATHER_OWNER,
    ),
    SubApp(
        name="Book Reader",
        description=(
            "Upload a book and listen to it read aloud — then pause any time to talk about it "
            "with an AI that knows exactly how far you have got."
        ),
        url="/bookreader",
        tag="In development",
        short_name="Book Reader",
        theme_color="#3d8f4e",
        owner=GRANDFATHER_OWNER,
    ),
    SubApp(
        name="LegalRally",
        description=(
            "Turn the commute into a time-trial: lock in the ETA, then race a clock that never "
            "moves — where speeding voids the run rather than winning it."
        ),
        url="/legalrally",
        tag="In development",
        short_name="LegalRally",
        theme_color="#1f6feb",
        owner=GRANDFATHER_OWNER,
    ),
    SubApp(
        name="MeetingApp",
        description=(
            "A Teams-style Chat and Calendar behind Google sign-in — find anyone in your "
            "organisation and see your day at a glance."
        ),
        url="/meetingapp",
        tag="In development",
        short_name="MeetingApp",
        theme_color="#5b5fc7",
        owner=GRANDFATHER_OWNER,
    ),
    SubApp(
        name="MasterBuilder",
        description=(
            "A task queue that agent sessions pull work from — add a task and an agent claims it "
            "by removing it, so two agents never do the same job."
        ),
        url="/masterbuilder",
        tag="In development",
        short_name="MasterBuilder",
        theme_color="#0f766e",
        owner=GRANDFATHER_OWNER,
    ),
    SubApp(
        name="Anle",
        description=(
            "A personal media wall — anyone can browse the images, audio and video, while the "
            "owner signs in to upload and rearrange it all."
        ),
        url="/anle",
        tag="In development",
        short_name="Anle",
        theme_color="#7c3aed",
        owner="lequocan2001@gmail.com",
    ),
    SubApp(
        name="Fate Reader",
        description=(
            "Nhập ngày, giờ và giới tính bằng giọng nói hay bàn phím để lập lá số tử vi, xem "
            "luận giải theo từng khía cạnh và đại vận, rồi trò chuyện với AI về lá số."
        ),
        url="/fate_reader",
        tag="In development",
        short_name="Fate Reader",
        theme_color="#b8860b",
        owner="vy@doventures.vc",
    ),
    SubApp(
        name="Meditation Timers",
        description=(
            "Xâu nhiều hẹn giờ lại thành một chuỗi chạy liên tiếp — chỉnh bằng ngón tay, lưu lại "
            "theo mục đích như yoga hay ngồi thiền, rồi mở lại bất cứ lúc nào."
        ),
        url="/timer",
        tag="In development",
        short_name="Meditation Timers",
        theme_color="#0e7490",
        owner="lequocan2001@gmail.com",
    ),
    SubApp(
        name="Memorial",
        description=(
            "Remember someone with their photographs, their story and a place for anyone who "
            "knew them to leave a few words."
        ),
        url="/memorial",
        tag="In development",
        short_name="Memorial",
        theme_color="#8b6fae",
        owner="lehoangphu@gmail.com",
    ),
    SubApp(
        name="Prank Sound",
        description="Pick a sound tile and play a quick prank effect straight from your phone.",
        url="/prank_sound",
        tag="In development",
        short_name="Prank Sound",
        theme_color="#b11f4b",
        owner="patrick.lebao@gmail.com",
    ),
]
