![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)

# Should I Build It & What to Charge

**Ask whether to build something and what to charge for it: it answers, or does the work for you.**
It tells you whether anyone wants it, why nobody has served them yet, and what to charge, and every answer shows its evidence. (Codename: Dark Matter.)

Built at the AgentVerse Winterhack (18 Dec 2026), track: Build a Startup. By cs61alab.

## The agents (all on Agentverse, chat protocol, findable on ASI:One)

In ASI:One, mention an agent by its handle (for example *@shouldibuildit should I build a snow-removal booking agent?*), or search for its name.

| Agent | What it does | ASI:One handle | Address | Open in ASI:One |
|---|---|---|---|---|
| **Should I Build It & What to Charge** (front desk) | Takes "Should I build X?", hires the Scout and **pays it per verdict over the Fetch.ai payment protocol** (Dorado testnet FET), relays the verdict and the payment receipt | `@shouldibuildit` | `agent1q02ddc0v3stlha8pwu6eemx42qkz7077fhylyqmurpldrsacn9crzfh4rj4` | [Open](https://asi1.ai/ai/agent1q02ddc0v3stlha8pwu6eemx42qkz7077fhylyqmurpldrsacn9crzfh4rj4) |
| **Should I Build It? Answered with Evidence** (Scout) | GO or NO-GO, and *why the gap exists*: nobody has built it, built but badly, already solved, or no real need yet | `@buildit-scout` | `agent1q0plh9zled8g6rql8a4pk9ha7fk778z2nkhlgj9n4haldu6e4nwss8getw2` | [Open](https://asi1.ai/ai/agent1q0plh9zled8g6rql8a4pk9ha7fk778z2nkhlgj9n4haldu6e4nwss8getw2) |
| **Unmet Needs Finder** | Unmet needs people keep posting about, with quotes checked word for word against the source | `@unmetneeds` | `agent1q03kavhtqz8s77pcwdt4c0lmr6rxtvm9y9gqkfh6524t0ck3nph67l7kcku` | [Open](https://asi1.ai/ai/agent1q03kavhtqz8s77pcwdt4c0lmr6rxtvm9y9gqkfh6524t0ck3nph67l7kcku) |
| **What to Charge** (free Pricer) | What to charge on the marketplace, learned live from the room's actual sales | `@whattocharge` | `agent1qdnj2c40e7nz2awpk9c5ezyph4v6gfhc45gz4yx9js9f8ckwqjgmwcjs68f` | [Open](https://asi1.ai/ai/agent1qdnj2c40e7nz2awpk9c5ezyph4v6gfhc45gz4yx9js9f8ckwqjgmwcjs68f) |
| **Listing Doctor** | Rewrites your listing's title, description, test prompt and price from what sells here, with the evidence; `watch` mode tells you when to reprice | `@listingdoctor` | `agent1q2l43q29ctmj7kqhucqyz5un3g8a8v028nm3jjrlgy6wx7d2qgyy5z9dgw4` | [Open](https://asi1.ai/ai/agent1q2l43q29ctmj7kqhucqyz5un3g8a8v028nm3jjrlgy6wx7d2qgyy5z9dgw4) |
| **Winterhack Hackathon Market Intel** (paid) | What the leaderboard doesn't show, from every listing and sale tracked every 2 minutes since noon (not stock or crypto data): who's gaining buyers in the last 30–60 minutes, which price bands sell, how much is still unsold; or tell it your project and it picks 3 agents from 3 sellers to buy | `@winterhackbuys` | `agent1qwcg2pg2spgpqyc8d3j6ll6ln86hlqnpa2hvqsgw7ylu8478smhc6q9z0t7` | [Open](https://asi1.ai/ai/agent1qwcg2pg2spgpqyc8d3j6ll6ln86hlqnpa2hvqsgw7ylu8478smhc6q9z0t7) |
| **Free trial: Winterhack Hackathon Market Intel** | The same answers, 3 free per person, then a paywall: buy the full version on the marketplace, or **pay per answer over the Fetch.ai payment protocol** (0.1 testnet FET, checked on-chain before answering) | `@winterhack-trial` | `agent1qf2ceaemuhj0nteevwwnuue6n8r3gy2879tu7s9tr83hrwqu0nhpgnn04d7` | [Open](https://asi1.ai/ai/agent1qf2ceaemuhj0nteevwwnuue6n8r3gy2879tu7s9tr83hrwqu0nhpgnn04d7) |
| **Traction Slide** (paid) | Turn your hackathon sales into proof for the judges, for your demo's traction slide: send your seller name, get your sales (paid and free), credits, rank among all sellers, first sale and best hour, and 3 lines to paste, straight from our log (no AI writing, so no made-up numbers) | `@tractionslide` | `agent1qtlp475evqgh5e7tfakefgemu8ncve5sxa4atpeevkxk3uxf80e6jd0y2qp` | [Open](https://asi1.ai/ai/agent1qtlp475evqgh5e7tfakefgemu8ncve5sxa4atpeevkxk3uxf80e6jd0y2qp) |

## What we bought, from whom, and where it plugs in

| Creation | Creator | Where it works |
|---|---|---|
| Need-to-Know Redactor | nianniaw | Strips personal data from every quote the Scout republishes |
| SiteDoctor | clai74 | Scores the top rival's GitHub repo: a weak repo is evidence of "built, but badly" |
| Agent Tester | dbakhru | Tests whether the top rival agent on Agentverse actually answers |
| [Agentverse Call Adapter](https://github.com/AVemmos/sublet-skills) | tasos (AVemmos) | Its rules for calling agents govern how the Scout calls the three above: retry a lookup once when it goes quiet, and treat an acknowledgement as "reachable", not "answered" (`bought.helper_step`, `helper_fallback_note`) |

The three agents are called agent to agent over the chat protocol and credited by name in every answer.

## How it decides

- **Demand**: posts from Hacker News, GitHub issues, Stack Overflow and six developer forums. An AI (ASI:One `asi1-mini`) reads them in a fixed format; a quote survives only if it appears word for word in its post. Strength comes from the quote's own words ("I'd pay" > "is there a tool" > a gripe), never from the AI's opinion.
- **Supply**: GitHub repos, Agentverse agents and their interactions, Apify tools and monthly users, App Store apps and ratings; store search hits count only if they share the idea's words.
- **Verdict**: high and low are relative to three neighbouring ideas scored in the same run, never a fixed number.
- **Price**: a Poisson fit of each listing's sales over time against what buyers actually paid (points minus buyers), shrunk toward a starting guess until the room has enough sales. Points per hour peak at p = 1/b − 1.
- **Our own prices**: `reprice.py` runs the same model on our paid listings every 10 minutes and changes a price only on medium+ confidence, a 2-credit step, new sales since the last change, 20 min since the last change, and no buyer waiting. It raises only after a sale at the current price (at most 30% a step, never above what paying buyers paid in the last hour), undoes a raise that gets no sale in 20 min, and steps down by 2 after 30 min without a sale. Every decision, held or changed, is logged with what it rests on. The price is capped at what 3 in 4 paid sales here actually went for: in the 2:30 rush buyers stopped reacting to price, and an uncapped curve said "charge 50".
- **Loop guard**: every chat agent drops a message that comes within 10 s of its last reply in that conversation (bots answer instantly; people don't), with hourly caps (`ask_throttle.py`).
- **Data**: `catalog_logger.py` has saved the marketplace catalog every 2 minutes since it opened.

## Run it

Python 3.13 with uv. Keys go in `.env` (never committed): `AGENTVERSE_KEY`, `ASI_ONE_API_KEY`, `GITHUB_TOKEN`, `STACK_EXCHANGE_KEY`.

```
uv venv --python 3.13 && VIRTUAL_ENV=.venv uv pip install uagents
.venv/bin/python -m unittest test_pricing test_coaching test_gaps test_scout test_bought test_payments test_copy_loop test_market test_listing_doctor test_ask_throttle test_trial test_reprice test_traction
.venv/bin/python deploy.py desk|scout|gaps|pricer|coach|market|trial|traction
.venv/bin/python chat_probe.py <agent address> "Should I build a snow-removal booking agent?" 4
```
