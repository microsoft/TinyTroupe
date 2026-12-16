# TinyTroupe 🤠🤓🥸🧐

[![Core Tests](https://github.com/microsoft/TinyTroupe/actions/workflows/core-tests.yml/badge.svg)](https://github.com/microsoft/TinyTroupe/actions/workflows/core-tests.yml)

<p align="center">
  <a href="https://trendshift.io/repositories/12206"><img src="https://trendshift.io/api/badge/repositories/12206" alt="TinyTroupe on Trendshift" width="250" height="55"></a>
</p>

*LLM-powered multiagent persona simulation for imagination enhancement and business insights.*

> [!TIP]
> 📄 **[Read our introductory paper](https://arxiv.org/abs/2507.09788)** · [Cite TinyTroupe](#citing-tinytroupe)
>
> The core ideas and research behind TinyTroupe.

> [!NOTE]
> 🤖 **TinyTroupe is now developed agentically.** We work with AI assistants to build and test the library. You can also [ask an assistant to help you run a study](#run-an-agentic-study-project).

![A tiny office with tiny people doing some tiny jobs.](./docs/assets/tinytroupe_stage.png)

*TinyTroupe* is an experimental Python library for the **simulation** of people with specific personalities, interests, and goals. These artificial agents – `TinyPerson`s – can listen to us and one another, reply back, and go about their lives in simulated `TinyWorld` environments. This is achieved by leveraging the power of Large Language Models (LLMs) to generate realistic simulated behavior. This allows us to investigate a wide range of **convincing interactions** and **consumer types**, with **highly customizable personas**, under **conditions of our choosing**. The focus is on *understanding* human behavior. Here are some application ideas to **enhance human imagination** to that end:

  - **Advertisement:** TinyTroupe can **compare digital ads** with a simulated audience before you run an advertising campaign.
  - **Software Testing:** TinyTroupe can **provide test input** to systems (e.g., search engines, chatbots or copilots) and then **evaluate the results**.
  - **Training and exploratory data:** TinyTroupe can generate realistic **synthetic data** that can be later used to train models or be subject to opportunity analyses.
  - **Product and project management:** TinyTroupe can **read project or product proposals** and **give feedback** from the perspective of **specific personas** (e.g., physicians, lawyers, and knowledge workers in general).
  - **Brainstorming:** TinyTroupe can simulate **focus groups** to surface proposals, disagreements and questions worth testing.

In all of the above, we hope experimenters can **gain insights** about their domain of interest. Simulated responses are not observations of real people.

You can use the library in your own software to support your specific use cases. You can also use it directly to run studies, either in Jupyter notebooks or agentically via an AI-assisted programming tools (e.g., GitHub Copilot, Claude Code) and our [Studio projects skills](./docs/guides/studio.md). This repository itself is now agent-first, meaning it is designed to be developed and used interactively with AI agents to facilitate simulations and studies.

[**🎭 Try Studio**](#explore-a-studio-study) · [🐍 Python](#use-tinytroupe-in-your-own-python-program) · [📓 Notebooks](#explore-in-a-jupyter-notebook) · [📥 Installation](#installation) · [🧪 Examples](#examples) · [📖 Documentation](#documentation) · [📄 Paper](https://arxiv.org/abs/2507.09788)

>[!CAUTION]
>⚖️ **Read the LEGAL DISCLAIMER.**
>TinyTroupe is for research and simulation only. You are fully responsible for any use you make of the generated outputs. Various important additional legal considerations apply and constrain its use. Please read the full [Legal Disclaimer](#legal-disclaimer) section below before using TinyTroupe.

## Latest News

📰 **0.10 · Agentic study projects.** With [TinyTroupe Studio](./docs/guides/studio.md), you can describe an experiment in chat, review the Python program your assistant prepares, and explore the results alongside the conversation. The study lives in a folder you can reopen, inspect and share selectively.

**Upgrading from 0.9?** Live simulations now use [named model profiles](./docs/guides/model-profiles.md) instead of `[OpenAI]`. Migrate a working copy, not a saved study. TinyTroupe is an active research project; see the [release notes](./docs/release-notes.md) for API changes and earlier releases.

## Explore a Studio study

🍅 **Would you buy bottled gazpacho?** We [asked 50 simulated shoppers](./examples/studio/bottled_gazpacho/brief.md) and compared their answers with a separate survey of 50 people. The average ratings looked close: **2.65 versus 2.86** on a five-point scale. Now look at the rightmost bars.

![Studio compares all five ratings. The groups nearly match at 4, but only survey respondents chose 5.](./docs/screenshots/gazpacho-study-ratings.png)

Nearly the same share in each group chose **4** (“very likely”). But **seven survey respondents chose 5** (“certain”), compared with **none** of the 46 simulated shoppers who gave a valid rating. Four technical failures left us without ratings. These are statements of intent, not purchases.

📊 **[Download the Studio report](./examples/studio/bottled_gazpacho/report.html)** and open it in your browser. On GitHub, select **Download raw file**. You can explore this run offline, without installing TinyTroupe or calling a model.

🔎 **What does a 4 sound like?** In **Insights**, select **Andrew Carlisle** to read his full answer.

![Andrew Carlisle rated the soup 4. He liked the convenience but wanted to check the texture and price.](./docs/screenshots/gazpacho-study-andrew.png)

Andrew’s hesitation suggests a follow-up question. It doesn’t tell us why nobody chose 5.

💬 **Try it with your assistant.** Open the folder containing `report.html` in GitHub Copilot, Claude Code or Codex and ask:

> Read the saved gazpacho report. How does the comparison change if we count ratings of 4 or 5 together? Show me the counts. Then use Andrew’s answer to design a follow-up that separates the effects of price and texture. Don’t run it yet.

[🐍 See the study program](./examples/studio/bottled_gazpacho/simulation.py) · [🎭 Start your own Studio project](#run-an-agentic-study-project)

## Choose how to work

| Start with… | When you want to… | What you keep |
|---|---|---|
| [🎭 Studio](#run-an-agentic-study-project) | Describe a study and investigate the results with an assistant. | A brief, an editable program and saved runs |
| [🐍 Python](#use-tinytroupe-in-your-own-python-program) | Build a simulation into your own application or experiment. | A program you control |
| [📓 Jupyter](#explore-in-a-jupyter-notebook) | Read a worked example or change one step at a time. | A notebook with its procedure and outputs |

### Run an agentic study project

📦 Suppose two colleagues are handing over a shift. Only one knows that the pickup desk has moved. Will the other find out in time?

> Set up TinyTroupe’s shift-handoff example in a new study folder. Only Alex knows that pickup has moved to the Cedar desk. Show me how the program tracks who first mentions Cedar aloud. Show me the model routes and expected cost, then wait for my approval.

Your assistant prepares `brief.md` and `simulation.py`. You decide whether to run them. TinyTroupe generates the participants’ behavior and records the results. The assistant can then trace a conclusion to a particular turn, point out a missing reply, or help design the next experiment.

🎭 **The assistant operates the study. It doesn't speak for the participants.** The program checks each person's first public mention of *Cedar*. A mention doesn't prove that Sam understood the change or collected the parcel.

See the [worked handoff study](./examples/studio/shift_handoff/) and [how the skills and canvas work](./docs/guides/agentic-capabilities.md).

### Use TinyTroupe in your own Python program

🍅 **What if you changed the label on the bottle?** [Shelf Test](./examples/apps/shelf_test/) is a small Python market research app. It uses the earlier notebook’s 50 saved ratings, not the new Studio run. Try changing *Lunch on the go* to *A taste of Spain*, or raising the price from $3.50 to $5.00.

![Shelf Test shows saved purchase-intent ratings beside a new label and price selector.](./docs/screenshots/shelf-test.png)

The chart on the left always shows the original study. The controls on the right change the question **one new simulated shopper** will hear. You can try every option and review the question without making a model call.

💬 **Ask your assistant:**

> Open the Shelf Test example for me. Show me how the purchase-intent comparison changes if I count only people who chose 5. Then prepare an interview about the $5 bottle. Stop before running it.

The [app](./examples/apps/shelf_test/app.py) turns your choices into a question. After approval, it delegates the interview to TinyTroupe. Here's the entire function that connects the two:

```python
def interview(question, limits):
    """Ask one fresh TinyTroupe persona and return only what she said aloud."""
    from tinytroupe.clients import model_limits
    from tinytroupe.events import capture_events, is_speech
    from tinytroupe.examples import create_lisa_the_data_scientist

    with model_limits(**limits):
        shopper = create_lisa_the_data_scientist()
        with capture_events(shopper) as events:
            shopper.listen_and_act(question, communication_display=False)
    return [event["text"] for event in events if is_speech(event)]
```

`capture_events` and `is_speech` come from `tinytroupe.events`. They let the app display Lisa’s spoken replies without mistaking the interviewer’s question or her private thoughts for an answer. A single reply might suggest a better question for your next study. It cannot establish how a price change affects sales.

[Explore the Python guide](./docs/guides/python-api.md) for personas, populations, multiagent interactions and analysis.

### Explore in a Jupyter notebook

> [!TIP]
> 🌙 Currently, simulation outputs are better visualized against dark backgrounds, so we recommend using a **dark theme** in your Jupyter notebook client.

🍅 **Prefer to work cell by cell?** The [gazpacho notebook](./examples/notebooks/Bottled%20Gazpacho%20Market%20Research.ipynb) walks through an earlier simulation, rating extraction and survey comparison. The Studio study above generated new shoppers and new answers. Both use the same human survey for comparison.

For a different example, open [Product Brainstorming](./examples/notebooks/Product%20Brainstorming.ipynb) to see an architect, a data scientist and a neurologist discuss features for Word. Look for Lisa's proposal to connect claims to their sources, then see what the others do with it.

💬 **Ask your assistant:**

> Open the saved Product Brainstorming notebook from Microsoft’s TinyTroupe repository. Find Lisa’s proposal and show me a later response to it. Don’t rerun any cells.

💡 **Read the saved outputs first.** Running cells again can incur costs. To experiment, use a fresh kernel and run the cells in order.

## Installation

📥 **Install directly from GitHub.** You need Git and Python 3.10 or later, but you don’t need to clone the repository. Ask your assistant:

> Create a fresh Python environment and install TinyTroupe from Microsoft’s GitHub repository using the command below. Check the installed version and set up a separate study folder. Don’t start a simulation.

```sh
pip install git+https://github.com/microsoft/TinyTroupe.git@main
```

This installs the version on `main`, not the package from PyPI. **Docker is not required** for local use. You can also use the Python library directly without an assistant.

For Studio, ask your assistant to check that TinyTroupe **0.10 or later** is installed and set up the [study kit](./docs/guides/studio.md#kit-installation-and-updates) in your chosen folder. The kit gives future conversations the instructions they need to pick up the study.

🧩 **Already using your own build?** You can [install just the study skills](./docs/guides/plugins.md#install-from-github) in GitHub Copilot CLI, Claude Code or Codex CLI. Ask your assistant to add `microsoft/TinyTroupe` as a plugin marketplace and install `tinytroupe-study@tinytroupe`. This is optional and leaves your Python installation untouched.

🛠️ **Want to develop TinyTroupe locally?** Instead of installing directly from GitHub, ask your assistant to clone the repository and install it in editable mode with the test tools:

```sh
git clone https://github.com/microsoft/TinyTroupe.git
cd TinyTroupe
python -m pip install -e ".[test]"
```

You can then edit the Python source without reinstalling. See the [contributor guide](./CONTRIBUTING.md) for how to run the tests.

### Model provider

The default is OpenAI's `gpt-6-luna`. You can instead use Azure OpenAI, [OpenRouter](./docs/guides/openrouter.md), [GitHub Copilot CLI](./docs/guides/copilot.md) or local [Ollama](./docs/guides/ollama.md#usage-instructions). [Model profiles](./docs/guides/model-profiles.md) let you choose different providers for different operations.

🔑 **Keep credentials in environment variables**, never in `config.ini`. Choosing an assistant for chat does **not** choose or authorize the provider for your simulation.

🧾 **Before a live run**, ask your assistant:

> Without calling a model, show me the study program, who will participate, how many rounds are planned, which providers will be used, and what it might cost. Explain any limits and wait for my approval.

[Call and output limits](./docs/guides/model-profiles.md#bound-an-authorized-run) are optional and off by default. For a long study, consider [private checkpoints](./docs/guides/studio-reference.md#resume-a-study) before starting. Resuming needs fresh approval.

>[!IMPORTANT]
> **Content filters:** Use provider content filters when available; they are not a guarantee about generated behavior. See the [Azure OpenAI content filtering guidance](https://learn.microsoft.com/en-us/azure/ai-services/openai/concepts/content-filter) and the [Responsible AI FAQ](./RESPONSIBLE_AI_FAQ.md).

## Examples

**[🖼️ Browse the visual gallery](./examples/gallery.md)** to see five experiments side by side in Jupyter and Studio, plus the Shelf Test app. Or ask your assistant to open a recording and explore a question:

| Notebook | Ask your assistant |
|---|---|
| 🏦 [Interview with a customer](./examples/notebooks/Interview%20with%20Customer.ipynb) | What would the bank executive change first? Show me where he says it. |
| 📺 [Advertisement for TV](./examples/notebooks/Advertisement%20for%20TV.ipynb) | Which ad did the simulated shoppers choose? Did anyone mention a reason to hesitate? |
| 🏠 [Create an ad for an apartment](./examples/notebooks/Create%20Ad%20for%20Apartment.ipynb) | Compare the final ad with the brief. Which claims need checking? |
| 📚 [AI storytelling devices](./examples/notebooks/AI-enabled%20Children%20Storytelling%20Market%20Research.ipynb) | How does the ranking change if we count only first choices? |

[📓 Browse all 22 notebooks by question](./examples/notebooks/README.md#find-an-example) · [🎭 Explore all seven Studio recordings](./docs/guides/studio.md#studio-home-one-project-many-studies)

## Principles

As explained in [our paper](https://arxiv.org/pdf/2507.09788), TinyTroupe follows six principles:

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

## Documentation

| I want to… | Start here |
|---|---|
| 🎭 Design a study or inspect its results | [Studio walkthrough](./docs/guides/studio.md) · [Working with AI assistants](./docs/guides/agentic-capabilities.md) |
| 📄 Explore the research | [Paper](https://arxiv.org/abs/2507.09788) · [Experiments](./publications/) · [Findings and limitations](./studies/README.md) |
| 🐍 Build with the library | [Python guide](./docs/guides/python-api.md) · [API reference](https://microsoft.github.io/TinyTroupe/api/tinytroupe/index.html) |
| 🎲 Understand how people and actions are sampled | [Population sampling](./docs/guides/population-sampling.md) · [Action sampling](./docs/guides/action-sampling.md) |
| ⚙️ Configure a study | [Model profiles](./docs/guides/model-profiles.md) · [Caching, grounding and runtime settings](./docs/guides/runtime-configuration.md) |
| 📥 Upgrade or troubleshoot installation | [Release notes](./docs/release-notes.md) · [Installation and supported environments](./docs/guides/distribution.md) |
| 🛠️ Work on TinyTroupe itself | [Architecture](./docs/guides/architecture.md) · [Contributor guide](./CONTRIBUTING.md) · [Testing](./tests/README.md) |

For agents that read web pages, review the [web grounding policy and allowlist](./docs/guides/runtime-configuration.md#webpage-grounding-security) before adding URLs.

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

We especially welcome examples from your field. Show us the question you wanted to explore, how you set up the simulation and what surprised you. See [Contributing to TinyTroupe](./CONTRIBUTING.md) for guidelines, including how to [develop with an AI assistant](./CONTRIBUTING.md#develop-with-an-ai-assistant). Report suspected security vulnerabilities privately as described in [SECURITY.md](./SECURITY.md).

Please note that anything that you contribute might be released as open-source (under MIT license).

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

> Paulo Salem, Robert Sim, Christopher Olsen, Prerit Saxena, Rafael Barcelos, Yi Ding. (2025). **TinyTroupe: An LLM-powered Multiagent Persona Simulation Toolkit**. ArXiv preprint: [2507.09788](https://arxiv.org/abs/2507.09788). *GitHub repository available at* https://github.com/microsoft/TinyTroupe.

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
