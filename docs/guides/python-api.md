# Python API guide

TinyTroupe provides two key abstractions:
  - `TinyPerson`, the *agents* that have personality, receive stimuli and act upon them.
  - `TinyWorld`, the *environment* in which the agents exist and interact.

Use [model profiles](model-profiles.md) in `config.ini` to choose
which backend handles each operation in Python, notebooks and Studio. Alongside
OpenAI (the default), Azure OpenAI and Ollama, TinyTroupe supports
[OpenRouter](openrouter.md) and [GitHub Copilot CLI](copilot.md).

For a small working application, see [Shelf Test](../../examples/apps/). For a
simulation in a study folder, see the [shift handoff](../../examples/studio/shift_handoff/).
The sections below cover persona definitions, group interactions, extraction and validation.
Relative paths to example data assume the repository root as the working directory.
Unlike the model-free handoff setup, operations such as `listen_and_act` and `generate_people` can call the configured providers.
For caching, model settings and grounded inputs, see the [runtime reference](runtime-configuration.md).

## TinyPerson

A `TinyPerson` is a simulated person with specific personality traits, interests, and goals. As each such simulated agent progresses through its life, it receives stimuli from the environment and acts upon them. The stimuli are received through the `listen`, `see` and other similar methods, and the actions are performed through the `act` method. Convenience methods like `listen_and_act` are also provided.


Each such agent contains a lot of unique details, which is the source of its realistic behavior. This, however, means that it takes significant effort to specify an agent manually. Hence, for convenience, `TinyTroupe` provides some easier ways to get started or generate new agents.

To begin with, `tinytroupe.examples` contains some pre-defined agent builders that you can use. For example, `tinytroupe.examples.create_lisa_the_data_scientist` creates a `TinyPerson` that represents a data scientist called Lisa. You can use it as follows:

```python
from tinytroupe.examples import create_lisa_the_data_scientist

lisa = create_lisa_the_data_scientist() # instantiate a Lisa from the example builder
lisa.listen_and_act("Tell me about your life.")
```

To see how to define your own agents from scratch, you can check Lisa's source. You'll see there are two ways. One is by loading an agent specification file, such as [examples/agents/Lisa.agent.json](../../examples/agents/Lisa.agent.json):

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

### Fragments

`TinyPerson`s can also be further enriched via **fragments**, which are sub-specifications that can be added to the main specification. This is useful to reuse common parts across different agents. For example, the following fragment can be used to specify love of travel ([examples/fragments/travel_enthusiast.agent.fragment.json](../../examples/fragments/travel_enthusiast.agent.fragment.json)):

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

## TinyPersonFactory

`TinyPersonFactory` provides a powerful way to generate agents using LLMs, which is especially useful for creating diverse populations for market research or other simulation scenarios.

Population sampling and action sampling are separate mechanisms. The factory
constructs people from supplied population requirements and sampled traits;
[external action sampling](runtime-configuration.md#external-action-sampling) selects behavior for an
already-defined person. Neither mechanism guarantees empirical calibration.
The [Luna study](../../studies/luna-migration.md) records the findings and known
limitations without mixing experimental history into this API reference.

Put cohort eligibility into the factory's sampling description **before planning**.
Adding “parent of young children” only to `generate_people(agent_particularities=...)`
does not recondition an already drawn national-adult age distribution.
Numeric intervals are uniform draws, not merely possible-value bounds: use
weighted, appropriately narrow strata for skewed variables and preserve the
small mass of rare tails. See the [population-sampling guide](population-sampling.md).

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
    demography_description_or_file_path="./examples/information/populations/usa.json",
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

## TinyWorld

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

## Interactive Agent Exploration

TinyTroupe provides a Jupyter widget for interactive conversations with agents, which is useful for exploring agent behavior and debugging:

```python
from tinytroupe.ui import AgentChatJupyterWidget

chat_interface = AgentChatJupyterWidget(people)  # pass a list of agents
chat_interface.display()
```

This displays a chat interface with a dropdown to select agents and send messages interactively.

## Population Profiling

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

## Presentation pipelines

Optional [presentation pipelines](presentation.md) filter, translate,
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

## Cost Tracking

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

## Action Quality Control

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

## Empirical Validation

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

## Other Utilities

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
