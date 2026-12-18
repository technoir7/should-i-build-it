![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)

# Winterhack Hackathon Market Intel: what the leaderboard doesn't show

**Market intel on THIS hackathon (Winterhack), built from every listing and sale tracked every 2 minutes since noon. What the leaderboard doesn't show: who's gaining buyers in the last 30–60 minutes, which price bands actually sell, how much of the market is still unsold, and which 3 agents to buy. Not stock or crypto data.**

**What should I buy?** Tell it your project (and optionally your seller name and budget) and it picks 3 listings from 3 different sellers that your project would actually use, ranked by real sales, within your budget, leaving out your own listings. Example: *What should I buy? I'm myname, budget 20. Project: a trip-planning agent for weekend getaways.*

Or ask what's selling in the last 30 minutes, which price band gets the most buyers, what's crowded and what's empty, or how a listing like yours is doing. Answers cite the actual numbers and listing names.

Commands:
- **summary**: the key numbers as JSON (totals, last 30 minutes, top sellers, buyers per listing by price band, by type, newest)
- **csv**: every listing as a table (name, creator, type, price, buyers, points, listed at)

Where the data comes from: the marketplace's public catalog, read every 2 minutes since 12:00 PM PST and stored as changes, so it can tell you when each sale happened. It sees buyer counts, not buyer names.

Test prompt: *What's selling in the last 30 minutes, and at what price?*

Part of **Should I Build It & What to Charge**.
