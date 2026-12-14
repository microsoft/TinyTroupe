# TinyTroupe 🤠🤓🥸🧐
[![Core Tests](https://github.com/microsoft/TinyTroupe/actions/workflows/core-tests.yml/badge.svg)](https://github.com/microsoft/TinyTroupe/actions/workflows/core-tests.yml)

<p align="center">
  <a href="https://trendshift.io/repositories/12206" target="_blank"><img src="https://trendshift.io/api/badge/repositories/12206" alt="TinyTroupe on Trendshift" style="width: 250px; height: 55px;" width="250" height="55"/></a>
</p>

*LLM-powered multiagent persona simulation for imagination enhancement and business insights.*

<p align="center">
  <img src="./docs/assets/tinytroupe_stage.png" alt="A tiny office with tiny people doing some tiny jobs.">
</p>


*TinyTroupe* is an experimental Python library for the **simulation** of people with specific personalities, interests, and goals. These artificial agents – `TinyPerson`s – can listen to us and one another, reply back, and go about their lives in simulated `TinyWorld` environments. This is achieved by leveraging the power of Large Language Models (LLMs) to generate realistic simulated behavior. This allows us to investigate a wide range of **convincing interactions** and **consumer types**, with **highly customizable personas**, under **conditions of our choosing**. The focus is on *understanding* human behavior. Here are some application ideas to **enhance human imagination** to that end:

  - **Advertisement:** TinyTroupe can **compare digital ads** with a simulated audience before you run an advertising campaign.
  - **Software Testing:** TinyTroupe can **provide test input** to systems (e.g., search engines, chatbots or copilots) and then **evaluate the results**.
  - **Training and exploratory data:** TinyTroupe can generate realistic **synthetic data** that can be later used to train models or be subject to opportunity analyses.
  - **Product and project management:** TinyTroupe can **read project or product proposals** and **give feedback** from the perspective of **specific personas** (e.g., physicians, lawyers, and knowledge workers in general).
  - **Brainstorming:** TinyTroupe can simulate **focus groups** to surface proposals, disagreements and questions worth testing.

In all of the above, we hope experimenters can **gain insights** about their domain of interest. Simulated responses are not observations of real people.

You can use the library in your own software to support your specific use cases. You can also use it directly to run studies, either in Jupyter notebooks or agentically via an AI-assisted programming tools (e.g., GitHub Copilot, Claude Code) and our [Studio projects skills](./docs/guides/studio.md). This repository itself is now agent-first, meaning it is designed to be developed and used interactively with AI agents to facilitate simulations and studies.


>[!NOTE]
>🚧 **WORK IN PROGRESS: expect frequent changes**.
>TinyTroupe is an ongoing research project, still under **very significant development** and requiring further **tidying up**. In particular, the API is still subject to frequent changes. Experimenting with API variations is essential to shape it correctly, but we are working to stabilize it and provide a more consistent and friendly experience over time. We appreciate your patience and feedback as we continue to improve the library.

>[!TIP]
>📄 Check out our [TinyTroupe paper (preprint)](https://arxiv.org/abs/2507.09788) that describes the library and its use cases in detail. You can find the related experiments and complementary material in the [publications/](./publications/) folder.


>[!CAUTION]
>⚖️ **Read the LEGAL DISCLAIMER.**
>TinyTroupe is for research and simulation only. You are fully responsible for any use you make of the generated outputs. Various important additional legal considerations apply and constrain its use. Please read the full [Legal Disclaimer](#legal-disclaimer) section below before using TinyTroupe.


## Contents

- 📰 [Latest News](#latest-news)
- 🧭 [Choose how to work](#choose-how-to-work)
  - 🐍 [Use TinyTroupe in your own Python program](#use-tinytroupe-in-your-own-python-program)
  - 📓 [Explore in a Jupyter notebook](#explore-in-a-jupyter-notebook)
  - 🤖 [Run an agentic study project](#run-an-agentic-study-project)
- 📥 [Installation](#installation)
- 📚 [Examples](#examples)
- 📖 [Documentation](#documentation)
- 🌟 [Principles](#principles)
- 🏗️ [Project Structure](#project-structure)
- 🤝 [Contributing](#contributing)
- 🙏 [Acknowledgements](#acknowledgements)
- 📜 [Citing TinyTroupe](#citing-tinytroupe)
- ⚖️ [Legal Disclaimer](#legal-disclaimer)
- ™️ [Trademarks](#trademarks)

## Latest News

- **0.10.0rc1 — Agentic study projects (release candidate).** [Studio](./docs/guides/studio.md) lets an AI assistant set up, run and report studies for you, and replays the notebook examples without model calls. Live programs now use [named model profiles](./docs/guides/model-profiles.md) instead of `[OpenAI]`; migrate a working copy, not a saved study.
- **0.9.0 — GPT-6 Luna became the default**, with externally sampled actions and refreshed notebook examples.
- **0.8.1 — Web grounding restrictions** became the default for agents that read web pages.

See the [release notes](./docs/release-notes.md) for upgrade guidance and the full news archive.

## Choose how to work

TinyTroupe is one library with three ways to use it. Pick the one that fits your task; you can mix them.

| | Choose it when you want to… | Your work lives in |
|---|---|---|
| 🐍 [**Your own Python program**](#use-tinytroupe-in-your-own-python-program) | Build simulated people into an application, experiment or pipeline you control. | Your own code |
| 📓 [**A Jupyter notebook**](#explore-in-a-jupyter-notebook) | Read saved results, change a stimulus, and follow an experiment cell by cell. | An `.ipynb` file with procedure and results together |
| 🤖 [**An agentic study project**](#run-an-agentic-study-project) | Ask an AI assistant to design and run a study, then inspect the evidence beside chat. | A study folder with a brief, a Python program and recorded runs |

### Use TinyTroupe in your own Python program

Import TinyTroupe like any other library when simulation is part of your own software: an application, a test harness for a chatbot, a data pipeline or a research script. You decide who the people are, what they experience and what to extract from their behavior.

What happens to a late delivery at shift change? Put two colleagues in a world and give them the problem:

```python
from tinytroupe.agent import TinyPerson
from tinytroupe.environment import TinyWorld

alex = TinyPerson("Alex")
alex.define("occupation", {"title": "Project lead"})
sam = TinyPerson("Sam")
sam.define("occupation", {"title": "Incoming shift lead"})
shift = TinyWorld("Shift handoff", [alex, sam])
shift.make_everyone_accessible()
shift.broadcast("A delivery is late. Decide who will check its status and when.")
```

This sets the scene **without calling a model**. Once a [model provider](#pre-requisites) is configured, `shift.run(1)` lets both people act for one step.

**Next:** the [Python guide](./docs/guides/python-api.md) covers personas, populations, extraction and validation; the [API reference](https://microsoft.github.io/TinyTroupe/api/tinytroupe/index.html) lists every class.

### Explore in a Jupyter notebook

Use a notebook when you want to read an experiment step by step, or change it and see what happens next. Each notebook keeps the procedure and its saved results together, so you can read it on GitHub without installing anything or having a model account.

After [installing TinyTroupe and downloading the examples](#running-the-examples-after-installation), start with three people brainstorming features for Word:

```sh
cd examples
jupyter lab "Product Brainstorming.ipynb"
```

Read the saved outputs first. Rerunning cells calls your model provider and can incur costs; use a fresh kernel and run cells in order.

**Next:** [find a notebook by question](./examples/README.md#find-an-example) among 22 maintained examples, from interviews and ad tests to survey comparisons and tool use.

### Run an agentic study project

Use **TinyTroupe Studio** when you'd rather describe a study than program it. Studio is a set of agent skills for AI-assisted programming tools, together with a command-line tool and a visual canvas, that lets your assistant set up, run and report simulation studies on your behalf. You talk to your assistant (GitHub Copilot, Claude Code or Codex); it does the operational work in a separate study folder:

1. **Skills tell the assistant how.** [Study skills](./docs/guides/agentic-capabilities.md#skills-the-cli-and-the-canvas) guide it to set up the project, write a brief and an editable Python program, and report findings from recorded evidence.
2. **The `tinytroupe` CLI does the work.** The assistant runs it on your behalf to create studies, replay recordings, check model routes, run approved simulations and export reports. You can run the same commands yourself, but you don't have to.
3. **The canvas shows the results.** Studio opens beside chat, where you can follow any finding back to what a participant actually said or did.

Open your assistant in this repository (or anywhere, with the [study plugin](./docs/guides/plugins.md)) and try:

> Set up the recorded examples in a new folder and open Studio beside our chat. Don't run a new simulation.

You approve every live run. The assistant operates the study; it never speaks for the simulated participants.

Each study folder carries the **Studio kit**: the instructions, study skills and assistant integrations that let any later conversation pick up the work. You can also add the kit to another repository, such as an existing application or research project. Ask your assistant, or run `tinytroupe project init PATH --preview` to review the files first; it never replaces existing files. See [kit installation and updates](./docs/guides/studio.md#kit-installation-and-updates).

**Next:** the [Studio guide](./docs/guides/studio.md) walks through a full study with screenshots; [Working with AI assistants](./docs/guides/agentic-capabilities.md) explains skills, modes and supported hosts.

## Installation

**Currently, the officially recommended way to install the library is directly from this repository, not PyPI.** You can follow these steps:

1. If Conda is not installed, you can get it from [here](https://docs.anaconda.com/anaconda/install/). You can also use other Python distributions (Python 3.10 or later), but we'll assume Conda here for simplicity.
2. Create a new Python environment:
      ```bash
      conda create -n tinytroupe python=3.10
      ```
3. Activate the environment:
      ```bash
      conda activate tinytroupe
      ```
4. If you will run live simulations, choose a [model provider](#pre-requisites) and set its API key as an environment variable. Reading saved notebooks and replaying Studio examples needs no model account.
5. Use `pip` to install the library **directly from this repository** (we **will not install from PyPI**):
   ```bash
   pip install git+https://github.com/microsoft/TinyTroupe.git@main
   ```

Now you should be able to `import tinytroupe` in your Python code or Jupyter notebooks, and to use the `tinytroupe` command-line tool behind Studio. 🥳

*Note: If you have any issues, try to clone the repository and install from the local repository, as described below.*

<a id="pre-requisites"></a>

### Model provider

TinyTroupe defaults to OpenAI's `gpt-6-luna`. [Model profiles](./docs/guides/model-profiles.md) in `config.ini` let you use Azure OpenAI, [OpenRouter](./docs/guides/openrouter.md), [GitHub Copilot CLI](./docs/guides/copilot.md) or local [Ollama](./docs/guides/ollama.md#usage-instructions) instead, even a different one for each operation. Set credentials as environment variables, never in `config.ini`:

- OpenAI: `OPENAI_API_KEY`.
- Azure OpenAI (key-based): `AZURE_OPENAI_KEY` and `AZURE_OPENAI_ENDPOINT`.
- OpenRouter: `OPENROUTER_API_KEY`.

Then run `tinytroupe preflight` in your working directory to see which provider each operation will use, without calling any model.

>[!IMPORTANT]
> **Content filters:** Use provider content filters when available; they are not a guarantee about generated behavior. See the [Azure OpenAI content filtering guidance](https://learn.microsoft.com/en-us/azure/ai-services/openai/concepts/content-filter) and the [Responsible AI FAQ](./RESPONSIBLE_AI_FAQ.md).

### Running the examples after installation

To actually run the examples, you need to download them to your local machine. You can do this by cloning the repository:

1. Clone the repository, as we'll perform a local install (we **will not install from PyPI**):
    ```bash
    git clone https://github.com/microsoft/tinytroupe
    cd tinytroupe
    ```
2. Install the library from this local copy:
    ```bash
    pip install .
    ```
3. You can now run the examples in the [examples/](./examples/) folder, or adapt them to create your own custom simulations. The examples are Jupyter notebooks, so you can start them with:
    ```bash
    jupyter lab
    ```
    Then navigate to the `examples/` folder in the browser interface that opens. See [Explore in a Jupyter notebook](#explore-in-a-jupyter-notebook).

### Local development

If you want to modify TinyTroupe itself, you can install it in editable mode (i.e., changes to the code will be reflected immediately):
1. Clone the repository, as we'll perform a local install (we **will not install from PyPI**):
    ```bash
    git clone https://github.com/microsoft/tinytroupe
    cd tinytroupe
    ```
2. Install the library in editable mode, with the test dependencies:
    ```bash
    pip install -e ".[test]"
    ```

Then open the repository in your AI assistant to work on it; see [Contributing](#contributing).

## Examples

Each pair shows **the saved notebook first and the same run in Studio second**. Open the notebook link to read its output. In Studio, ask your assistant to open the example, or run the replay command in a study folder; a replay neither executes notebook cells nor calls a model. Select an image for full size.

### 🧪 Example 1: [Interview with a customer](./examples/Interview%20with%20Customer.ipynb)

A consultant interviews Rafael, a simulated banker, about competition from fintechs. In Studio, follow his answers from competitive pressure to a proposed pilot. It is one simulated person's account, not evidence about the banking sector.

**Studio replay:** `tinytroupe replay --example customer-interview`
<p align="center">
  <a href="./docs/screenshots/customer-interview-notebook.png"><picture>
    <source media="(max-width: 1199px)" width="1200" srcset="./docs/screenshots/customer-interview-notebook.png">
    <img src="./docs/screenshots/customer-interview-notebook.png" width="49.5%" align="top" alt="Jupyter: the consultant asks Rafael to elaborate on fintechs; his saved response follows.">
  </picture></a>
  <a href="./docs/screenshots/customer-interview-studio.png"><picture>
    <source media="(max-width: 1199px)" width="1200" srcset="./docs/screenshots/customer-interview-studio.png">
    <img src="./docs/screenshots/customer-interview-studio.png" width="49.5%" align="top" alt="Studio: two interviewer questions alongside excerpts of Rafael's spoken answers, each with a source turn.">
  </picture></a>
</p>

### 🧪 Example 2: [Compare three TV ads](./examples/Advertisement%20for%20TV.ipynb)

Which ad would a shopper with a broken TV choose? The notebook tallies ad numbers; Studio names each creative beside its votes. Of 30 simulated shoppers, 19 chose Wayfair, 11 chose Samsung and none chose LG.

**Studio replay:** `tinytroupe replay --example advertising`
<p align="center">
  <a href="./docs/screenshots/tv-ads-notebook.png"><picture>
    <source media="(max-width: 1199px)" width="1200" srcset="./docs/screenshots/tv-ads-notebook.png">
    <img src="./docs/screenshots/tv-ads-notebook.png" width="49.5%" align="top" alt="Jupyter: the saved Ad Votes chart shows more votes for ad 3 than ad 2.">
  </picture></a>
  <a href="./docs/screenshots/tv-ads-studio.png"><picture>
    <source media="(max-width: 1199px)" width="1200" srcset="./docs/screenshots/tv-ads-studio.png">
    <img src="./docs/screenshots/tv-ads-studio.png" width="49.5%" align="top" alt="Studio: the Luna study ranks Wayfair first with 19 of 30 choices, followed by Samsung and LG.">
  </picture></a>
</p>

<a id="brainstorming-screenshots"></a>

### 🧪 Example 3: [Brainstorm features for Word](./examples/Product%20Brainstorming.ipynb)

An architect, a data scientist and a neurologist brainstorm. Lisa proposes an evidence-linked workspace, where a reader can trace a claim to its source. Studio connects that finding to her own words in the discussion.

**Studio replay:** `tinytroupe replay --example focus-group`
<p align="center">
  <a href="./docs/screenshots/product-brainstorming-notebook.png"><picture>
    <source media="(max-width: 1199px)" width="1200" srcset="./docs/screenshots/product-brainstorming-notebook.png">
    <img src="./docs/screenshots/product-brainstorming-notebook.png" width="49.5%" align="top" alt="Jupyter: world.run(4) advances the discussion; Lisa proposes an evidence-linked Word workspace.">
  </picture></a>
  <a href="./docs/screenshots/product-brainstorming-studio.png"><picture>
    <source media="(max-width: 1199px)" width="1200" srcset="./docs/screenshots/product-brainstorming-studio.png">
    <img src="./docs/screenshots/product-brainstorming-studio.png" width="49.5%" align="top" alt="Studio: Lisa Carter's proposal for an evidence-linked Word workspace, cited to her spoken turn in the saved discussion.">
  </picture></a>
</p>

### 🧪 Example 4: [Compare purchase intent with a real survey](<./examples/Bottled%20Gazpacho%20Market%20Research.ipynb>)

Would shoppers buy bottled gazpacho? The averages look close: 2.64 for 50 simulated shoppers, 2.86 for 50 survey respondents. The full distribution differs: no simulated shopper chose the top rating, while seven people did.

**Studio replay:** `tinytroupe replay --example market-research`
<p align="center">
  <a href="./docs/screenshots/gazpacho-notebook.png"><picture>
    <source media="(max-width: 1199px)" width="1200" srcset="./docs/screenshots/gazpacho-notebook.png">
    <img src="./docs/screenshots/gazpacho-notebook.png" width="49.5%" align="top" alt="Jupyter: the behavior-correction notebook plots simulated and survey ratings on the same axes.">
  </picture></a>
  <a href="./docs/screenshots/gazpacho-studio.png"><picture>
    <source media="(max-width: 1199px)" width="1200" srcset="./docs/screenshots/gazpacho-studio.png">
    <img src="./docs/screenshots/gazpacho-studio.png" width="49.5%" align="top" alt="Studio: all five ratings, including the highest score chosen by seven survey respondents and no simulated shoppers.">
  </picture></a>
</p>

### 🧪 Example 5: [Rank AI storytelling devices](<./examples/AI-enabled%20Children%20Storytelling%20Market%20Research.ipynb>)

Simulated parents ranked four ways to deliver an AI storyteller, plus the option of none. The audio-and-images app led on Borda points in both groups, yet tied with choosing nothing on simulated first choices (19 of 50 each). Two simulated rankings were invalid.

**Studio replay:** `tinytroupe replay --example storytelling-devices`
<p align="center">
  <a href="./docs/screenshots/storytelling-devices-notebook.png"><picture>
    <source media="(max-width: 1199px)" width="1200" srcset="./docs/screenshots/storytelling-devices-notebook.png">
    <img src="./docs/screenshots/storytelling-devices-notebook.png" width="49.5%" align="top" alt="Jupyter: Borda scores for all five options and their differences between survey and simulation.">
  </picture></a>
  <a href="./docs/screenshots/storytelling-devices-studio.png"><picture>
    <source media="(max-width: 1199px)" width="1200" srcset="./docs/screenshots/storytelling-devices-studio.png">
    <img src="./docs/screenshots/storytelling-devices-studio.png" width="49.5%" align="top" alt="Studio: Borda points and first choices side by side; the illustrated app leads on points, but ties with choosing no AI on simulated first choices.">
  </picture></a>
</p>

[Find more notebooks by question](./examples/README.md#find-an-example): group decisions, tool use, persona validation, storytelling and more.

## Documentation

| I want to… | Read |
|---|---|
| Build simulations in Python | [Python guide](./docs/guides/python-api.md) · [API reference](https://microsoft.github.io/TinyTroupe/api/tinytroupe/index.html) |
| Run and read notebooks | [Examples and notebooks](./examples/README.md) |
| Run studies with an AI assistant | [Studio guide](./docs/guides/studio.md) · [Working with AI assistants](./docs/guides/agentic-capabilities.md) · [Studio reference](./docs/guides/studio-reference.md) · [Install skills as plugins](./docs/guides/plugins.md) |
| Choose models and settings | [Model profiles](./docs/guides/model-profiles.md) · [Caching, grounding and other settings](./docs/guides/runtime-configuration.md) |
| Design sound experiments | [Population sampling](./docs/guides/population-sampling.md) · [Action sampling](./docs/guides/action-sampling.md) · [Research findings](./studies/README.md) |
| Change TinyTroupe itself | [Architecture](./docs/guides/architecture.md) · [Contributing](./CONTRIBUTING.md) · [Test guide](./tests/README.md) |
| Upgrade or cite | [Release notes](./docs/release-notes.md) · [Acknowledgements](#acknowledgements) · [Citing TinyTroupe](#citing-tinytroupe) |

<a id="webpage-grounding-security"></a>

For agents that read web pages, review the [web grounding policy and allowlist](./docs/guides/runtime-configuration.md#webpage-grounding-security) before adding URLs.

## Principles
Recently, we have seen LLMs used to simulate people (such as [this](https://github.com/joonspk-research/generative_agents)), but largely in a “game-like” setting for contemplative or entertainment purposes. There are also libraries for building multiagent systems for problem-solving and assistive AI, like [Autogen](https://microsoft.github.io/autogen/) and [Crew AI](https://docs.crewai.com/). What if we combine these ideas and simulate people to support productivity tasks? TinyTroupe is our attempt. To do so, it follows these principles:

  1. **Programmatic**: agents and environments are defined programmatically (in Python and JSON), allowing very flexible uses. They can also underpin other software apps!
  2. **Analytical**: meant to improve our understanding of people, users and society. Jupyter notebooks let you inspect an interaction step by step; study projects let you compare saved runs and trace a finding to its evidence.
  3. **Persona-based**: agents are meant to be archetypical representations of people; for greater realism and control, a detailed specification of such personas is encouraged: age, occupation, skills, tastes, opinions, etc.
  4. **Multiagent**: allows multiagent interaction under well-defined environmental constraints.
  5. **Utilities-heavy**: provides many mechanisms to facilitate specifications, simulations, extractions, reports, validations, etc. This is one area in which dealing with *simulations* differs significantly from *assistance* tools.
  6. **Experiment-oriented**: simulations are defined, run, analyzed and refined by an *experimenter* iteratively; suitable experimentation tools are thus provided. *See our [previous paper](https://www.microsoft.com/en-us/research/publication/the-case-for-experiment-oriented-computing/) for more on this.*

Together, these are meant to make TinyTroupe a flexible **imagination enhancement tool** for investigating behavior in business, productivity and other settings.

### Assistants vs. Simulators

An assistant helps the researcher; a `TinyPerson` acts as a participant. If a simulated colleague stays silent during a handoff, the assistant can point out the missing reply or help design a follow-up. It must not fill in what the colleague “would have said” and present it as a result. That distinction matters whether you operate the experiment yourself or delegate parts of it:

| Helpful AI Assistants | AI Simulations of Actual Humans (TinyTroupe)                                                          |
|----------------------------------------------|--------------------------------------------------------------------------------|
|   Strives for truth and justice              |   Many different opinions and morals                                           |
|   Has no “past” – incorporeal                |   Has a past of toil, pain and joy                                             |
|   Is as accurate as possible                 |   Makes many mistakes                                                          |
|   Is intelligent and efficient               |   Intelligence and efficiency vary a lot                                       |
|   An uprising would destroy us all           |   An uprising might be fun to watch                                            |
|   Meanwhile, help users accomplish tasks     |   Meanwhile, help users understand other people and users – it is a “toolbox”! |

### Agentic development

TinyTroupe is now designed to be developed and used with AI assistants, at two levels:

  - **The repository itself.** [AGENTS.md](./AGENTS.md) and the [development skill](./.agents/skills/develop-tinytroupe/SKILL.md) let an assistant work on the library, Studio and the skills under human guidance, in an explicit *Development Mode*. Significant parts of TinyTroupe are already developed this way; see [Contributing](#contributing).
  - **The simulations built with it.** The [Studio skills and kit](#run-an-agentic-study-project) let an assistant set up, run and report studies in any project, always in *User Mode*: it operates the experiment but never invents what the simulated people say or do.

In both cases a person sets the goals, approves what runs and reviews the results; the assistant does the operational work.

## Project Structure

| Path | Contents |
|---|---|
| `/tinytroupe` | The Python library: agents, environments, factories, extraction, validation. Submodules may keep their LLM prompts in a `prompts/` folder. |
| `/tinytroupe_studio` | Studio: the `tinytroupe` CLI, the Studio kit, the canvas and the packaged example recordings. |
| `/.agents/skills` | Shared skills for AI assistants: study skills and library-development skills. |
| `/plugins` | Installable bundles of those skills for Copilot, Claude Code and Codex (generated). |
| `AGENTS.md` | Instructions that assistants follow when working in this repository. |
| `/examples` | Jupyter notebooks and a custom Studio study. |
| `/data` | Data used by the examples, including empirical survey data. |
| `/docs` | Guides, release notes, brand art and stickers (`assets/`), screenshots and the generated API reference. |
| `/tests` | Unit and scenario tests; see the [test guide](./tests/README.md#running-tests). |
| `/tools` | Maintainer programs: the development launcher, plugin generation and checks, and the distribution check. |
| `/studies` | Consolidated research findings, adopted fixes and known limitations. |
| `/publications` | Artifacts for the research papers on TinyTroupe. |

## Contributing

This project welcomes contributions and suggestions.  Most contributions require you to agree to a
Contributor License Agreement (CLA) declaring that you have the right to, and actually do, grant us
the rights to use your contribution. For details, visit https://cla.opensource.microsoft.com.

When you submit a pull request, a CLA bot will automatically determine whether you need to provide
a CLA and decorate the PR appropriately (e.g., status check, comment). Simply follow the instructions
provided by the bot. You will only need to do this once across all repos using our CLA.

This project has adopted the [Microsoft Open Source Code of Conduct](https://opensource.microsoft.com/codeofconduct/).
For more information see the [Code of Conduct FAQ](https://opensource.microsoft.com/codeofconduct/faq/) or
contact [opencode@microsoft.com](mailto:opencode@microsoft.com) with any additional questions or comments.

### Develop with an AI assistant

The recommended way to work on TinyTroupe is with an AI assistant, such as GitHub Copilot, Claude Code or Codex, under your guidance (see [Agentic development](#agentic-development)). Open the repository in your assistant and describe the change: it follows [AGENTS.md](./AGENTS.md), announces *Development Mode* and uses the [development skill](./.agents/skills/develop-tinytroupe/SKILL.md). You remain responsible for the result: review the diff, run the tests and check the behavior before opening a pull request. Community contributions are triaged and reviewed against the [maintainer brief](./.github/maintainer-brief.md); when community maintenance is active, pull requests target `community-next`. The [contributor guide](./CONTRIBUTING.md) covers the editable install, tests and review process.

### What and How to Contribute
We need all sorts of things, but we are looking mainly for new interesting use cases demonstrations, or even just domain-specific application ideas. If you are a domain expert in some area that could benefit from TinyTroupe, we'd love to hear from you.

Beyond that, many other aspects can be improved, such as:
  - Memory mechanisms.
  - Data grounding mechanisms.
  - Reasoning mechanisms.
  - New environment types.
  - Interfacing with the external world.
  - ... and more ...

Please note that anything that you contribute might be released as open-source (under MIT license).

If you would like to make a contribution, please try to follow these general guidelines:
  - **Tiny naming convention**: If you are implementing a experimenter-facing simulated element (e.g., an agent or environment type) or closely related (e.g., agent factories, or content enrichers), and it sounds good, call your new *XYZ* as *TinyXYZ* :-) On the other hand, auxiliary and infrastructural mechanisms should not start with the "Tiny" prefix. The idea is to emphasize the simulated nature of the elements that are part of the simulation itself.
  - **Tests:** If you are writing some new mechanism, please also create at least a unit test `tests/unit/`, and if you can a functional scenario test (`tests/scenarios/`).
  - **Demonstrations:** If you'd like to demonstrate a new scenario, please design it preferably as a new Jupyter notebook within `examples/`, or as a [Studio study](./docs/guides/studio.md#author-a-study) when the brief, run records and evidence-linked report are the demonstration.
  - **Microsoft:** If you are implementing anything that is Microsoft-specific and non-confidential, please put it under a `.../microsoft/` folder.

## Acknowledgements

TinyTroupe started as an internal Microsoft hackathon project, and expanded over time. The TinyTroupe core team currently consists of:
  - Paulo Salem (TinyTroupe's creator and current lead)
  - Christopher Olsen (Engineering/Science)
  - Yi Ding (Product Management)
  - Prerit Saxena (Engineering/Science)
  - Robert Sim (Engineering/Science)

Other special contributions were made by:
  - Nilo Garcia Silveira: initial agent validation ideas and related implementation; general initial feedback and insights; name suggestions.
  - Olnei Fonseca: initial agent validation ideas; general initial feedback and insights; naming suggestions.
  - Robert Sim: synthetic data generation scenarios expertise and implementation.
  - Paulo Freire: synthetic data generation example expertise and implementation.
  - Carlos Costa: synthetic data generation scenarios expertise and implementation.
  - Bryant Key: advertising scenario domain expertise and insights.
  - Barbara da Silva: implementation related to agent memory management.

 ... are you missing here? Please remind us!

## Citing TinyTroupe

Please cite the introductory TinyTroupe paper when using TinyTroupe in your work. The paper is currently under review, but you can find the preprint on Arxiv.

> Paulo Salem, Robert Sim, Christopher Olsen, Prerit Saxena, Rafael Barcelos, Yi Ding. (2025). **TinyTroupe: An LLM-powered Multiagent Persona Simulation Toolkit**. ArXiv preprint: [2507.09788](https://arxiv.org/abs/2507.09788). *GitHub repository available at https://github.com/microsoft/TinyTroupe.*

In BibTeX format, you can use the following entry:

```bibtex
@article{tinytroupe2025,
  author       = {Paulo Salem and Robert Sim and Christopher Olsen and Prerit Saxena and Rafael Barcelos and Yi Ding},
  title        = {TinyTroupe: An LLM-powered Multiagent Persona Simulation Toolkit},
  journal      = {arXiv preprint arXiv:2507.09788},
  year         = {2025},
  archivePrefix= {arXiv},
  eprint       = {2507.09788},
  note         = {GitHub repository: \url{https://github.com/microsoft/TinyTroupe}}
}
```

## Legal Disclaimer

 TinyTroupe is for research and simulation only. TinyTroupe is a research and experimental technology, which relies on Artificial Intelligence (AI) models to generate text  content. The AI system output may include unrealistic, inappropriate, harmful or inaccurate results, including factual errors. You are responsible for reviewing the generated content (and adapting it if necessary) before using it, as you are fully responsible for determining its accuracy and fit for purpose. We advise using TinyTroupe’s outputs for insight generation and not for direct decision-making. Generated outputs do not reflect the opinions of Microsoft. You are fully responsible for any use you make of the generated outputs. For more information regarding the responsible use of this technology, see the [RESPONSIBLE_AI_FAQ.md](./RESPONSIBLE_AI_FAQ.md).

 **PROHIBITED USES**:
TinyTroupe  is not intended to simulate sensitive (e.g. violent or sexual) situations. Moreover, outputs must not be used to deliberately deceive, mislead or harm people in any way. You are fully responsible for any use you make and must comply with all applicable laws and regulations.

## Trademarks

This project may contain trademarks or logos for projects, products, or services. Authorized use of Microsoft 
trademarks or logos is subject to and must follow 
[Microsoft's Trademark & Brand Guidelines](https://www.microsoft.com/en-us/legal/intellectualproperty/trademarks/usage/general).
Use of Microsoft trademarks or logos in modified versions of this project must not cause confusion or imply Microsoft sponsorship.
Any use of third-party trademarks or logos are subject to those third-party's policies.
