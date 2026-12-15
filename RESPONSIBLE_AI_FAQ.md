# TinyTroupe: Responsible AI FAQ

## What is TinyTroupe?

*TinyTroupe* is an experimental Python library for **simulating** people with
specified personalities, interests and goals. Language models generate the
behavior of `TinyPerson` agents in `TinyWorld` environments. These simulations
help researchers explore hypotheses; they are not observations of real people.

In Studio, an assistant helps the researcher plan and operate a study. It must
not invent participant responses. Asking about recorded evidence is different
from interviewing a simulated participant: a new interview uses a model and
creates new material, not evidence from the original run. Even plausible
responses can be inaccurate, stereotyped or inappropriate.

Review programs and provider routes before approving model work. Usage limits
are optional and do not guarantee a spending cap. Minimize personal data and
review what each provider receives. Optional private bundles include source,
inputs and potentially sensitive participant state. They are not encrypted;
protect the workspace and share only reviewed exports.

TinyTroupe's approach is programmatic: simulations are specified as Python programs using TinyTroupe elements, and then executed. Inputs to the simulation include
the description of personas (e.g., age, nationality, location, interests, job, etc.) and conversations (e.g., the programmer can "talk" to agents). Outputs
include the thoughts and words of agents, as well as structured extractions from those (e.g., a summary of the conversations).

## What can TinyTroupe do?

TinyTroupe itself is _not_ an Artificial Intelligence (AI) or Machine Learning (ML) model. It uses configured model providers, which may be local or remote. TinyTroupe provides elements mainly to:
  
  - simulate agent personas, including their thoughts and words;
  - simulate environments in which agents interact;
  - extract structured output from simulations for downstream use (e.g., JSON);
  - enrich simulation artifacts to make them more realistic;
  - provide help with storytelling to make the simulation more interesting.

## What is/are TinyTroupe’s intended use(s)?

TinyTroupe is intended for:
  - analysis of artificial human behavior through simulation;
  - generation of synthetic artifacts through simulation;
  - supplement, rather than replace, human insight generation;
  - allow the research of various possibilities of computational cognitive architectures, which might or might not reflect actual human cognition.
  
TinyTroupe IS NOT intended for:
  - deploying simulated participants directly as end-user assistants. Researcher-operated interviews are experimental. Programmers using TinyTroupe in products must provide their own responsible AI safeguards.
  - policy or any consequential decision making. Rather, any decision made using TinyTroupe simulations should consider that the simulation results might not reflect reality and as such must be used very carefully for anything that has real world impact.

## How was TinyTroupe evaluated? What metrics are used to measure performance?

TinyTroupe was evaluated through various use cases, part of which are provided as examples in the library. It is suitable to use under those scenarios to the extent that
the demonstrations show. Anything beyond that remains research and experimental work. Extensive unit and scenario testing are also part of the library.


## What are the limitations of TinyTroupe? How can users minimize the impact of TinyTroupe’s limitations when using the system?

TinyTroupe HAS NOT being shown to match real human behavior, and therefore any such possibility reamains mere research or experimental investigation.
Though not observed in our various tests, TinyTroupe HAS the theoretical potential of generating output that can be considered malicious. The reason for this is that
one important theoretical use case for TinyTroupe is the validation of **other** AI systems against such malicious outputs, so it nothing restricts it from simulating
bad actors. THEREFORE, programmers using TinyTroupe to create their own products or service on top of it MUST provide their own Responsible AI safeguards,
since TinyTroupe itself is not designed to constrain outputs in this manner. This is THE SAME CASE for any other foundational LLM library such as LangChain or Semantic Kernel,
which, just like TinyTroupe, are mere TOOLS that should be used with care.

## What operational factors and settings allow for effective and responsible use of TinyTroupe?

TinyTroupe can be used responsibly by:
  - using external model APIs that themselves provide safety mechanisms (e.g., Azure OpenAI provide extensive resources to that end).
  - providing suitable persona descriptions (i.e., non-malicious personas);
  - do not induce simulation stories or agent behavior for the generation of malicious content. If this is done, be fully aware that THE ONLY allowed use for that is the validadion of other AI
    systems agains such undesirable outputs.
  - DO NOT allowing simulations to control real-world mechanisms, unless appropriate damange control mechanisms are in place to prevent actual harm from happening.
  - if you use TinyTroupe to power your own product or service, YOU MUST provide your own Responsible AI safeguards, such as output verification.