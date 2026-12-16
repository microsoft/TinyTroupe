# TinyTroupe in pictures

[📺 TV ads](#which-tv-ad-won) · [🏦 Customer interview](#what-would-the-banker-change-first) · [💡 Brainstorming](#who-had-the-idea) · [📚 Storytellers](#does-the-winner-depend-on-how-you-count) · [🍅 Gazpacho](#what-did-the-averages-hide) · [🛒 Shelf Test](#put-the-study-inside-an-app)

Each pair shows **one saved experiment**. Open the notebook to see how it ran,
or ask your assistant to open the [Studio recording](../docs/guides/studio.md#studio-home-one-project-many-studies)
to trace a finding back to a participant’s words. Select any screenshot to enlarge it.

## Which TV ad won?

Thirty simulated shoppers had a broken television to replace. They saw three ads.
**Why are there only two bars in the notebook?**

| 📓 [Jupyter · Count the votes](notebooks/Advertisement%20for%20TV.ipynb) | 🎭 Studio · Compare all three ads |
|---|---|
| [![Jupyter shows the vote counts for ad 3 and ad 2, with a horizontal bar chart.](../docs/screenshots/tv-ads-notebook.png)](../docs/screenshots/tv-ads-notebook.png) | [![Studio shows 19 votes for Wayfair, 11 for Samsung and zero for LG, with each ballot below.](../docs/screenshots/tv-ads-studio.png)](../docs/screenshots/tv-ads-studio.png) |

The notebook tallies the choices it received: **19 for Wayfair** (ad 3) and
**11 for Samsung** (ad 2). Studio also shows the third option: **LG received
zero votes**. A vote isn’t a purchase. Steven picked Wayfair but still wanted
to know the total price and return terms.

💬 **Ask your assistant:** “Open the TV advertisement recording in Studio. Show me Steven’s answer beside the ad he chose. What did the ad leave unanswered?”

## What would the banker change first?

Rafael, a simulated bank executive, is under pressure to keep up with fintechs.
The interviewer asks him to elaborate. Watch how the conversation moves from
competitors’ speed to a decision the bank could make.

| 📓 [Jupyter · Follow the exchange](notebooks/Interview%20with%20Customer.ipynb) | 🎭 Studio · Match each question to its answer |
|---|---|
| [![Jupyter shows the question about fintechs and Rafael’s separate THINK, TALK and DONE actions.](../docs/screenshots/customer-interview-notebook.png)](../docs/screenshots/customer-interview-notebook.png) | [![Studio pairs two interview questions with excerpts from Rafael’s spoken replies and links to the full turns.](../docs/screenshots/customer-interview-studio.png)](../docs/screenshots/customer-interview-studio.png) |

🔎 **Read the `TALK` action.** The notebook also shows Rafael’s simulated private
thoughts. The interviewer heard only his spoken answer. In Studio, **Read source
turn** expands the excerpt so you can check what the summary left out.

💬 **Ask your assistant:** “In the customer interview, follow Rafael’s answers from the fintech comparison to his proposal. Which work would he put on hold?”

## Who had the idea?

An architect, a data scientist and a neurologist brainstorm features for Word.
Lisa Carter proposes keeping a document’s claims connected to their sources.

| 📓 [Jupyter · Watch the group start](notebooks/Product%20Brainstorming.ipynb) | 🎭 Studio · Trace Lisa’s proposal |
|---|---|
| [![Jupyter shows the first of four discussion rounds and Lisa Carter’s proposal for an evidence-linked workspace.](../docs/screenshots/product-brainstorming-notebook.png)](../docs/screenshots/product-brainstorming-notebook.png) | [![Studio opens Lisa’s spoken excerpt at turn t1, with its source at cell 7, output 2.](../docs/screenshots/product-brainstorming-studio.png)](../docs/screenshots/product-brainstorming-studio.png) |

**Compare Lisa’s first and last contributions.** In `t1` she describes her own
idea. In `t8` she brings together three proposals. The shared workspace in the
summary is a synthesis, not a fourth proposal that someone voted for.

💬 **Ask your assistant:** “Open Product Brainstorming in Studio. Show me one idea that changed as the group discussed it. Who added what?”

## Does the winner depend on how you count?

Parents ranked four AI storytelling products and a fifth option: **no AI
storyteller**. A first-place ranking earned four points, second place earned
three, and so on down to zero.

| 📓 [Jupyter · Add up ranking points](notebooks/AI-enabled%20Children%20Storytelling%20Market%20Research.ipynb) | 🎭 Studio · Check first choices too |
|---|---|
| [![Notebook charts compare ranking points for five options. Option C leads in both groups.](../docs/screenshots/storytelling-devices-notebook.png)](../docs/screenshots/storytelling-devices-notebook.png) | [![Studio names the options and shows the illustrated app and no AI tied at 19 simulated first choices each.](../docs/screenshots/storytelling-devices-studio.png)](../docs/screenshots/storytelling-devices-studio.png) |

The **illustrated app** led on points in both groups. Count only first choices
and it tied with **no AI** among simulated parents, 19 each. The **illustrated
device** led the separate human survey with 16. Two of 50 simulated rankings
were missing. Neither was a vote against AI.

💬 **Ask your assistant:** “In the storytelling study, why did Jordan put the illustrated app first and Caleb put it last? Find the passages about access to a phone or tablet.”

## What did the averages hide?

Would shoppers buy bottled gazpacho? On a five-point scale, the averages were
**2.64 for simulated shoppers** and **2.86 for survey respondents**. Now look at
the rightmost bars.

| 📓 [Jupyter · Plot the distributions](notebooks/Bottled%20Gazpacho%20Market%20Research.ipynb) | 🎭 Studio · Inspect the gaps |
|---|---|
| [![Notebook chart compares purchase-intent ratings from the simulation and survey on the same scale.](../docs/screenshots/gazpacho-notebook.png)](../docs/screenshots/gazpacho-notebook.png) | [![Studio shows all five ratings and the difference in percentage points for each, including zero simulated ratings of 5.](../docs/screenshots/gazpacho-studio.png)](../docs/screenshots/gazpacho-studio.png) |

**No simulated shopper chose 5; seven survey respondents did.** The largest
gap was actually at **2**: 18 of 50 simulated shoppers versus 9 of 50 people
in the survey. These are stated intentions in separate groups, not purchases.

💬 **Ask your assistant:** “Open the recorded gazpacho study. Jeffrey gave it a 4 and Denise a 2. What did each say about cold soup?”

[Follow Jeffrey’s answer back to its source](../docs/guides/studio.md#a-study-in-the-assistant-side-pane) · [Download the separate Studio report with new shoppers](studio/bottled_gazpacho/report.html)

## Put the study inside an app

**Shelf Test** uses those same saved ratings. Switch from **Certain only** to
**Likely or certain** and the comparison changes from 0 versus 7 to **12 versus
17**. The people and their answers stayed the same. You changed the question
you asked of the data.

[![Shelf Test shows the saved comparison on the left and a bottle label and price selector for a new interview on the right.](../docs/screenshots/shelf-test.png)](../docs/screenshots/shelf-test.png)

The label and price controls prepare a **new** question for Lisa. They never
change the old chart. You can review the question without calling a model;
only an approved interview generates a new response.

[🍅 Explore Shelf Test](apps/README.md#shelf-test) · [Read the Python program](apps/shelf_test/app.py)

---

[All examples](README.md) · [📓 Notebook catalog](notebooks/README.md#find-an-example) · [🎭 Studio studies](studio/) · [🛒 Apps](apps/)
