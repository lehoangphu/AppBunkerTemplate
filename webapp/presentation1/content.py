"""Authored visual states for the owner's Azure-credit talk. Parts share a slide group."""

SOURCES = [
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
        ("The prompt playbook","Keep the architecture in view.\nBring the provisioning prompts alongside it.",
         "I use a standard flow of prompts to get this going. Here's what I ask the agent to do to set up the infrastructure.","I use a standard flow of prompts"),
    ],topic=2)
    scene("playbook","One prompt at a time.","playbook","The infrastructure playbook",[
        ("01 · A home for the code","Create a new GitHub repo.","First, create a new GitHub repo.","First create a new GitHub repo"),
        ("02 · A place to run it","Small App Service plan → Web App\nConnect the repo. Pick Python or Node.\nConfirm the current price before creating.",
         "Next, create a new WebApp with a new WebApp Server. I always tell it to pick the smallest suitable size, using around ten bucks as a planning example, and to confirm the actual price with me before proceeding. I have it connect that WebApp to the new repo and pick the runtime, like Python or Node. Quick tip: a single server plan can hold multiple WebApp instances.","Next create a new WebApp"),
        ("03 · Somewhere to remember","Small database server\nSeveral databases can share its cost.\nAbout $20 is a planning example, not a quote.",
         "Then, create a database at the smallest suitable size, using about twenty dollars as a planning example and checking the actual price. Another tip: one server can have multiple databases, so you can share that cost.","Then create a database"),
        ("04 · The intelligence layer","Create Microsoft Foundry.\nCheck model and regional availability.",
         "Next, create an Azure AI Foundry resource. I usually consider Central US, but I check availability for the model and subscription before choosing the region.","Next create an Azure AI Foundry"),
        ("05 · Give it a voice","Azure AI Speech\nText-to-Speech + Speech-to-Text",
         "Then, create an Azure AI Speech resource for Text-to-Speech and Speech-to-Text.","Then create an Azure AI Speech resource"),
        ("06 · Optional communication","Azure Communication Services\nAdd communication when the app needs it.",
         "Optionally, create Azure Communication Services, or ACS.","Optionally create Azure Communication Services"),
        ("07 · Connect the services","Endpoints + keys → Web App environment\nServer-side settings. Never on a slide.",
         "Finally, I ask it to take the endpoint secrets and API keys from all those intelligent services and update the environment variables of my new WebApp.","Finally I ask it to take the endpoint secrets"),
    ],topic=2)
    scene("subapps","One platform. Many little apps.","folders","Build the shared foundation",[
        ("Keep each app independent","One runtime. Shared services.\nA separate folder for every sub-app.",
         "Once the infrastructure is provisioned, I jump into the Copilot chat inside my new repo. I prompt it to create a new web app compatible with my runtime instance. I specifically instruct it that this web app will function as a collection of many sub-apps, and that each sub-app needs to live in a different folder and work independently from the others.","Once the infrastructure is provisioned"),
        ("Now the party begins","A useful idea can become the next app.","Once that structure is generated, the party begins!","Once that structure is generated"),
    ],topic=2)
    scene("family","Start with something close to home.","family","The possibilities are endless",[
        ("Little apps. Real learning.","Math · Reading · Music",
         "Let's walk through some of those sub-apps, starting simple. I've built a series of small, focused apps to help my kid learn math, reading, and music.","Let's walk through some of those sub apps"),
        ("Then he becomes the builder","A drone showcase.\nA toy prank-sound app.\nBuilt with my son.",
         "And the best part is that this setup is so accessible, he actually got involved himself. My son used this workflow to build a drone showcase app, and another app that plays toy prank sounds.","And the best part is that this setup"),
    ],topic=3)
    scene("personal","Build the tools you wish existed.","personal","From simple to complex",[
        ("Stock Simulator","Simulate. Backtest. Track.\nHistorical market data, explored with code.",
         "From there, I moved on to more complicated tools for myself. I built a Stock Simulator web app, a tool I use to simulate, backtest, and track S&P 500 market-cap-weighted trading algorithms using real historical data.","From there I moved on"),
        ("Book Reader","Text ↔ Conversation\nNative audio in. Native audio out.",
         "After that, I built a Book Reader app, which is a great showcase of using a voice model with native audio input and output to seamlessly interact with text.","After that I built a Book Reader app"),
    ],topic=3)
    scene("builder","Let anyone become a builder.","builder","The Master Builder",[
        ("Open the window wider","The same app-building capability.\nFor people who aren't developers.",
         "But I wanted to take it a step further. I wanted to create a platform that shares this exact app-building capability with other people, even if they aren't developers.","But I wanted to take it a step further"),
        ("Say it. Shape it. Ship it.","Voice → An idea → A working web app",
         "So, I built what I call the Master Builder app. It's essentially an application that opens up a window for anyone to just use their voice to vibe code a completely intelligent web app into existence from scratch.","So I built what I call"),
    ],topic=3)
    scene("next","The architecture is open-ended.","horizon","What next?",[
        ("Beyond web apps","The Master Builder is a beginning, not a boundary.",
         "So, what's next? The Master Builder is just the beginning. This architecture is entirely open-ended. People can use this combination of an economical, capable model, an agent harness, and natural language cloud provisioning to build things far beyond just web apps.","So what's next"),
        ("A bigger canvas","Agent pipelines · Workflow integrations\nNew ways to interact with computers",
         "We're talking about autonomous agent pipelines, deep integrations into daily workflows, and entirely new ways of interacting with computers. The possibilities are endless.","We're talking about autonomous agent pipelines"),
    ],topic=3)
    scene("closing","Spend the credit on possibility.","closing","Make it personal",[
        ("Less setup. More impact.","Family fun. Better tools.\nNew builders. Real everyday value.",
         "To wrap up, that $150 credit goes incredibly far when paired with the right orchestration tools. By offloading the heavy lifting of infrastructure setup to an agent harness and the Azure CLI, you can spend your time building things that actually impact your life, whether that's fun prank sound apps with your kids, backtesting your stock strategies, or building platforms that democratize coding for everyone.","To wrap up that credit goes incredibly far"),
        ("Your first useful idea starts here.","Claim your credit.\nPick one friction point.\nDeploy your first model.",
         "The barrier to entry has never been lower. Claim your credit, pick a friction point in your own routine, and deploy your first model today.","The barrier to entry has never been lower"),
    ],topic=3)
    return deck, {"foundry": legacy_model_slides, "harness-intro": legacy_harness_slides, "terminal": legacy_cli_slides}

TALK_DECK, LEGACY_SLIDE_ROWS = build_deck()
