# Original supplied script

Preserved source copy. The delivered deck uses the owner's approved neutral “Foundry coding
model” wording and labels the token calculation illustrative; see `content.py` and the presenter
fact-check notes. This source is not sent as the active narration to GPT-Live.

## Opening

Hi everyone. Like a lot of you, I have a $150 Azure credit. Today I want to show you exactly how I spend mine.

I'll split this into two parts. First, how I set up my subscription so that credit turns into something useful. Second, how I use that setup to build apps that actually help me in my everyday life.

## Part 1: Setup

Let's start with the setup. It really comes down to a few basic steps.

**Step one: deploy a model.** I go into Microsoft Foundry and deploy GPT-Live. Why? Because right now it's the best bang for the buck in Foundry. It costs ten cents per million input tokens and fifty cents per million output tokens. To put that in perspective, a typical request, about three thousand tokens in and a thousand out, costs less than a tenth of a cent. That means $150 covers roughly 187,000 of those requests. The credit goes a long way.

**Step two: hook that model up to an agent harness.** On its own, the model is just an endpoint. The harness is what lets it do real work: read files, call tools, write code. I use the GitHub Copilot app, because it lets you bring your own model provider. You open Settings, go to Model providers, click Add provider, choose Microsoft Foundry, and enter your endpoint and key. After that, GPT-Live shows up in the model picker right next to the built-in models. And here's a bonus: you don't even need a Copilot plan to use the app with your own provider.

**Step three: connect your agent to your Azure subscription.** And the nice part is, you don't have to do this by hand. Just ask the agent to walk you through setting up the Azure CLI. It'll help you install it, sign in with `az login`, and point it at the subscription that holds your credit.

Once that's connected, everything opens up. From that point on, you can use plain natural language to control Azure. Need an Azure AI Search service, an Azure OpenAI instance, or an ASP.NET Core web app backend? Just ask, and the agent sets up the components for you, all running on your $150 credit.

## Transition

So that's the setup: a model, a harness, and a connection to Azure. Now let's look at what I actually build with it.

## Part 2: Building apps for my life

### Laying the Foundation

Before you can build the final product, you have to lay the foundation for an intelligent web app. By using the setup we just walked through, I can have my agent provision the environment and write the boilerplate code in minutes. It completely removes the friction of starting a new project.

*(Visual Note: Keep the Azure architecture visual on screen, but shrink it down to half size to make room for the prompt playbook text)*

I use a standard flow of prompts to get this going. Here’s what I ask the agent to do to set up the infrastructure:

1. First, create a new GitHub repo.
2. Next, create a new WebApp with a new WebApp Server. I always tell it to pick the smallest size—which is around ten bucks—and to confirm the price with me before proceeding. I have it connect that WebApp to the new repo and pick the runtime, like Python or Node. *(Quick tip: a single server can hold multiple WebApp instances.)*
3. Then, create a database at the smallest size, about twenty dollars. *(Another tip: one server can have multiple databases, so you can share that cost.)*
4. Next, create an Azure AI Foundry resource. *(Tip: I usually deploy this in USCentral for maximum availability.)*
5. Then, create an Azure AI Speech resource for Text-to-Speech and Speech-to-Text.
6. Optionally, create Azure Communication Services, or ACS.
7. Finally, I ask it to take the endpoint secrets and API keys from all those intelligent services and update the environment variables of my new WebApp.

Once the infrastructure is provisioned, I jump into the Copilot chat inside my new repo. I prompt it to create a new web app compatible with my runtime instance. I specifically instruct it that this web app will function as a collection of many sub-apps, and that each sub-app needs to live in a different folder and work independently from the others.

Once that structure is generated, the party begins!

### From Simple to Complex

Let's walk through some of those sub-apps, starting simple.

I've built a series of small, focused apps to help my kid learn math, reading, and music. And the best part is that this setup is so accessible, he actually got involved himself. My son used this workflow to build a drone showcase app, and another app that plays toy prank sounds.

From there, I moved on to more complicated tools for myself. I built a Stock Simulator web app—a tool I use to simulate, backtest, and track S&P 500 market-cap-weighted trading algorithms using real historical data. After that, I built a Book Reader app, which is a great showcase of using a voice model with native audio input and output to seamlessly interact with text.

### The Master Builder

But I wanted to take it a step further. I wanted to create a platform that shares this exact app-building capability with other people, even if they aren't developers.

So, I built what I call the "Master Builder" app. It's essentially an application that opens up a window for anyone to just use their voice to "vibe code" a completely intelligent web app into existence from scratch.

### What Next?

So, what's next? The Master Builder is just the beginning. This architecture is entirely open-ended. People can use this combination of a cheap, powerful model, an agent harness, and natural language cloud provisioning to build things far beyond just web apps. We're talking about autonomous agent pipelines, deep integrations into daily workflows, and entirely new ways of interacting with computers. The possibilities are endless.

## Closing

To wrap up, that $150 credit goes incredibly far when paired with the right orchestration tools. By offloading the heavy lifting of infrastructure setup to an agent harness and the Azure CLI, you can spend your time building things that actually impact your life—whether that's fun prank sound apps with your kids, backtesting your stock strategies, or building platforms that democratize coding for everyone.

The barrier to entry has never been lower. Claim your credit, pick a friction point in your own routine, and deploy your first model today.
