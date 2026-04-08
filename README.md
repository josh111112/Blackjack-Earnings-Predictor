<div align="center">

# 🎰 Casino Earnings Predictor

### *Should you take that casino bonus? Let the math decide.*

[![Python](https://img.shields.io/badge/Python-3.8+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue?style=for-the-badge)](LICENSE)
[![Blackjack](https://img.shields.io/badge/Game-Blackjack-darkgreen?style=for-the-badge&logo=data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI+PHRleHQgeT0iMTgiIGZvbnQtc2l6ZT0iMTgiPjE2PC90ZXh0Pjwvc3ZnPg==)](https://en.wikipedia.org/wiki/Blackjack)

**Monte Carlo simulations for blackjack bonus playthroughs & bankroll management.**
<br>
Analyze wagering requirements, estimate bust probabilities, and find out if a promotion is a goldmine — or a trap.

---

</div>

> [!CAUTION]
> **I am not advocating for gambling.** This tool does not guarantee profits. It is simply a mathematical tool to help you make informed decisions about whether or not to take advantage of casino bonus promotions.

<br>

## 📑 Table of Contents

- [The Problem](#-the-problem)
- [Key Insight: Not All Bonuses Are Worth It](#-key-insight-not-all-bonuses-are-worth-it)
- [A Bonus Worth Taking](#-a-bonus-worth-taking)
- [Understanding Expected Value](#-understanding-expected-value)
- [Bankroll Simulation](#-bankroll-simulation-simulate_bankrollpy)
- [Getting Started](#-getting-started)
- [Acknowledgements & License](#-acknowledgements--license)

<br>

## 🎯 The Problem

Many online casinos offer promotions like *"50% deposit match up to $250"* — sounds great, right? But there's always a catch.

These bonuses come with **wagering requirements** that must be met before you can withdraw *anything* — not just the bonus, but your original deposit too.

| Term | What It Means |
|---|---|
| **Wagering Requirement** | A multiplier on the bonus (e.g., 10x) you must bet through before withdrawing |
| **Game Contribution** | Blackjack often only counts for **10–20%** of the requirement |
| **Effective Wager Target** | The *actual* amount you must wager: `bonus × multiplier ÷ contribution %` |

> **Example:** You deposit **$500**, receive a **$250** bonus with a **10x** requirement, and blackjack counts as **20%**.
> Your effective wager target is `$250 × 10 ÷ 0.20` = **$12,500** — not $2,500.

> [!NOTE]
> Deck penetration defaults to 100% (6 decks) because online blackjack shoes are typically shuffled every hand.

<br>

---

<br>

## 🚨 Key Insight: Not All Bonuses Are Worth It

This is arguably the most important thing this tool reveals. **Some promotions are mathematically terrible**, and you'd never know without running the numbers.

### Case Study: BetMGM — 100% Match up to $1,000

**The offer:** 100% deposit match, 15x wagering requirement, blackjack counts for 10%.
**Effective wager target:** `$1,000 × 15 ÷ 0.10` = **$150,000** 😳

<details>
<summary>📋 <strong>Simulation Command</strong></summary>

```bash
python simulate_playthrough.py \
  --bankroll=2025 \
  --deposit=1000 \
  --wager-target=150000 \
  --no-surrender \
  --plot \
  --cores=-1 \
  --sessions=1000 \
  --bet-size=10
```

</details>

<br>

#### With $10 Bets

![BetMGM Simulation — $10 Bets](images/graph3.png)

The numbers paint a grim picture:

| Metric | Value |
|---|---|
| 🔴 Bust Rate | ~20% |
| ⏱️ Avg. Hands to Clear | ~13,000 (~73 hours) |
| 📉 Walk Away with a Loss | 34% |
| 💵 Avg. Profit/hr (if you survive) | ~$7/hr |

> For ~73 hours of grinding blackjack, the survivors earn a whopping **$7/hour**. You'd make more flipping burgers.

<br>

#### "Just increase the bet size!" — Here's what happens:

![BetMGM Simulation — $25 Bets](images/graph4.png)

Now the bust rate skyrockets to **81.4%**. But paradoxically, the **Expected Value is +$735**. How?

<br>

## 🧠 Understanding Expected Value

With the $25 bet on the BetMGM offer, there are only two outcomes:

| Outcome | Probability | Result | Weighted Value |
|---|:---:|---|---:|
| 🔴 **Bust** — lose your $1,000 deposit | 81.4% | −$1,000 | −$814.00 |
| 🟢 **Clear** — walk away with massive profit | 18.6% | +$8,328 | +$1,549.05 |
| | | **Total EV** | **+$735.05** |

> [!IMPORTANT]
> **What does this mean?**
> If you only have $1,000 to your name — **don't take this bet**. There's an 81.4% chance you go broke.
>
> But if you were a billionaire who could play this exact promo 1,000 times? You'd walk away rich. EV only matters when you can survive the variance.

<br>

---

<br>

## ✅ A Bonus Worth Taking

Not all bonuses are traps. Here's a promotion that actually makes sense.

### Case Study: Hard Rock Casino — 50% Match up to $250

**The offer:** 50% deposit match, 1x wagering requirement, blackjack counts for 20%.
**Effective wager target:** `$250 × 1 ÷ 0.20` = **$1,250** — very reasonable!

**Setup:** Deposited $500, received $250 bonus → **$750 bankroll**.

<br>

#### With $25 Bets

<details>
<summary>📋 <strong>Simulation Command</strong></summary>

```bash
python simulate_playthrough.py \
  --bankroll=750 \
  --deposit=500 \
  --wager-target=1250 \
  --sessions=10000 \
  --no-surrender \
  --plot \
  --bet-size=25
```

</details>

![Hard Rock Simulation — $25 Bets](images/graph1.png)

<br>

#### With $10 Bets

<details>
<summary>📋 <strong>Simulation Command</strong></summary>

```bash
python simulate_playthrough.py \
  --bankroll=750 \
  --deposit=500 \
  --wager-target=1250 \
  --sessions=10000 \
  --no-surrender \
  --plot \
  --bet-size=10
```

</details>

![Hard Rock Simulation — $10 Bets](images/graph2.png)

> **Takeaway:** Smaller bets = lower variance. You're less likely to bust, but you'll spend more time at the table. It's a risk vs. time tradeoff.

<br>

---

<br>

## 💰 Bankroll Simulation (`simulate_bankroll.py`)

A separate tool for a different scenario: **free casino credits with no wagering requirement**.

Some casinos give you free credits that must be played through — but you can withdraw the winnings. The question is: *should you withdraw immediately, or keep playing?*

### Strategy Comparison: Withdraw Immediately vs. Churn

#### Withdraw Immediately (100,000 sessions)

<details>
<summary>📋 <strong>Simulation Command</strong></summary>

```bash
python simulate_bankroll.py \
  --deposit=0 \
  --bankroll=500 \
  --cores=-1 \
  --sessions=100000 \
  --bet-size=10 \
  --plot
```

</details>

![Withdraw Strategy — $500 Free Credits](images/graph5.png)

<br>

#### Churn Winnings (10x playthrough)

<details>
<summary>📋 <strong>Simulation Command</strong></summary>

```bash
python simulate_playthrough.py \
  --bankroll=500 \
  --deposit=0 \
  --plot \
  --wager-target=5000 \
  --no-surrender \
  --cores=-1 \
  --sessions=10000 \
  --bet-size=10
```

</details>

![Churn Strategy — $500 Free Credits](images/graph6.png)

> [!TIP]
> **Withdrawing immediately** keeps variance tight around your starting amount — lower risk, lower reward. **Churning** your winnings amplifies both the upside *and* the bust probability. For free credits, immediate withdrawal is almost always the smarter play.

<br>

---

<br>

## 🚀 Getting Started

### Prerequisites

- Python 3.8+
- pip

### Installation

```bash
git clone https://github.com/YOUR_USERNAME/Casino-Earnings-Predictor.git
cd Casino-Earnings-Predictor
pip install -r requirements.txt
```

### Quick Start

```bash
# Simulate a bonus playthrough
python simulate_playthrough.py \
  --bankroll=750 \
  --deposit=500 \
  --wager-target=1250 \
  --sessions=10000 \
  --no-surrender \
  --plot \
  --bet-size=25

# Simulate a bankroll with withdrawal strategy
python simulate_bankroll.py \
  --deposit=0 \
  --bankroll=500 \
  --sessions=100000 \
  --bet-size=10 \
  --plot
```

| Flag | Description |
|---|---|
| `--bankroll` | Starting bankroll (deposit + bonus) |
| `--deposit` | Your out-of-pocket deposit amount |
| `--wager-target` | Total amount that must be wagered |
| `--sessions` | Number of Monte Carlo simulations to run |
| `--bet-size` | Flat bet size per hand |
| `--no-surrender` | Disable late surrender |
| `--plot` | Generate visualization dashboard |
| `--cores` | CPU cores to use (`-1` = all available) |

<br>

---

<br>

## 📜 Acknowledgements & License

The core blackjack engine in `core_simulator/` was created by [AttackingOrDefending](https://github.com/AttackingOrDefending) — original repo [here](https://github.com/AttackingOrDefending/Blackjack-Strategy-Simulator).

This project is open-sourced under the **AGPL-3.0 License**. In compliance with this license, the entirety of this repository — including all custom analysis tools — is also released under **AGPL-3.0**.