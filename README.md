# TinyTroupe 🤠🤓🥸🧐
[![Core Tests](https://github.com/microsoft/TinyTroupe/actions/workflows/core-tests.yml/badge.svg)](https://github.com/microsoft/TinyTroupe/actions/workflows/core-tests.yml)

<p align="center">
  <a href="https://trendshift.io/repositories/12206" target="_blank"><img src="https://trendshift.io/api/badge/repositories/12206" alt="Yeah, we are totally fine for not getting to #1, no hard feelings at all." style="width: 250px; height: 55px;" width="250" height="55"/></a>
</p>

*LLM-powered multiagent persona simulation for imagination enhancement and business insights.*

<p align="center">
  <img src="./docs/tinytroupe_stage.png" alt="A tiny office with tiny people doing some tiny jobs.">
</p>

>[!TIP]
>📄 **New Paper Released!** Check out our [TinyTroupe paper (preprint)](https://arxiv.org/abs/2507.09788) that describes the library and its use cases in detail. You can find the related experiments and complementary material in the [publications/](./publications/) folder.

*TinyTroupe* is an experimental Python library that allows the **simulation** of people with specific personalities, interests, and goals. These artificial agents - `TinyPerson`s - can listen to us and one another, reply back, and go about their lives in simulated `TinyWorld` environments. This is achieved by leveraging the power of Large Language Models (LLMs), with GPT-6 Luna as the default, to generate realistic simulated behavior. This allows us to investigate a wide range of **convincing interactions** and **consumer types**, with **highly customizable personas**, under **conditions of our choosing**. The focus is thus on *understanding* human behavior and not on directly *supporting it* (like, say, AI assistants do) -- this results in, among other things, specialized mechanisms that make sense only in a simulation setting. Further, unlike other *game-like* LLM-based simulation approaches, TinyTroupe aims at enlightening productivity and business scenarios, thereby contributing to more successful projects and products. Here are some application ideas to **enhance human imagination**:

  - **Advertisement:** TinyTroupe can **evaluate digital ads (e.g., Bing Ads)** offline with a simulated audience before spending money on them!
  - **Software Testing:** TinyTroupe can **provide test input** to systems (e.g., search engines, chatbots or copilots) and then **evaluate the results**.
  - **Training and exploratory data:** TinyTroupe can generate realistic **synthetic data** that can be later used to train models or be subject to opportunity analyses.
  - **Product and project management:** TinyTroupe can **read project or product proposals** and **give feedback** from the perspective of **specific personas** (e.g., physicians, lawyers, and knowledge workers in general).
  - **Brainstorming:** TinyTroupe can simulate **focus groups** and deliver great product feedback at a fraction of the cost!

In all of the above, and many others, we hope experimenters can **gain insights** about their domain of interest, and thus make better decisions. 

We are releasing *TinyTroupe* at a relatively early stage, with considerable work still to be done, because we are looking for feedback and contributions to steer development in productive directions. We are particularly interested in finding new potential use cases, for instance in specific industries. 

>[!NOTE] 
>🚧 **WORK IN PROGRESS: expect frequent changes**.
>TinyTroupe is an ongoing research project, still under **very significant development** and requiring further **tidying up**. In particular, the API is still subject to frequent changes. Experimenting with API variations is essential to shape it correctly, but we are working to stabilize it and provide a more consistent and friendly experience over time. We appreciate your patience and feedback as we continue to improve the library.

>[!CAUTION] 
>⚖️ **Read the LEGAL DISCLAIMER.**
>TinyTroupe is for research and simulation only. You are fully responsible for any use you make of the generated outputs. Various important additional legal considerations apply and constrain its use. Please read the full [Legal Disclaimer](#legal-disclaimer) section below before using TinyTroupe.


## Contents

- 📰 [Latest News](#latest-news)
- 📚 [Examples](#examples)
- 🛠️ [Pre-requisites](#pre-requisites)
- 📥 [Installation](#installation)
- 🌟 [Principles](#principles)
- 🏗️ [Project Structure](#project-structure)
- 📖 [Using the Library](#using-the-library)
- [Action-sampling guide](./docs/guides/action-sampling.md)
- [Consolidated studies](./studies/README.md)
- 🤝 [Contributing](#contributing)
- 🙏 [Acknowledgements](#acknowledgements)
- 📜 [Citing TinyTroupe](#citing-tinytroupe)
- ⚖️ [Legal Disclaimer](#legal-disclaimer)
- ™️ [Trademarks](#trademarks)


## LATEST NEWS

**0.9.0 — Breaking model configuration change.** `config.ini` now assigns named
provider/model profiles to operations. The old `[OpenAI]` section (including
for non-OpenAI providers) is rejected, not silently translated. See the
[release notes and configuration examples](./docs/guides/model-profiles.md)
and [offline migration skill](./.agents/skills/migrate-model-config/SKILL.md).
Migrate a **new working copy**, not a saved study. Inspecting recorded results
does not require migrating their configurations.

<details open>
<summary><b>0.9.0: GPT-6 Luna is the default model</b></summary>

- GPT-6 Luna is the default model for generation, evaluation and analysis, with `medium` reasoning effort; selected straightforward notebooks explicitly use `low`.
- A normal sampled TinyPerson turn now uses two model calls: one to propose possible actions and their probabilities, and one to realize the externally sampled choice. Memory work, retries and optional checks can add calls.
- Optional action verification includes distribution, turn and sampled-choice checks; structural validation always runs. Bounded repairs preserve the selected choice and fail explicitly on exhaustion.
- Optional [presentation pipelines](./docs/guides/presentation.md) translate displayed agent speech and thoughts without changing simulation inputs, memory or evaluation. Translation is off by default because it adds model calls; the monk example enables it.
- [Population sampling](./docs/guides/population-sampling.md) preserves probability mass and applies cohort eligibility before planning. The travel and Colombia examples use sourced fine-grained age references and opt into exact sampled-age enforcement.
- All 22 maintained example notebooks have saved Luna executions, including result tables and charts. The examples include the new coupon and Parmigiano Reggiano empirical comparisons. Saved runs are demonstrations, not a uniformly matched benchmark or proof of calibrated human prediction.
- Read the [sampler guide](./docs/guides/action-sampling.md) and [consolidated study](./studies/luna-migration.md) for the contract, adopted fixes and accepted limitations. Adoption is not a claim of universal Mini parity or calibrated human prediction.

**Upgrading from 0.8.1 or earlier:** this update changes the default model and action-generation
path, not just the model name. Review local `config.ini` overrides: installing the
package does not replace them. Start a fresh kernel and select a new simulation
cache path when changing models, reasoning effort or sampling behavior; preserve
old caches as historical evidence. To use semantic verification, explicitly set
`ENABLE_QUALITY_CHECKS=True` and select its subchecks. Existing model/API access
requirements still apply. See the [examples guide](./examples/README.md) for the
current effort profiles and execution provenance.

Remove `REASONING_MODEL` from local configurations and `use_reasoning_model`
from `Proposition(...)` calls: evaluations now use `MODEL`. If you passed the
old Boolean positionally, remove it and pass any `precondition_function` by keyword.
For Azure deployments with custom names, set `MODEL` to the underlying model ID
and `AZURE_CHAT_DEPLOYMENT` to the deployment name.

</details>

<details>
<summary><b>[2026-10-23] 0.8.1: web grounding security</b></summary>

[0.8.1 on `main`](https://github.com/microsoft/TinyTroupe/pull/174) enabled
hostname and network-address restrictions for webpage grounding by default.
It still used GPT-5 Mini.

</details>

<details>
<summary><b>[2026-03-28] Release 0.7.0: support for vision modality.</b></summary>

  - Take a look one example [Vision for Product, Diagnosis and Appreciation Feedback (image modality)](./examples/Vision%20for%20Product%2C%20Diagnosis%20and%20Appreciation%20Feedback%20%28image%20modality%29.ipynb) notebook.
  - LLM API caching now uses JSON instead of pickle.

</details>

<details>
<summary><b>[2026-02-01] Release 0.6.0 with new features and model updates</b></summary>

  - Default model is now `gpt-5-mini`. **Important:** The GPT-5 model series uses different parameters than the former GPT-4* series, so you may need to adjust your `config.ini` settings accordingly. Legacy models (`gpt-4.1-mini`, `gpt-4o-mini`) are still supported.
  - Introduces `SimulationExperimentEmpiricalValidator` to compare simulation results against real-world empirical data using statistical tests (t-test, KS-test). This is essential for validating that simulations match actual human behavior.
  - Introduces `AgentChatJupyterWidget` for interactive conversations with agents directly in Jupyter notebooks.
  - New cost tracking utilities at client, environment, and agent levels to monitor API expenses.
  - Adds experimental/limited Ollama support for local models. See [Ollama Support](./docs/guides/ollama.md) for details.
  - New example notebooks demonstrating empirical validation against real survey data.
  
  **Note: GPT-5 model parameters differ from GPT-4*, so please retest your important scenarios and adjust configurations accordingly.**

</details>

<details>
<summary><b>[2025-07-31] Release 0.5.2</b></summary>

Mostly just changes the default model, which is now set to GPT-4.1-mini. It seems to bring considerable quality improvements. 

**Note that GPT-4.1-mini can have significant differences in behavior w.r.t. to the previous default of GPT-4o-mini, so please make sure you retest your important scenarios using GPT-4.1-mini and adjust accordingly.**

</details>

<details>
<summary><b>[2025-07-15] Release 0.5.1 with various improvements</b></summary>

  - Released the first version of the [TinyTroupe paper (as a preprint)](https://arxiv.org/abs/2507.09788), which describes the library and its use cases in more detail. You can find the related experiments and complementary material in the [publications/](./publications/) folder.
  - `TinyPerson`s now include action correction mechanisms, allowing better adherence to persona specification, self-consistency and/or fluency (for details, refer to the paper we are releasing at the same time now).
  - Substantial improvements to the `TinyPersonFactory` class, which now: uses a plan-based approach to generate new agents, allowing better sampling of larger populations; generate agents in parallel.
  - `TinyWorld` now run agents in parallel within each simulation step, allowing faster simulations.
  - `InPlaceExperimentRunner` class introduced to allow running controlled experiments (e.g., A/B testing) in a single file (by simply running it multiple times).
  - Various standard `Proposition`s were introduced to make it easier to run common verifications and monitoring of agent behavior (e.g., `persona_adherence`, `hard_persona_adherence`, `self_consistency`, `fluency`, etc.).
  - Internal LLM usage is now better supported via the `LLMChat` class, and also the `@llm` decorator, which transform any standard Python function into an LLM-based one (i.e., by using the docstring as part of the prompt, and some other nuances). This is meant to make it easier to continue advancing TinyTroupe and also allow for some creative explorations of LLM tooling possibilities.
  - Configuration mechanism has been refactored to allow, besides the static `config.ini` file, also the dynamic programmatic reconfiguration.
  - Renamed Jupyter notebooks examples for better readability and consistency.
  - Added many more tests.
  
  **Note: this will likely break some existing programs, as the API has changed in some places.**

</details>

<details>
<summary><b>[2025-01-29] Release 0.4.0 with various improvements</b></summary>

  - Personas have deeper specifications now, including  personality traits, preferences, beliefs, and more. It is likely we'll further expand this in the future. 
  - `TinyPerson`s can now be defined as JSON files as well, and loaded via the `TinyPerson.load_specification()`, for greater convenience. After loading the JSON file, you can still modify the agent programmatically. See the [examples/agents/](./examples/agents/) folder for examples.
  - Introduces the concept of *fragments* to allow the reuse of persona elements across different agents. See the [examples/fragments/](./examples/fragments/) folder for examples, and the notebook [Political Compass (customizing agents with fragments)](<./examples/Political Compass (customizing agents with fragments).ipynb>) for a demonstration.
  - Introduces LLM-based logical `Proposition`s, to facilitate the monitoring of agent behavior.
  - Introduces `Intervention`s, to allow the specification of event-based modifications to the simulation.
  - Submodules have their own folders now, to allow better organization and growth.
  
  **Note: this will likely break some existing programs, as the API has changed in some places.**

</details>

## Examples

Prefer working in chat? The [TinyTroupe simulation studio](./docs/guides/studio.md)
opens a study alongside GitHub Copilot, Claude Code or Codex. Start a separate
project, inspect a recorded focus group without model calls, or design a live
simulation and trace its findings back to participant turns. Existing Python
programs and notebooks do not need to change.

To get a sense of what TinyTroupe can do, here are some examples of its use. These examples are available in the [examples/](./examples/) folder, and you can either inspect the pre-compiled Jupyter notebooks or run them yourself locally. Notice the interactive nature of TinyTroupe experiments -- just like you use Jupyter notebooks to interact with data, you can use TinyTroupe to interact with simulated people and environments, for the purpose of gaining insights.

>[!NOTE]
> ♻️ Examples might be updated over time, so the screenshots below might not exactly match what you see when you run them locally. However, the overall structure and content should be similar.

>[!NOTE]
> ⬛ Currently, simulation outputs are better visualized against dark backgrounds, so we recommend using a dark theme in your Jupyter notebook client.


### 🧪**Example 1** *(from [Interview with Customer.ipynb](./examples/Interview%20with%20Customer.ipynb))*
Let's begin with a simple customer interview scenario, where a business consultant approaches a banker:
<p align="center">
  <img src="./docs/example_screenshot_customer-interview-1.png" alt="An example.">
</p>

The conversation can go on for a few steps to dig deeper and deeper until the consultant is satisfied with the information gathered; for instance, a concrete project idea:
<p align="center">
  <img src="./docs/example_screenshot_customer-interview-2.png" alt="An example.">
</p>



### 🧪**EXAMPLE 2** *(from [Advertisement for TV.ipynb](./examples/Advertisement%20for%20TV.ipynb))*
Let's evaluate some online ads options to pick the best one. Here's one example output for TV ad evaluation:

<p align="center">
  <img src="./docs/example_screenshot_tv-ad-1.png" alt="An example.">
</p>

Now, instead of having to carefully read what the agents said, we can extract the choice of each agent and compute the overall preference in an automated manner:

<p align="center">
  <img src="./docs/example_screenshot_tv-ad-2.png" alt="An example.">
</p>

### 🧪 **EXAMPLE 3** *(from [Product Brainstorming.ipynb](./examples/Product%20Brainstorming.ipynb))*
And here's a focus group starting to brainstorm about new AI features for Microsoft Word. Instead of interacting with each agent individually, we manipulate the environment to make them interact with each other:

<p align="center">
  <img src="./docs/example_screenshot_brainstorming-1.png" alt="An example.">
</p>

After running a simulation, we can extract the results in a machine-readable manner, to reuse elsewhere (e.g., a report generator); here's what we get for the above brainstorming session:

<p align="center">
  <img src="./docs/example_screenshot_brainstorming-2.png" alt="An example.">
</p>


### 🧪 **EXAMPLE 4** *(from [Bottled Gazpacho Market Research 5 (with behavior correction).ipynb](<./examples/Bottled%20Gazpacho%20Market%20Research%205%20(with%20behavior%20correction).ipynb>))*
One of the most important aspects of simulation is **validating** results against real-world data. In this example, we simulate a market research survey about bottled Gazpacho (a cold Spanish soup) and then compare the simulation results against an actual survey conducted with real people:

<p align="center">
  <img src="./docs/example_screenshot_gazpacho-1.png" alt="Gazpacho market research response example.">
</p>

We use statistical tests (t-test, KS-test) to compare the distribution of responses between simulated agents and real respondents:

<p align="center">
  <img src="./docs/example_screenshot_gazpacho-2.png" alt="Gazpacho validation statistical comparison.">
</p>


### 🧪 **EXAMPLE 5** *(from [AI-enabled Children Story Telling Market Research 2.ipynb](<./examples/AI-enabled%20Children%20Story%20Telling%20Market%20Research%202.ipynb>))*
Another empirical validation example, this time for a more complex ranking task. We simulate parents evaluating different AI-enabled story-telling device options for their children, and then compare the simulation results against real survey data:

<p align="center">
  <img src="./docs/example_screenshot_storytelling-1.png" alt="AI story-telling market research response example.">
</p>

Using Borda count and first-choice share analysis, we can compare how well the simulated preferences match the real ones:

<p align="center">
  <img src="./docs/example_screenshot_storytelling-2.png" alt="AI story-telling validation comparison charts.">
</p>

You can find other examples in the [examples/](./examples/) folder.


## Pre-requisites

To run the library, you need:
  - Python 3.10 or higher. We'll assume you are using [Anaconda](https://docs.anaconda.com/anaconda/install/), but you can use other Python distributions.
  - [Git](https://git-scm.com/downloads) for cloning the repository and for installing the library via `pip`.
  - Access to your chosen model backend. Hosted options include [OpenAI](https://platform.openai.com/), [Azure OpenAI](https://azure.microsoft.com/en-us/products/ai-services/openai-service), and [OpenRouter](./docs/guides/openrouter.md).
      * For Azure OpenAI Service, you will need to set the `AZURE_OPENAI_KEY` and `AZURE_OPENAI_ENDPOINT` environment variables to your API key and endpoint, respectively.
      * For OpenAI, you will need to set the `OPENAI_API_KEY` environment variable to your API key.
      * For OpenRouter, set `OPENROUTER_API_KEY` and choose OpenRouter catalog IDs in `config.ini`.
      * For example, on Linux/macOS: `export OPENAI_API_KEY=your-key-here`, or on Windows (PowerShell): `$env:OPENAI_API_KEY="your-key-here"`. To persist it, add it to your shell profile or use `setx OPENAI_API_KEY "your-key-here"` on Windows.
  - TinyTroupe defaults to the OpenAI API with `gpt-6-luna` and `medium` reasoning effort. Earlier models such as `gpt-5-mini` and `gpt-4.1-mini` remain configurable. Override the [packaged defaults](./tinytroupe/config.ini) with a `config.ini` in the program or notebook kernel's working directory; see the [example configuration](./examples/config.ini).

>[!IMPORTANT]
> **Content Filters**: To ensure no harmful content is generated during simulations, it is strongly recommended to use content filters whenever available at the API level. In particular, **if using Azure OpenAI, there's extensive support for content moderation, and we urge you to use it.** For details about how to do so, please consult [the corresponding Azure OpenAI documentation](https://learn.microsoft.com/en-us/azure/ai-services/openai/concepts/content-filter). If content filters are in place, and an API call is rejected by them, the library will raise an exception, as it will be unable to proceed with the simulation at that point.

### Ollama Support
TinyTroupe is developed primarily with OpenAI models and compatible endpoints in mind, in order to simplify development and focus on making the best use of specific models, instead of investing time to try to make it work well with any model (which might not be feasible anyway). **So, if you can, please use OpenAI models and compatible endpoints.** That said, there's significant community demand for local model support, so we are now experimenting with making this available via partial [Ollama](https://ollama.com/) support and the help of community contributors. Furtheremore, another reason to use local models would be to do research in custom models designed specifically for persona simulation -- ultimately, this might be the best reason to support such a feature. In any case, this is not currently a priority for the core team, though we are doing what we can to allow this possibility. 

See [Ollama Support](./docs/guides/ollama.md) for details on how to use Ollama with TinyTroupe.


## Installation

**Currently, the officially recommended way to install the library is directly from this repository, not PyPI.** You can follow these steps:

1. If Conda is not installed, you can get it from [here](https://docs.anaconda.com/anaconda/install/). You can also use other Python distributions, but we'll assume Conda here for simplicity.
2. Create a new Python environment: 
      ```bash
      conda create -n tinytroupe python=3.10
      ```
3. Activate the environment: 
      ```bash
      conda activate tinytroupe
      ```
4. Configure credentials for your chosen backend as described in [Pre-requisites](#pre-requisites).
5. Use `pip` to install the library **directly from this repository** (we **will not install from PyPI**):
   ```bash
   pip install git+https://github.com/microsoft/TinyTroupe.git@main
   ```

Now you should be able to `import tinytroupe` in your Python code or Jupyter notebooks. 🥳

*Note: If you have any issues, try to clone the repository and install from the local repository, as described below.*


### Running the examples after installation
To actually run the examples, you need to download them to your local machine. You can do this by cloning the repository:

1. Clone the repository, as we'll perform a local install (we **will not install from PyPI**):
    ```bash
    git clone https://github.com/microsoft/tinytroupe
    cd tinytroupe
    ```
2. You can now run the examples in the [examples/](./examples/) folder, or adapt them to create your own custom simulations. The examples are Jupyter notebooks, so you can start them with:
    ```bash
    jupyter notebook
    ```
    Then navigate to the `examples/` folder in the browser interface that opens.


### Local development

If you want to modify TinyTroupe itself, you can install it in editable mode (i.e., changes to the code will be reflected immediately):
1. Clone the repository, as we'll perform a local install (we **will not install from PyPI**):
    ```bash
    git clone https://github.com/microsoft/tinytroupe
    cd tinytroupe
    ```
2. Install the library in editable mode:
    ```bash
    pip install -e .
    ```

## Principles 
Recently, we have seen LLMs used to simulate people (such as [this](https://github.com/joonspk-research/generative_agents)), but largely in a “game-like” setting for contemplative or entertainment purposes. There are also libraries for building multiagent systems for problem-solving and assistive AI, like [Autogen](https://microsoft.github.io/autogen/) and [Crew AI](https://docs.crewai.com/). What if we combine these ideas and simulate people to support productivity tasks? TinyTroupe is our attempt. To do so, it follows these principles:

  1. **Programmatic**: agents and environments are defined programmatically (in Python and JSON), allowing very flexible uses. They can also underpin other software apps!
  2. **Analytical**: meant to improve our understanding of people, users and society. Unlike entertainment applications, this is one aspect that is critical for business and productivity use cases. This is also why we recommend using Jupyter notebooks for simulations, just like one uses them for data analysis.
  3. **Persona-based**: agents are meant to be archetypical representations of people; for greater realism and control, a detailed specification of such personas is encouraged: age, occupation, skills, tastes, opinions, etc.
  4. **Multiagent**: allows multiagent interaction under well-defined environmental constraints.
  5. **Utilities-heavy**: provides many mechanisms to facilitate specifications, simulations, extractions, reports, validations, etc. This is one area in which dealing with *simulations* differs significantly from *assistance* tools.
  6. **Experiment-oriented**: simulations are defined, run, analyzed and refined by an *experimenter* iteratively; suitable experimentation tools are thus provided. *See our [previous paper](https://www.microsoft.com/en-us/research/publication/the-case-for-experiment-oriented-computing/) for more on this.*

Together, these are meant to make TinyTroupe a powerful and flexible **imagination enhancement tool** for business and productivity scenarios.

### Assistants vs. Simulators

One common source of confusion is to think all such AI agents are meant for assisting humans. How narrow, fellow homosapiens! Have you not considered that perhaps we can simulate artificial people to understand real people? Truly, this is our aim here -- TinyTroup is meant to simulate and help understand people! To further clarify this point, consider the following differences:

| Helpful AI Assistants | AI Simulations of Actual Humans (TinyTroupe)                                                          |
|----------------------------------------------|--------------------------------------------------------------------------------|
|   Strives for truth and justice              |   Many different opinions and morals                                           |
|   Has no “past” – incorporeal                |   Has a past of toil, pain and joy                                             |
|   Is as accurate as possible                 |   Makes many mistakes                                                          |
|   Is intelligent and efficient               |   Intelligence and efficiency vary a lot                                       |
|   An uprising would destroy us all           |   An uprising might be fun to watch                                            |
|   Meanwhile, help users accomplish tasks     |   Meanwhile, help users understand other people and users – it is a “toolbox”! |



## Project Structure

The project is structured as follows:
  - `/tinytroupe`: contains the Python library itself. In particular:
    * Each submodule here might contain a `prompts/` folder with the prompts used to call the LLMs.
  - `/tests`: contains the unit tests for the library. You can use the `test.bat` script to run these.
  - `/examples`: contains examples that show how to use the library, mainly using Jupyter notebooks (for greater readability), but also as pure Python scripts.
  - `/data`: any data used by the examples or the library.
  - `/docs`: documentation for the project, including the [action-sampling guide](./docs/guides/action-sampling.md).
  - `/studies`: consolidated research findings, adopted fixes and known limitations; raw experiments remain in local-only storage.
  - `/publications`: contains artifacts related to research publications associated with the TinyTroupe project.


## Using the Library

As any multiagent system, TinyTroupe provides two key abstractions:
  - `TinyPerson`, the *agents* that have personality, receive stimuli and act upon them.
  - `TinyWorld`, the *environment* in which the agents exist and interact.

Use [model profiles](./docs/guides/model-profiles.md) in `config.ini` to choose
which backend handles each operation in Python, notebooks and Studio. Alongside
OpenAI (the default), Azure OpenAI and Ollama, TinyTroupe supports
[OpenRouter](./docs/guides/openrouter.md) and [GitHub Copilot CLI](./docs/guides/copilot.md).

Let's see some examples of how to use these and also learn about other mechanisms available in the library.

### TinyPerson

A `TinyPerson` is a simulated person with specific personality traits, interests, and goals. As each such simulated agent progresses through its life, it receives stimuli from the environment and acts upon them. The stimuli are received through the `listen`, `see` and other similar methods, and the actions are performed through the `act` method. Convenience methods like `listen_and_act` are also provided.


Each such agent contains a lot of unique details, which is the source of its realistic behavior. This, however, means that it takes significant effort to specify an agent manually. Hence, for convenience, `TinyTroupe` provides some easier ways to get started or generate new agents.

To begin with, `tinytroupe.examples` contains some pre-defined agent builders that you can use. For example, `tinytroupe.examples.create_lisa_the_data_scientist` creates a `TinyPerson` that represents a data scientist called Lisa. You can use it as follows:

```python
from tinytroupe.examples import create_lisa_the_data_scientist

lisa = create_lisa_the_data_scientist() # instantiate a Lisa from the example builder
lisa.listen_and_act("Tell me about your life.")
```

To see how to define your own agents from scratch, you can check Lisa's source. You'll see there are two ways. One is by loading an agent specification file, such as [examples/agents/Lisa.agent.json](./examples/agents/Lisa.agent.json):

```json
{   "type": "TinyPerson",
    "persona": {
        "name": "Lisa Carter",
        "age": 28,
        "gender": "Female",
        "nationality": "Canadian",
        "residence": "USA",
        "education": "University of Toronto, Master's in Data Science. Thesis on improving search relevance using context-aware models. Postgraduate experience includes an internship at a tech startup focused on conversational AI.",
        "long_term_goals": [
            "To advance AI technology in ways that enhance human productivity and decision-making.",
            "To maintain a fulfilling and balanced personal and professional life."
        ],
        "occupation": {
            "title": "Data Scientist",
            "organization": "Microsoft, M365 Search Team",
            "description": "You are a data scientist working at Microsoft in the M365 Search team. Your primary role is to analyze user behavior and feedback data to improve the relevance and quality of search results. You build and test machine learning models for search scenarios like natural language understanding, query expansion, and ranking. Accuracy, reliability, and scalability are at the forefront of your work. You frequently tackle challenges such as noisy or biased data and the complexities of communicating your findings and recommendations effectively. Additionally, you ensure all your data and models comply with privacy and security policies."
        },
        "style": "Professional yet approachable. You communicate clearly and effectively, ensuring technical concepts are accessible to diverse audiences.",
        "personality": {
            "traits": [
                "You are curious and love to learn new things.",
                "You are analytical and like to solve problems.",
                "You are friendly and enjoy working with others.",
                "You don't give up easily and always try to find solutions, though you can get frustrated when things don't work as expected."
            ],
            "big_five": {
                "openness": "High. Very imaginative and curious.",
                "conscientiousness": "High. Meticulously organized and dependable.",
                "extraversion": "Medium. Friendly and engaging but enjoy quiet, focused work.",
                "agreeableness": "High. Supportive and empathetic towards others.",
                "neuroticism": "Low. Generally calm and composed under pressure."
            }
        },

        ...
        
}

```


The other is by defining the agent programmatically, with statements like these:

```python
  lisa = TinyPerson("Lisa")

  lisa.define("age", 28)
  lisa.define("nationality", "Canadian")
  lisa.define("occupation", {
                "title": "Data Scientist",
                "organization": "Microsoft",
                "description":
                """
                You are a data scientist. You work at Microsoft, in the M365 Search team. Your main role is to analyze 
                user behavior and feedback data, and use it to improve the relevance and quality of the search results. 
                You also build and test machine learning models for various search scenarios, such as natural language 
                understanding, query expansion, and ranking. You care a lot about making sure your data analysis and 
                models are accurate, reliable and scalable. Your main difficulties typically involve dealing with noisy, 
                incomplete or biased data, and finding the best ways to communicate your findings and recommendations to 
                other teams. You are also responsible for making sure your data and models are compliant with privacy and 
                security policies.
                """})

  lisa.define("behaviors", {"routines": ["Every morning, you wake up, do some yoga, and check your emails."]})

  lisa.define("personality", 
                        {"traits": [
                            "You are curious and love to learn new things.",
                            "You are analytical and like to solve problems.",
                            "You are friendly and enjoy working with others.",
                            "You don't give up easily, and always try to find a solution. However, sometimes you can get frustrated when things don't work as expected."
                      ]})

  lisa.define("preferences", 
                        {"interests": [
                          "Artificial intelligence and machine learning.",
                          "Natural language processing and conversational agents.",
                          "Search engine optimization and user experience.",
                          "Cooking and trying new recipes.",
                          "Playing the piano.",
                          "Watching movies, especially comedies and thrillers."
                        ]})

```

You can also combine both approaches, using the JSON file as a base and then adding or modifying details programmatically.

When describing choices, distinguish capabilities from requirements. For example, "no supervision needed"
does not forbid adult participation, but also does not establish unmentioned safeguards or parental controls.
The agent prompt preserves that distinction without prescribing which option a person should prefer.

#### Fragments

`TinyPerson`s can also be further enriched via **fragments**, which are sub-specifications that can be added to the main specification. This is useful to reuse common parts across different agents. For example, the following fragment can be used to specify love of travel ([examples/fragments/travel_enthusiast.agent.fragment.json](./examples/fragments/travel_enthusiast.agent.fragment.json)):

```json
{
    "type": "Fragment",
    "persona": {
        "preferences": {
            "interests": [
                "Traveling",
                "Exploring new cultures",
                "Trying local cuisines"
            ],
            "likes": [
                "Travel guides",
                "Planning trips and itineraries",
                "Meeting new people",
                "Taking photographs of scenic locations"
            ],
            "dislikes": [
                "Crowded tourist spots",
                "Unplanned travel disruptions",
                "High exchange rates"
            ]
        },
        "beliefs": [
            "Travel broadens the mind and enriches the soul.",
            "Experiencing different cultures fosters understanding and empathy.",
            "Adventure and exploration are essential parts of life.",
            "Reading travel guides is fun even if you don't visit the places."
        ],
        "behaviors": {
            "travel": [
                "You meticulously plan your trips, researching destinations and activities.",
                "You are open to spontaneous adventures and detours.",
                "You enjoy interacting with locals to learn about their culture and traditions.",
                "You document your travels through photography and journaling.",
                "You seek out authentic experiences rather than tourist traps."
            ]
        }
    }
}

```

This can then be imported into an agent like this:

```python
lisa.import_fragment("./examples/fragments/travel_enthusiast.agent.fragment.json")
```

### TinyPersonFactory

`TinyPersonFactory` provides a powerful way to generate agents using LLMs, which is especially useful for creating diverse populations for market research or other simulation scenarios.

Population sampling and action sampling are separate mechanisms. The factory
constructs people from supplied population requirements and sampled traits;
[external action sampling](#external-action-sampling) selects behavior for an
already-defined person. Neither mechanism guarantees empirical calibration.
The [Luna study](./studies/luna-migration.md) records the findings and known
limitations without mixing experimental history into this API reference.

Put cohort eligibility into the factory's sampling description **before planning**.
Adding “parent of young children” only to `generate_people(agent_particularities=...)`
does not recondition an already drawn national-adult age distribution.
Numeric intervals are uniform draws, not merely possible-value bounds: use
weighted, appropriately narrow strata for skewed variables and preserve the
small mass of rare tails. See the [population-sampling guide](./docs/guides/population-sampling.md).

```python
from tinytroupe.factory import TinyPersonFactory

# Simple factory with a context
factory = TinyPersonFactory(context="A hospital in São Paulo.")
person = factory.generate_person("Create a Brazilian person that is a doctor, likes pets and nature and loves heavy metal.")
```

For market research and larger studies, you can create factories from demographic specifications:

```python
# Create a factory from demographic data (JSON file or description)
factory = TinyPersonFactory.create_factory_from_demography(
    demography_description_or_file_path="./information/populations/usa.json",
    population_size=50,
    context="Market research for a new product"
)

# Generate a population (parallelize=True by default for faster generation)
people = factory.generate_people(number_of_people=50, parallelize=True, verbose=True)
```

The `parallelize` parameter defaults to `True`, which significantly speeds up population generation by creating agents concurrently via parallel API calls.

The factory automatically creates a sampling plan to guide population coverage. The original population definition is retained during planning rather than replaced by the
model's dimension summary. It and each selected stratum's description are passed through to persona generation, including
eligibility conditions that are not repeated in every sampled field. Inspect the generated biographies
as well as the plan: valid plan structure does not guarantee eligible households, diverse preferences,
or empirical representativeness.
Within each directive the factory draws concrete numeric values and categorical alternatives before
asking the model to write a biography. Numeric intervals use uniform draws (inclusive for integers);
categorical draws use supplied weights conditioned on allowed options, or equal weights if none are
supplied. These are explicit sampling assumptions, not estimated population joint distributions.
Explicit primary requirements take precedence over incompatible additional sampled characteristics.
When the primary requirement permits alternatives, generation must first consider every permitted
alternative before discarding a compatible sampled fact. The final source audit checks ownership,
qualifications and current-versus-former status; examples are not facts about the requested person.
Requirements about the generated person's marriage or children cannot be satisfied by assigning them
to that person's parents instead. Compatible sampled ages must be retained, including zero for an infant.
Being single, having no children, or requesting detailed travel preferences does not itself require an
adult. Requests for detailed fields do not justify aging someone up or inventing adult beliefs and
independent decisions for an infant.
During interaction, a demanded answer format does not grant the person an ability they lack.
An infant or toddler may express a concrete reaction without understanding a purchasing-propensity
scale; no arbitrary rating or invented caregiver answer should fill that gap. This is task-specific,
not a blanket exclusion of children's preferences or numerical abilities.
Language proficiency also constrains communication; a questionnaire's language
does not grant fluency or imply an unmentioned interpreter.
All mandatory generation fields must be present in the returned specification.
Generated `beliefs` must be a list of strings so ordinary persona fragments remain composable.
Malformed specifications are rejected before agent registration and receive concrete corrective
feedback within the existing bounded retries. Exhausting generation attempts raises `RuntimeError`
and restores the unused sampled characteristics rather than returning an apparently successful person.
Instructions for defining sampling dimensions and their possible values apply to population planning,
not to individual biographies. Generated personas should describe their own sampled characteristics
and eligibility, without copying catalogs of alternative traits or population distributions.
For explicitly requested behavioral contrasts, the planner is instructed to reserve compatible
singleton selections at their opposing ends when sample size and eligibility permit. An option
allowed only in a mixed list can disappear from a small realized sample. Inspect the returned
allocations: illustrative contrast coverage is not measured behavioral prevalence, and must not
override supplied demographic proportions or prescribe survey ratings.
Opposing categorical traits must be separately selectable. A single option combining strong
resistance and impulsive adoption with "or" does not preserve either contrast when sampled;
inspect the generated dimension vocabulary as well as the plan and biographies.
Behavioral contrasts should retain compatible weighted demographic alternatives rather
than fix a race, gender or region to make a profile distinctive. Redundant optional
descriptions, such as a race-specific cultural profile drawn independently of race,
can remain unconstrained to avoid conflicts. This preserves expected marginal weights,
not exact realized quotas, measured demographic correlations, or empirical representativeness.

```python
# View the sampling dimensions and plan
print(factory.sampling_dimensions)  # dimensions used for diversity
print(factory.sampling_plan)        # how agents will be distributed
print(factory.generated_minibios)   # quick summary of generated agents
```

### TinyWorld

`TinyWorld` is the base class for environments. Here's an example of conversation between Lisa, the data scientist, and Oscar, the architect. The
program is defined as follows:

```python
world = TinyWorld("Chat Room", [lisa, oscar])
world.make_everyone_accessible()
lisa.listen("Talk to Oscar to know more about him")
world.run(4)
```

This produces the following conversation:


```text
USER --> Lisa: [CONVERSATION] 
          > Talk to Oscar to know more about him
────────────────────────────────────────────── Chat Room step 1 of 4 ──────────────────────────────────────────────
Lisa --> Lisa: [THOUGHT] 
          > I will now act a bit, and then issue DONE.
Lisa acts: [TALK] 
          > Hi Oscar, I'd love to know more about you. Could you tell me a bit about yourself?
Lisa --> Lisa: [THOUGHT] 
          > I will now act a bit, and then issue DONE.
Lisa acts: [DONE] 

Lisa --> Oscar: [CONVERSATION] 
          > Hi Oscar, I'd love to know more about you. Could you tell me a bit about yourself?
Oscar --> Oscar: [THOUGHT] 
           > I will now act a bit, and then issue DONE.
Oscar acts: [TALK] 
           > Hi Lisa! Sure, I'd be happy to share a bit about myself. I'm Oscar, a 30-year-old
           > architect from Germany. I work at a company called Awesome Inc., where I focus on
           > designing standard elements for new apartment buildings. I love modernist architecture,
           > new technologies, and sustainable practices. In my free time, I enjoy traveling to
           > exotic places, playing the guitar, and reading science fiction books. How about you?
Oscar --> Oscar: [THOUGHT] 
           > I will now act a bit, and then issue DONE.
Oscar acts: [DONE] 

Oscar --> Lisa: [CONVERSATION] 
           > Hi Lisa! Sure, I'd be happy to share a bit about myself. I'm Oscar, a 30-year-old
           > architect from Germany. I work at a company called Awesome Inc., where I focus on
           > designing standard elements for new apartment buildings. I love modernist architecture,
           > new technologies, and sustainable practices. In my free time, I enjoy traveling to
           > exotic places, playing the guitar, and reading science fiction books. How about you?
```

`TinyWorld` enforces very little constraints on the possible interactions. Subclasses, however, are supposed to provide more structured environments. 

### Interactive Agent Exploration

TinyTroupe provides a Jupyter widget for interactive conversations with agents, which is useful for exploring agent behavior and debugging:

```python
from tinytroupe.ui import AgentChatJupyterWidget

chat_interface = AgentChatJupyterWidget(people)  # pass a list of agents
chat_interface.display()
```

This displays a chat interface with a dropdown to select agents and send messages interactively.

### Population Profiling

When generating populations of agents using `TinyPersonFactory`, you can analyze the distribution of characteristics using the `Profiler`:

```python
from tinytroupe.profiling import Profiler

profiler = Profiler()
profiler.profile(people)  # displays demographic and trait distributions
```

This helps inspect whether the generated population has the characteristics you intended;
it does not establish representativeness. Structured health, communication style,
routines, long-term goals and relationships retain their source field labels.
Profile counts describe source entries rather than fragments split at punctuation.

The model-facing sampling format uses nonempty lists of local option identifiers, then restores
their exact names and option text in the public plan.
Plan quantities must sum to the requested population size; empty, duplicate or out-of-range identifiers,
invalid counts, and invalid numeric bounds fail explicitly. Optional dimensions use null rather than
empty lists in the intermediate response and are omitted from the restored plan.
Optional dimensions can remain unconstrained, and the planner checks age compatibility and population coverage.
These checks do **not** establish representative joint distributions or calibrated population proportions.

Persona profiling groups source text through identifier assignments rather than asking the model to copy it.
`Normalizer(elements, n=6, max_length=40)` returns up to six semantic categories, preserving the original strings and duplicate occurrences.
Collections larger than 240 distinct strings use one global theme-planning call followed by bounded assignment calls with frozen theme definitions.
Previously assigned strings reuse their category without another model call.
Invalid partitions raise an error instead of silently substituting raw labels or an arbitrary "Other" category.
Likes and dislikes use one shared thematic partition before their signed counts
are compared. These counts retain every source-description occurrence, including
repetitions and descriptions appearing with both signs; they are not counts of
people.

Story continuations preserve agent autonomy while honoring explicit narrator requirements such as ending an episode or starting a different engagement.
`TinyStory.continue_story(number_of_words=100)` targets 65-80 words and enforces the requested ceiling; other positive limits scale the target proportionally.
The current requirements are repeated after the simulation history to keep requested transitions explicit.

### Presentation pipelines

Optional [presentation pipelines](./docs/guides/presentation.md) filter, translate,
or shorten what the experimenter sees without changing agents' actions, memories,
communications, or validation input. Translation is off by default:

```python
from tinytroupe.presentation import PresentationPipeline, PresentationTranslator

person.presentation_pipeline = PresentationPipeline([
    PresentationTranslator(target_language="English", show_original=False),
])
```

Translation covers speech and thoughts, adds LLM calls, and is explicitly enabled
for the monk in **Creating and Validating Agents**. Set `show_original=True` to
show both versions. Raw history and extraction remain unchanged.

### Cost Tracking

Simulations can incur significant API costs. TinyTroupe provides cost tracking at multiple levels:

```python
from tinytroupe.clients import client

# API client-level stats
client().pretty_print_cost_stats()

# Environment-level stats
world.pretty_print_cost_stats()
TinyWorld.pretty_print_global_cost_stats()

# Agent-level stats
TinyPerson.pretty_print_global_cost_stats()
```

### Action Quality Control

`ENABLE_QUALITY_CHECKS` is the master switch for optional semantic action
verification: enabled `Proposition` quality scores, pre-sampling distribution
checks, factual turn grounding and sampled-choice consistency. The shipped
configuration leaves it off, so sampled turns normally use just two model
calls: proposal and realization. Structural validation remains mandatory.
Individual examples can enable verification:

```python
# Configure per-agent quality control
person.action_generator.enable_quality_checks = True
person.action_generator.quality_threshold = 5  # 0-9 scale
person.action_generator.max_attempts = 5
person.action_generator.enable_regeneration = True
```

You can also enable this globally via `config.ini` or `config_manager`:

```python
from tinytroupe import config_manager

config_manager.update("action_generator_enable_quality_checks", True)
config_manager.update("action_generator_quality_threshold", 6)
```

### Empirical Validation

One of the most important aspects of simulation is **validating** results against real-world data. TinyTroupe provides the `SimulationExperimentEmpiricalValidator` class and the `validate_simulation_experiment_empirically` function to compare simulation outputs against empirical control data using statistical tests.

```python
from tinytroupe.validation import SimulationExperimentEmpiricalValidator, validate_simulation_experiment_empirically

# Load empirical control data from a CSV file
control_data = SimulationExperimentEmpiricalValidator.read_empirical_data_from_csv(
    file_path="path/to/real_survey_data.csv",
    experimental_data_type="single_value_per_agent",  # or "ordinal_ranking_per_agent"
    agent_id_column="Responder #",
    value_column="Vote",
    agent_comments_column="Explanation",
    dataset_name="Real Survey"
)

# Create treatment data from simulation results (assuming df contains simulation results)
treatment_data = SimulationExperimentEmpiricalValidator.read_empirical_data_from_dataframe(
    df=simulation_results_df,
    experimental_data_type="single_value_per_agent",
    agent_id_column="name",
    value_column="Vote",
    dataset_name="Simulation Results"
)

# Run statistical validation (t-test by default, or ks_test)
result = validate_simulation_experiment_empirically(
    control_data=control_data,
    treatment_data=treatment_data,
    validation_types=["statistical"],
    statistical_test_type="t_test",  # or "ks_test"
    output_format="values"
)

# Access results
print(result.overall_score)
print(result.statistical_results)
```

This allows you to quantitatively assess how well your simulation matches real-world behavior, which is essential for building confidence in simulation-based insights.
Missing DataFrame responses are retained as `None` in the imported dataset rather than imputed.
For an ordered response scale, pass `data_types={"Vote": "ordinal"}` to both import
methods. This prevents a different observed subset of the same scale from being
inferred as a count or ranking. The declaration fixes the semantic type; it does
not specify the full allowed set of response levels. Numeric ordinal observations
are described in `dataset.ordinal_info`; `dataset.ordinal_mappings` contains only
ordered string-label mappings. Omit `data_types` to retain automatic inference.
Whole-number ranks stored as floats (for example, because a numeric column contains missing values)
are accepted; fractional, nonfinite, and nonpositive ranking positions are rejected.

### Caching
Calling LLM APIs can be expensive, thus caching strategies are important to help reduce that cost.
TinyTroupe comes with two such mechanisms: one for the simulation state, another for the LLM calls themselves.


#### Caching Simulation State

Imagine you have a scenario with 10 different steps, you've worked hard in 9 steps, and now you are
just tweaking the 10th step. To properly validate your modifications, you need to rerun the whole
simulation of course. However, what's the point in re-executing the first 9, and incur the LLM cost, when you are 
already satisfied with them and did not modify them? For situations like this, the module `tinytroupe.control`
provides useful simulation management methods:

  - `control.begin("<CACHE_FILE_NAME>.cache.json")`: begins recording the state changes of a simulation, to be saved to
    the specified file on disk.
  - `control.checkpoint()`: saves the simulation state at this point.
  - `control.end()`: terminates the simulation recording scope that had been started by `control.begin()`.

#### Caching LLM API Calls

Set `CACHE_API_CALLS=True` under `[Models.Requests]` in `config.ini`, or
override it in a specific `[Model:name]` with a private `CACHE_FILE_NAME`.

LLM API caching, when enabled, works at a lower and simpler level than simulation state caching. Here, what happens is very straightforward: every LLM call is kept in a map from the input to the generated output; when a new call comes and is identical to a previous one, the cached value is returned.

API caches are UTF-8 JSON objects. Saves write a unique sibling file, flush and
sync it, then atomically replace the destination, so an interrupted write does not
truncate the previous cache. Failed writes leave the previous file intact and
remove the sibling file when cleanup can run; abrupt termination can leave an
unused `.tmp` sibling. This is not a backup or multi-process cache-merging mechanism:
use separate cache paths for independent clients/processes and reconfigure only
between requests.

A missing file starts an empty cache. An existing empty, malformed, non-UTF-8, or
non-object file raises an error instead of silently discarding cached responses.
Failed cache configuration disables caching, clears its in-memory entries, and
removes the client's save target. Preserve the damaged file, restore a verified
JSON object or choose a distinct new path, and call `set_api_cache(True, path)`
successfully before continuing. Starting a new cache can incur fresh API costs
and does not resume a previous simulation population.

### Config.ini

The library reads its packaged configuration, then the `config.ini` in the
working directory. Each model profile pairs `API_TYPE` with `MODEL`; a model
ID alone does not select a provider. See the [profile reference, examples and
upgrade instructions](./docs/guides/model-profiles.md).

Key configuration sections include:
- **[Models]**: Operation assignments (`TEXT`, `EMBEDDING`, optional `VISION` and `IMAGE_GENERATION`)
- **[Model:name]**: Provider, model ID or deployment, generation and request parameters
- **[Models.Requests]**: Timeout, retries, backoff, cache and the global concurrency limit
- **[ResultsExtractor.Models]**, etc.: Optional operation assignments for a particular component
- **[Simulation]**: Parallel execution, safety and `MAX_CONTENT_DISPLAY_LENGTH`
- **[Cognition]**: Memory management settings
- **[ActionGenerator]**: External action sampling, quality control, and correction
- **[WebGrounding]**: Webpage destination allowlist and SSRF safeguards
- **[Logging]**: Log level configuration

#### External action sampling

TinyPerson separates **choosing what to do** from **expressing or performing it**:

`persona + situation + history -> private distribution -> optional checks -> ActionSampler -> ordinary actions`

By default, the model proposes numbered behavioral instructions with probabilities.
When action verification and distribution checks are enabled, the checker
assesses every alternative before `ActionSampler` makes one external draw.
The actor then realizes only the selected instruction in its own style.
Distributions and draws remain technical records, never thoughts or episodic
history. Regeneration and repair retain the pending choice rather than rerolling.

```ini
[ActionGenerator]
ENABLE_QUALITY_CHECKS=False
ENABLE_ACTION_SAMPLING=True
ENABLE_DISTRIBUTION_CHECKS=True
SAMPLING_SEED=
```

An empty seed uses system entropy; an integer gives agents separate reproducible
streams. Inspect `person.action_generator.action_sampler.last_selection` for
the latest distribution and draw, and `last_distribution_diagnostics` on the
generator for rejected options. Persist records before the next turn if a
complete sampling audit is needed.

Set `ENABLE_ACTION_SAMPLING=False` to opt out before starting a turn. Factual
grounding remains available under the master verification switch. Sampling checkpoints retain the
generator, pending choice and RNG state; use a fresh simulation cache rather than
loading an older checkpoint without that state. Saving a resumable person
specification requires both memory and mental state.

The [action-sampling guide](./docs/guides/action-sampling.md) documents the schema,
configuration, three distinct checker mechanisms, bounded failures, serialization,
single-action mode and model-call costs. Model-estimated probabilities and more
diverse answers are not proof of human calibration; see the
[consolidated study](./studies/luna-migration.md).

#### Complete-turn grounding

TinyPerson checks factual turn grounding when both `[ActionGenerator]`
`ENABLE_QUALITY_CHECKS=True` and `ENABLE_GROUNDING_CHECKS=True`. The grounding
subflag defaults to true, but master verification defaults to false. When
enabled, before any action or cognitive-state commitment it checks the complete proposal against the original actor context
and incoming cognitive state. The checker returns typed defects for every
proposal field. A correction can replace only diagnosed string fields; every
other value, including supported opinions, remains unchanged. Corrections are
checked again against the original context, not treated as new simulated events.
Images are supplied as actual image inputs, using the configured vision model.
Inline image bytes are supplied once as image data, not duplicated as base64
text in the checking or repair context; a source pointer links each image to
its original position.

When a factual diagnosis targets the private `reasoning` audit, its repair also
receives literal source-location hints for quoted spans: exact matches and,
where available, nearby original lines. These are lookup aids, not factual
verdicts. Presence does not establish correct attribution, and absence can
reflect escaping or ordinary paraphrase. The complete original evidence remains
authoritative. These hints do not change checking, ordinary action/state repairs,
or selection-only checks, and cannot detect an otherwise missed quotation error.

When enabled, this normally adds **one model call per generated response** (a complete turn,
or one step in single-action mode). Single-action checking preserves the
distinction between private consideration and a delivered answer; it must not
turn THINK into TALK merely to make a false completion claim true. The native
actor prompt follows `enable_multi_action_output`: single-action responses
continue the same turn from committed history and describe state after that
one action, rather than claiming completion of a whole sequence. If regeneration or
direct correction is enabled, it permits at most `MAX_ATTEMPTS` field repairs,
each followed by another check (default: two repairs, at most five additional
calls). With both correction switches disabled it only checks and raises on
rejection. The native client's transport retries and API cache still apply.
`CONTINUE_ON_FAILURE` applies only to soft-quality scoring: grounding exhaustion
raises `tinytroupe.agent.turn_grounding.TurnGroundingError` before commitment,
with `proposed_turn` and `diagnostics` available for inspection. It does not
silently resample through TinyPerson's malformed-response retries.
An unchanged repair raises immediately: repeating the identical check is not
evidence that a rejected proposal was corrected, with or without API caching.
Goal repairs distinguish proposing a next step from completing an active duty.
An unresolved incoming goal remains pending unless explicitly retained elsewhere
in the proposed state; completed, withdrawn or historical-only tasks are not
automatically revived.
Oversized grounded turns are rejected rather than truncated into a different,
unchecked action sequence with a synthesized DONE.
When basic repetition prevention is enabled, repetitive nonterminal actions
also reject the whole turn before commitment, instead of replacing an approved
action with an unchecked DONE. Repeated explicit DONE actions remain valid.

For an unavailable recipient, the actor treats REACH_OUT as an attempt and
ends that turn before dependent TALK or SHOW actions. It waits for a later social
context to confirm accessibility, preserving the interaction as unfinished;
it does not invent an unknown full name or assume delivery succeeded.

Set `ENABLE_GROUNDING_CHECKS=False`, or
`person.action_generator.enable_grounding_checks = False`, to opt out explicitly.
The option is also accepted by the `ActionGenerator` constructor and is retained
in `ActionGenerator` serialization and TinyPerson specifications. Specifications
without generator settings use the configuration default. With action sampling
and master verification enabled, opting out of factual grounding retains the
private selected-choice consistency check. Setting `ENABLE_QUALITY_CHECKS=False`
disables all semantic checks and corrections, including that check, without
disabling schema, probability, action-sequence or sampled-primary-type validation.
The separate `enable_reasoning_step` audit controls an output field, not this
verification switch.

Pending work means explicitly active unfinished incoming work and unresolved
current requirements. Earlier historical requests are not automatically revived.
An obligation retained explicitly in context or attention is not considered
erased just because goals omits it; DONE alone does not preserve it. This is an
output-consistency policy, not a theory of human memory or a requirement to give
particular answers. Model-based checking is fallible: a successful check is not
scientific validation or proof that every semantic defect was detected.

`MAX_CONTENT_DISPLAY_LENGTH` shortens human-readable interaction output, not the
model-visible episodic memory. The selected memory window
(`EPISODIC_MEMORY_FIXED_PREFIX_LENGTH` and `EPISODIC_MEMORY_LOOKBACK_LENGTH`)
retains the full content of its events. Large documents can therefore increase
prompt size and cost. When a middle block actually falls outside this window,
the actor prompt includes an explicit memory-gap notice; a fully retained history
does not carry an omission warning.

The Investment Firm example uses a 100-event lookback for its finite meeting so
the final summary can retain earlier document-based answers. Global memory-window
defaults are unchanged.

Actor system instructions and turn-control cues are sent as plain text, without
an additional JSON-string wrapper. Structured stimulus objects are still encoded
as JSON, with image references resolved into multimodal content when present.
Multi-action turns must contain a nonempty sequence with exactly one final `DONE`.
Incomplete or malformed sequences are rejected before commitment and use the
existing bounded actor retry, rather than silently appending `DONE` and losing a
pending reply. An explicit `DONE` without public speech remains valid; this check
does not force answers or manufacture survey ratings.

Contextual semantic-memory retrieval uses a separate, bounded embedding query.
It includes the current cognitive state and short event previews, not repeated
historical cognitive states. Oversized queries are shortened with a warning to
fit the embedding endpoint; stored memories and the agent's document-reading
prompt remain complete.

Agent prompts also include the current cognitive state: time, location, context,
goals, attention, emotions, relevant semantic memories, and reachable contacts.
Removing a contact from accessibility also removes it from the prompt's social context.

The returned cognitive-state schema explicitly describes the state at the end of
the response's action sequence. An answered question is no longer unfinished work,
while genuinely pending tasks and durable goals remain. Attempting a tool action
does not establish that its external outcome succeeded; actual feedback is required.

After its bounded execution attempts fail, `TinyTool` gives the agent a text-only
failure observation and re-raises the original exception. Successful recovery and
unrecognized actions do not produce failure observations. Partial side effects
are not rolled back; a failure to store the observation is logged without
replacing the original tool error.

Structured response format identities and their schemas, including descriptions,
participate in API cache keys. Cached responses are not reused after a schema
change that retains the same Python class name, or between differently named
formats that share an identical schema.

For document consultation, agents use `LIST_DOCUMENTS`, then put an exact listed
document name in the `CONSULT` action's `content` field and leave `target` empty.
Missing documents produce explicit corrective feedback rather than a successful-read claim.

Models used by default:
- `[Models] TEXT=main` selects `[Model:main] MODEL=gpt-6-luna` for generation, evaluation and analysis.
- `[Models] EMBEDDING=embeddings` selects `[Model:embeddings] MODEL=text-embedding-3-small` for text similarity.

`REASONING_EFFORT=medium` is the shared default for `gpt-6-luna`.
[OpenAI's Luna model reference](https://developers.openai.com/api/docs/models/gpt-6-luna)
lists `none`, `low`, `medium`, `high`, `xhigh` and `max`. Higher effort may
increase latency and token usage; the maintained notebooks use `low` or `medium`.
`TIMEOUT=1200` gives large reasoning requests a
20-minute response-read budget per attempt; a response that arrives sooner
does not wait for that budget. This is not a wall-clock limit for the simulation:
`MAX_ATTEMPTS` and retry delays can extend total execution time. Set `TIMEOUT`
explicitly when a shorter response budget is appropriate.
The vision model also defaults to the main model unless
`VISION` is assigned a profile explicitly. When choosing a different model, select a
reasoning effort supported by its endpoint.

For a custom Azure chat deployment, keep the canonical model ID separate from
the name Azure routes to. For example, in your local `config.ini`:

```ini
[Model:main]
API_TYPE=azure
MODEL=gpt-6-luna
AZURE_CHAT_DEPLOYMENT=research-luna
REASONING_EFFORT=medium
```

Omit `AZURE_CHAT_DEPLOYMENT` if the deployment is named `gpt-6-luna`. The
override applies to text and vision calls using this profile, not to other
profiles or to embeddings.

Historical publication configurations retain their original model selections.
The library, repository-root and shared examples configurations all use
`medium`. Ordinary Product Brainstorming, Simple Chat, Interview with Customer
and Create Ad for Apartment explicitly select `low` in their setup cells;
the remaining maintained notebooks select `medium`. See the
[examples guide](./examples/README.md#reasoning-effort-profiles) for the scope,
including the behavior-correction variant, which retains `medium`.
The small latency pilot is documented
in the [consolidated study](./studies/luna-migration.md), not a quality-equivalence
guarantee.

OpenAI and Azure OpenAI use the context window of the selected model or
deployment; TinyTroupe does not truncate cloud requests to Ollama's `NUM_CTX`.
[GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) supports a
1,050,000-token window (up to 922,000 input and 128,000 output tokens).
`MAX_COMPLETION_TOKENS=128000` limits **output**, not the prompt. On Azure,
set `MODEL` to your [model deployment's](https://ai.azure.com/catalog/models/gpt-6-luna?publisher=openai)
name if it differs from the model ID. Existing study settings take precedence.

We provide an example of a `config.ini` file, [./examples/config.ini](./examples/config.ini), which you can use as a template for your own, or just modify to run the examples.

#### Webpage grounding security

Webpage grounding uses a **default-deny allowlist** to reduce server-side request
forgery (SSRF, CWE-918) risk. The shipped [`tinytroupe/config.ini`](./tinytroupe/config.ini)
contains these defaults:

```ini
[WebGrounding]
ENFORCE_SECURITY=True
ALLOWED_HOSTS=microsoft.com,www.microsoft.com,google.com,www.google.com,wikipedia.org,www.wikipedia.org,en.wikipedia.org,python.org,www.python.org,docs.python.org
ALLOW_LOCALHOST=False
ALLOW_PRIVATE_NETWORKS=False
```

All other hosts are denied. Allowlist entries do not bypass network-address
checks or imply that fetched content is trustworthy.

| Setting | Behavior |
|---------|----------|
| `ENFORCE_SECURITY` | Enables hostname and resolved-address restrictions. Defaults to `True`. |
| `ALLOWED_HOSTS` | Comma-separated exact hostnames or IP addresses. Defaults to the starter list above; an empty value denies all destinations. |
| `ALLOW_LOCALHOST` | Permits allowlisted destinations to resolve to IPv4/IPv6 loopback addresses. Defaults to `False`. |
| `ALLOW_PRIVATE_NETWORKS` | Permits allowlisted destinations to resolve to RFC 1918 private IPv4 or IPv6 unique-local addresses. Defaults to `False`. |

**Customizing the allowlist.** Defaults are read from the package's
`tinytroupe/config.ini`, then overridden by a `config.ini` in the current working
directory. An override replaces the entire `ALLOWED_HOSTS` value; it does not
append to the starter list. For example, this local configuration allows only
Python's documentation host, while retaining the default security restrictions:

```ini
[WebGrounding]
ALLOWED_HOSTS=docs.python.org
```

`ALLOWED_HOSTS` is a comma-separated list of exact hostnames or IP addresses, not
URLs or wildcard patterns. Subdomains and redirect destinations must be listed
separately. An empty `ALLOWED_HOSTS` denies all destinations. Allowlisting a
hostname does not permit it to resolve to prohibited addresses. Loopback
addresses require `ALLOW_LOCALHOST=True`; private-network addresses require
`ALLOW_PRIVATE_NETWORKS=True`.
These exceptions still require an allowlist entry. Other non-public addresses,
including link-local destinations, remain blocked while enforcement is enabled.
Known cloud platform endpoints `168.63.129.16` and `fd00:ec2::254` are also blocked,
even when private-network access is enabled.

The policy applies to constructor, explicit-add, and deserialization-triggered
webpage fetches. It checks DNS results at every redirect and connects directly
to a checked address, requiring TLS 1.2 or newer for HTTPS and preserving
certificate and hostname verification. Environment
HTTP proxies are not used. Requests have a 30-second socket timeout, at most
five redirects, and a 10 MiB response limit. Denied destinations raise
`PermissionError`; failed fetches are not marked as loaded.

For trusted environments only, `ENFORCE_SECURITY=False` disables the hostname and
network-address restrictions and logs a warning. **This reintroduces SSRF risk,
including access to internal services.** Only HTTP/HTTPS URLs without embedded
credentials are supported in either mode. These settings affect webpage
grounding, not OpenAI, Azure OpenAI, or Ollama connections.

Policy is application configuration, not part of serialized agent data. Only
trusted application code should change it. Programmatic equivalents are
`web_grounding_enforce_security`, `web_grounding_allowed_hosts` (a comma-separated
string), `web_grounding_allow_localhost`, and
`web_grounding_allow_private_networks`. Web-grounding examples using hosts outside
the starter list require an explicit allowlist before they can fetch content.

Set these values **before constructing a connector or loading an agent that
contains web URLs**, since those operations can immediately fetch pages. For
example, to add `learn.microsoft.com` without removing the current allowlist:

```python
from tinytroupe import config_manager
from tinytroupe.agent.grounding import WebPagesGroundingConnector

allowed_hosts = config_manager.get("web_grounding_allowed_hosts")
config_manager.update(
    "web_grounding_allowed_hosts", f"{allowed_hosts},learn.microsoft.com"
)
connector = WebPagesGroundingConnector(
    web_urls=["https://learn.microsoft.com/en-us/"]
)
```

**Troubleshooting.** A `PermissionError` mentioning `ALLOWED_HOSTS` means the
requested host, or a redirect destination, is not listed. Approve only the exact
hosts you intend to fetch. A `PermissionError` mentioning a prohibited address
means DNS resolved the host to a blocked destination; adding it to the allowlist
does not override that restriction. For intentional local development, allowlist
the local hostname or IP and enable `ALLOW_LOCALHOST=True` rather than disabling
all enforcement. Invalid URLs/configuration, HTTP errors, timeouts, and response
or redirect limits also raise errors rather than silently omitting content.

#### Programmatic Configuration Override

In addition to the static `config.ini` file, you can also override many configuration values programmatically using the `config_manager`. This is useful for dynamic configuration changes during runtime or for experiment-specific settings:

```python
from tinytroupe import config_manager

# Override configuration values programmatically
config_manager.update("action_generator_enable_quality_checks", True)
config_manager.update("action_generator_quality_threshold", 6)
```

This approach allows you to:
- **Experiment with different settings** without modifying configuration files
- **Apply configuration changes dynamically** during simulation execution
- **Override specific parameters** while keeping the rest of the configuration intact
- **Implement conditional configurations** based on runtime conditions

The programmatic overrides take precedence over the values in the `config.ini` file, allowing you to fine-tune behavior for specific use cases or experiments.

### Other Utilities

TinyTroupe provides additional utilities and conveniences not covered in detail above:
  
  - `TinyTool`: simulated tools that can be used by `TinyPerson`s.
  - `TinyStory`: helps you create and manage narratives told through simulations.
  - `TinyPersonValidator`: helps you validate the behavior of your `TinyPerson`s.
  - `ResultsExtractor` and `ResultsReducer`: extract and reduce the results of interactions between agents.
    For stated survey answers and justifications, extraction uses public speech, not private thoughts or
    interviewer examples; missing answers remain null or the requested missing-value marker. Explicit
    objectives can still request private thoughts or other action types. Check missing responses before
    computing population statistics rather than replacing them with inferred scores.
    The same evidence boundary applies to explanations of missing answers: `DONE` is a turn
    boundary, not public speech. Selected fields request their information even when the objective
    names only the main answer. By default, stated justifications retain the complete relevant
    public explanation, including conditions and qualifications; explicitly request a summary in
    the objective or field hints when needed. Summaries preserve material conditions on buying
    or using an option, not just its attractive features. An explicitly requested `THINK` action
    is distinct from a received `THOUGHT` stimulus. A generic private-thought request can
    extract supplied `THOUGHT` content without implying that the agent independently
    generated it.
    Short summaries also retain who expresses a hypothetical preference versus who
    actually decides or pays. Single-agent and world extraction inherit the objective
    and situation configured on the extractor when call arguments are omitted or
    `None`; an explicit string, including an empty string, overrides that default.
  - `TinyEnricher.enrich_content(..., min_length=...)`: optionally enforces a
    minimum Python `len` of returned text, including whitespace. An undersized
    response gets one revision with the measured deficit; a second undersized
    response raises. The Word processor uses this for its fivefold expansion
    requirement before export. Without `min_length`, enrichment uses one call.
    A length check is not a factual-quality guarantee.
  - `ArtifactExporter`: export simulation artifacts (documents, data) to files.
    DOCX export of Markdown (`markdown` or `md`) preserves pipe tables as native,
    editable Word tables. Plain-text (`text` or `txt`) inputs retain their
    existing handling without table parsing.
  - `TinyPerson.save_specification(..., include_memory=True)` preserves episodic
    events when the specification is reloaded with `TinyPerson.load_specification`.
    Event kinds such as `stimulus` and `action` remain ordinary data; they are not
    serialized class names. Include `include_mental_state=True` to save the
    current mental state as well.
  - Mental faculties (`TinyToolUse`, `FilesAndWebGroundingFaculty`): extend agent capabilities with tool use and grounding.
  - ... and more ...
  
In general, elements that represent simulated entities or complementary mechanisms are prefixed with `Tiny`, while those that are more infrastructural are not. This emphasizes the simulated nature of the elements that are part of the simulation itself.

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
  - **Demonstrations:** If you'd like to demonstrate a new scenario, please design it preferably as a new Jupyter notebook within `examples/`.
  - **Microsoft:** If you are implementing anything that is Microsoft-specific and non-confidential, please put it under a `.../microsoft/` folder.

## Acknowledgements

TinyTroupe started as an internal Microsoft hackathon project, and expanded over time. The TinyTroupe core team currently consists of:
  - Paulo Salem (TinyTroupe's creator and current lead)
  - Christopher Olsen (Engineering/Science)
  - Yi Ding (Product Management)
  - Prerit Saxena (Engineering/Science)
  
Current advisors:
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
