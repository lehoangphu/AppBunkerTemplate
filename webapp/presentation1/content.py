"""Authored visual states for the owner's Azure-credit talk. Parts share a slide group."""

SOURCES = [
    {"title": "OpenAI: Work with Codex from anywhere", "url": "https://openai.com/index/work-with-codex-from-anywhere/"},
    {"title": "GPT-Live: voice model and session billing", "url": "https://developers.openai.com/api/docs/models/gpt-live-1"},
    {"title": "GitHub Copilot app: Foundry BYOK and account requirements", "url": "https://docs.github.com/en/copilot/how-tos/github-copilot-app/add-llm-models"},
    {"title": "Azure pricing calculator: confirm region, tier and current charges", "url": "https://azure.microsoft.com/pricing/calculator/"},
]
FACT_NOTES = (
    "Step 1 names the presenter's model choice, not a price quote or availability guarantee. "
    "GPT-Live powers this presentation's voice controls; its voice-session billing is separate. "
    "Hosting/database amounts are rough planning examples; confirm actual prices and regional model availability. "
    "GitHub sign-in is required for the Copilot app; a Copilot plan is not required when using BYOK."
)

def build_deck():
    deck=[]
    def scene(group,title,visual,section,parts,*,topic=None):
        if topic is not None:
            section = f"Part {topic}: {section}"
        for part,(label,body,script,cue) in enumerate(parts):
            slide = dict(title=title,body=body,script=script,cue=cue,group=group,
                         visual=visual,section=section,part=part,parts=len(parts),label=label)
            if topic is not None:
                slide["topic"] = topic
            deck.append(slide)
    scene("opening","What can $150 build?","credit","THE AZURE CREDIT EXPERIMENT",[
        ("A small credit. Real possibilities.","$150\nOne credit. A lot of useful ideas.",
         "Hi everyone. Like a lot of you, I have a $150 Azure credit. Today I want to show you exactly how I spend mine.","Hi everyone like a lot of you"),
        ("Three topics","The setup: Turn $150 into intelligence\nThe basic architecture of intelligent apps\nThe possibilities are endless",
         "Today's agenda has three topics. First, the basic setup that turns your $150 Azure credit into intelligence. Second, the basic architecture of intelligent apps: how the web app, data, and AI services fit together. Third, what you can build once that foundation is in place. The possibilities are endless.","Today's agenda has three topics"),
    ])
    deck[-1].update(title="Today's agenda", visual="agenda")
    scene("activation","Step 0: Activate $150 Azure Credit","activation","Azure credit activation",[
        ("Visual Studio subscription benefit",
         "Monthly allowance: $150 each billing month, not always from the 1st. No rollover.\n"
         "Spending protection: Limit on by default. Out of credit? Subscription suspended until next period.\n"
         "Paying beyond $150: Add a payment method and remove the limit to pay for extra use. Keep it on to avoid charges.\n"
         "Permitted workloads: Individual development, testing, learning, and experiments. No production, even under $150.",
         "Step zero: activate your Azure credit. The link on this slide takes you to the activation instructions for your Visual Studio benefit. "
         "You get $150 per monthly billing period, which doesn't necessarily start on the first of the month. Unused credit doesn't roll over. "
         "The spending limit is on by default. If you run out of credit, the subscription is suspended for the rest of that period. "
         "You can add a payment method and turn off the limit, but then you pay for extra usage. Keep the limit on if you want to avoid charges. "
         "This benefit is for individual development, testing, learning, and experimentation. Production use, including hosting, is not allowed even if it would cost less than $150.",
         "Step zero activate your Azure credit"),
    ],topic=1)
    scene("setup","Three pieces unlock it.","pipeline","The setup to turn $150 into intelligence",[
        ("Model → Harness → Azure","A model to think.\nA harness to act.\nA subscription to build on.",
         "Let's start with the setup. It really comes down to a few basic steps.","Let's start with the setup"),
    ],topic=1)
    scene("model","Start with a model.","tokens","Step 1 / Microsoft Foundry",[
        ("Choose for the job","Deploy a Foundry coding model.\nMatch capability, compatibility and cost.",
         "Step one: deploy a model. I go into Microsoft Foundry and deploy a suitable coding model. Why? Because choosing an economical model can make a small credit go a long way. The exact model and its current rates should be checked before deployment.","Step one deploy a model"),
        ("The small-request effect","ILLUSTRATIVE TOKEN MATH\n3,000 in + 1,000 out → $0.0008\n$150 → about 187,500 requests",
         "For an illustrative example, assume ten cents per million input tokens and fifty cents per million output tokens. A typical request, about three thousand tokens in and a thousand out, would cost less than a tenth of a cent. At those assumed rates, $150 covers roughly 187,000 of those requests. That excludes other Azure services. The credit goes a long way.","For an illustrative example assume"),
    ],topic=1)
    # Keep the old Step 1 rows only for matching untouched pre-Step 0 decks.
    legacy_model_slides = deck[-2:]
    deck[-2:] = [dict(
        legacy_model_slides[0],
        title="Allocate your first Azure Foundry",
        visual="foundry",
        parts=1,
        label="My deployment choice",
        body="My cost-performance pick: gpt-6-luna.\nMy region: Central US (centralus).",
        script="Step one: allocate your first Azure Foundry resource. For my workload, gpt-6-luna is my pick for cost-performance, and I use Central US. "
               "The screenshot is an earlier gpt-5.6-luna deployment. Check current availability and pricing before you deploy.",
        cue="Step one allocate your first Azure Foundry",
    )]
    scene("harness","An endpoint becomes an agent.","harness","Step 2 / The agent harness",[
        ("Give the model hands","Read files. Call tools. Write code.",
         "Step two: hook that model up to an agent harness. On its own, the model is just an endpoint. The harness is what lets it do real work: read files, call tools, write code. I use the GitHub Copilot app, because it lets you bring your own model provider.","Step two hook that model up"),
        ("Bring your own provider","Settings → Model providers → Add provider\nMicrosoft Foundry → Endpoint + key",
         "You open Settings, go to Model providers, click Add provider, choose Microsoft Foundry, and enter your endpoint and key. After that, your compatible coding model shows up in the model picker right next to the built-in models.","You open Settings go to Model providers"),
        ("Your provider. Your choice.","GitHub sign-in required.\nNo Copilot plan required for BYOK.",
         "And here's a bonus: you don't even need a Copilot plan to use the app with your own provider. You still sign in with a GitHub account.","And here's a bonus"),
    ],topic=1)
    legacy_harness_slides = deck[-3:]
    deck[-3:] = [dict(
        legacy_harness_slides[0],
        visual="harness-intro",
        parts=1,
        body="Github Copilot App has great support for private LLM endpoints, better than  Codex and Claude",
        script="Step two: hook that model up to an agent harness. The harness lets the model read files, call tools, and write code. "
               "For my private LLM endpoints, I've had better support with the GitHub Copilot app than with Codex or Claude. "
               "This screenshot shows my Microsoft Foundry model configured under Model providers.",
    )]
    scene("cli","Connect the agent to Azure.","terminal","Step 3 / Natural language cloud",[
        ("Let the agent guide setup","Install Azure CLI\naz login\nSelect the credited subscription",
         "Step three: connect your agent to your Azure subscription. And the nice part is, you don't have to do this by hand. Just ask the agent to walk you through setting up the Azure CLI. It'll help you install it, sign in with az login, and point it at the subscription that holds your credit.","Step three connect your agent"),
        ("Ask for the building blocks","AI Search · Azure OpenAI · Web apps\nPlain language → reviewed cloud changes",
         "Once that's connected, everything opens up. From that point on, you can use plain natural language to control Azure. Need an Azure AI Search service, an Azure OpenAI instance, or an ASP.NET Core web app backend? Just ask, and the agent sets up the components for you, all running on your $150 credit.","Once that's connected everything opens up"),
    ],topic=1)
    legacy_cli_slides = deck[-2:]
    deck[-2:] = [dict(legacy_cli_slides[0], parts=1)]
    scene("bridge","Now make it useful.","bridge","From setup to everyday life",[
        ("The engine is ready","Model + Harness + Azure\nNow build something that matters to you.",
         "So that's the setup: a model, a harness, and a connection to Azure. Now let's look at what I actually build with it.","So that's the setup"),
    ],topic=1)
    scene("foundation","Lay the foundation once.","architecture","The basic architecture of intelligent apps",[
        ("An intelligent web app","Provision the environment.\nGenerate the boilerplate.\nRemove the blank-page friction.",
         "Before you can build the final product, you have to lay the foundation for an intelligent web app. By using the setup we just walked through, I can have my agent provision the environment and write the boilerplate code in minutes. It completely removes the friction of starting a new project.","Before you can build the final product"),
    ],topic=2)
    scene("playbook","One prompt at a time.","playbook","The infrastructure playbook",[
        ("Ready for a prompt","","Start with an empty terminal. We build this one prompt at a time.","Start with an empty terminal"),
        ("GitHub","Set up a new github repo","Set up a new github repo","Set up a new github repo"),
        ("WebApp","Create a new webapp using Python runtime and connect to that github repo","Create a new webapp using Python runtime and connect to that github repo","Create a new webapp using Python runtime and connect to that github repo"),
        ("Database","Create a new database, setup the Webapp's environement to store the connection to the database","Create a new database, setup the Webapp's environement to store the connection to the database","Create a new database"),
        ("Foundry","Store the info about the LLMs in the Foundry for me in the Webapp's environment and tell the repo's guideline about it","Store the info about the LLMs in the Foundry for me in the Webapp's environment and tell the repo's guideline about it","Store the info about the LLMs in the Foundry for me in the Webapp's environment and tell the repo's guideline about it"),
        ("Azure Speech + ACS","Allocate the Azure Speech and ACS, store their keys in Webapp's environement and update the repo about those services","Allocate the Azure Speech and ACS, store their keys in Webapp's environement and update the repo about those services","Allocate the Azure Speech and ACS"),
    ],topic=2)
    app_store_prompt = (
        "I want to build a web app as a portfolio of smaller apps. Each app should have its own "
        "folder and use tables prefixed with the app name in the shared database so the tables "
        "don't get mixed up. Document the available intelligent services in the repo's AGENTS.md, "
        "including LLMs from Microsoft Foundry, Azure Speech, and Azure Communication Services "
        "(ACS), so each app can use those capabilities to build its experience."
    )
    scene("app-store", "How I use a single WebApp to build my own Collection of Apps", "playbook", "The app store prompt", [
        ("A portfolio of smaller apps", app_store_prompt,
         "Here's how I build an app store as a web app. " + app_store_prompt,
         "Here's how I build an app store"),
    ], topic=2)
    cost_prompt = "The web apps cost $12 per month.\nThe database costs $20 per month.\nTotal monthly cost is less than $50."
    scene("cost-control", "Cost Control", "playbook", "The infrastructure playbook", [
        ("Monthly costs", cost_prompt, "Now let's look at cost control. " + cost_prompt, "Now let's look at cost control"),
    ], topic=2)
    scene("subapps","One App Bunker. Many little apps.","folders","Build the shared foundation",[
        ("Keep each app independent","One runtime. Shared services.\nA separate folder for every sub-app.",
         "Once the infrastructure is provisioned, I jump into the Copilot chat inside my new repo. I prompt it to create a new web app compatible with my runtime instance. I specifically instruct it that this web app will function as a collection of many sub-apps, and that each sub-app needs to live in a different folder and work independently from the others.","Once the infrastructure is provisioned"),
    ],topic=2)
    scene("more-app-demos","One App Bunker. Many little apps.","folders","Build the shared foundation",[
        ("More live apps","Story Maker, Book Reader, Stock Simulator, and Second Brain.","Once that structure is generated, the party begins!","Once that structure is generated"),
    ],topic=2)
    scene("remote-build", "From idea to action, by voice, anywhere.", "roadmap", "The possibilities are endless", [
        ("Steer from your phone",
         "Say it. Start it.|Speak the idea and start the build right away.\nBuild in the background|The agent keeps working while you go about your day.\nTest it on your phone|For a small change, try the first version a few minutes later.",
         "The fastest way I’ve found to turn an idea into an app is to say it out loud while it’s fresh. I can tell the agent from my phone: ‘Build me a voice inbox. Give me one button to record a thought and a list to find it later.’ The agent starts on my connected computer and works in the background while I get on with my day. A few minutes later, if the preview is ready, I can try it right on my phone. If Record is hard to reach, I say, ‘Move it to the bottom and make it bigger.’ That’s why I prefer voice: the idea becomes work immediately, and I can steer the next change from wherever I am.",
         "The fastest way I’ve found to turn an idea into an app"),
    ], topic=3)
    scene("master-builder-story", "Codex Mobile vs. Master Builder", "video-comparison", "The possibilities are endless", [
        ("", "", "Before I had this Codex mobile experience, I built Master Builder. I wanted to describe an app from my phone and have a separate computer carry out the build.", "Before I had this Codex mobile experience"),
    ], topic=3)
    native_builds_index = len(deck)
    scene("native-builds", "Beyond the web app.", "native-gallery", "The possibilities are endless", [
        ("Native mobile apps", "", "I also took this beyond web apps. Here are four examples from the iPhone.", "I also took this beyond web apps"),
        ("TestFlight", "", "First, here's how I test my native apps on the iPhone with TestFlight.", "First here's how I test"),
        ("AppBunker app switcher", "", "Next, the AppBunker switcher lets me open my apps from one place.", "Next the AppBunker switcher"),
        ("AppBunker device settings", "", "AppBunker settings bring device access and app permissions together.", "AppBunker settings bring device access"),
        ("Phu Keyboard", "", "Finally, Phu Keyboard brings voice input into other apps on the iPhone.", "Finally Phu Keyboard brings voice input"),
    ], topic=3)
    for slide in deck[-4:]:
        slide["transition"] = "none"
    scene("builder","Let anyone become a builder.","builder","The Master Builder",[
        ("Share the workflow","Give more people a way to build.",
         "I wanted to share this way of building with people who don't write code. That brings us back to Master Builder.","I wanted to share this way of building"),
    ],topic=3)
    deck.insert(native_builds_index, deck.pop())
    scene("ending", "The possibilities are endless", "closing", "The possibilities are endless", [
        ("", "", "The possibilities are endless.", "The possibilities are endless"),
    ], topic=3)
    return deck, {"foundry": legacy_model_slides, "harness-intro": legacy_harness_slides, "terminal": legacy_cli_slides}

TALK_DECK, LEGACY_SLIDE_ROWS = build_deck()
