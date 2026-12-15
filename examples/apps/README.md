# 🍅 Apps

[All examples](../) · [🖼️ Visual gallery](../gallery.md#put-the-study-inside-an-app) · [Notebooks](../notebooks/) · [Studio studies](../studio/)

## Shelf Test

How much does the definition of *interested* matter? Switch between **Likely or
certain** and **Certain only** to compare the saved ratings of 50 simulated
shoppers and 50 human survey respondents. These are stated intentions, not sales.

![Shelf Test compares recorded ratings alongside a separate interview designer.](../../docs/screenshots/shelf-test.png)

💬 Ask your assistant:

> Open the Shelf Test example locally. Change the price and front label,
> then show me the question Lisa would receive. Stop before running the interview.

The [Python application](shelf_test/app.py) serves a [browser interface](shelf_test/index.html)
on your own machine. It needs a matching [TinyTroupe installation](../../README.md#installation).
From this folder, `python shelf_test/app.py` prints the local address. The app
reads the current directory's `config.ini` if present. Stop it with Ctrl+C.

Changing the pitch never changes the [recorded responses](<../notebooks/Bottled Gazpacho Market Research.ipynb>).
Only **Approve & run once** asks a fresh simulated persona a question. Check
the provider and cost before approving. The app allows one interview per launch,
with at most 12 uncached attempts, or fewer if configured. The answer stays
in memory until the app closes. One reply does not establish a price effect.
