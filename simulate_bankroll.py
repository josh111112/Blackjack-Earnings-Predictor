"""Simulate a bankroll being played with a withdrawal strategy.

Every hand that is played consumes the wager from the bankroll.
Whatever the casino returns (bet + winnings on wins, bet on pushes,
half-bet on surrenders) is immediately withdrawn as cash.

The bankroll only ever decreases until it can no longer cover a bet.
"""
from __future__ import annotations

import random
import argparse
import statistics
import multiprocessing
import matplotlib.pyplot as plt
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), 'core_simulator'))

from utils import DECK, get_cards_seen, readable_number
from expected_value import Hand, get_card_from_shoe, play_dealer, play_hand
import action_strategies


def card_str(card: int) -> str:
    """Pretty-print a card value (11 → A)."""
    return "A" if card == 11 else str(card)


def hand_str(cards: list[int]) -> str:
    """Pretty-print a hand like 'A 8 (19)'."""
    h = Hand(cards)
    return f"{' '.join(card_str(c) for c in cards)} ({h.value()})"


def dealer_str(val: int) -> str:
    """Pretty-print dealer result (0 means bust)."""
    return "BUST" if val == 0 else str(val)


def play_bankroll_hand(
    mover: action_strategies.BaseMover,
    player_cards: list[int],
    dealer_up_card: int,
    dealer_down_card: int,
    shoe: list[int],
    bankroll: float,
    bet_size: float,
    deck_number: int,
    dealer_peeks_for_blackjack: bool,
    das: bool,
    dealer_stands_soft_17: bool,
    surrender_allowed: bool,
) -> tuple[float, float, str]:
    """
    Play one hand and return (wagered, returned, outcome).

    wagered: total credits consumed from bankroll (always > 0).
    returned: total cash to withdraw (>= 0).
    outcome: human-readable description of what happened.

    The bankroll rule is:
        bankroll -= wagered
        total_withdrawn += returned
    """
    dealer_has_bj = dealer_up_card + dealer_down_card == 21
    player_has_bj = player_cards[0] + player_cards[1] == 21
    player_loses_all = (
        dealer_has_bj and not dealer_peeks_for_blackjack and not player_has_bj
    )

    # ── Blackjack resolution ────────────────────────────────────────
    if dealer_peeks_for_blackjack:
        if dealer_has_bj and player_has_bj:
            return bet_size, bet_size, "Both BJ → PUSH"
        if dealer_has_bj:
            return bet_size, 0.0, "Dealer BJ → LOSS"
        if player_has_bj:
            return bet_size, bet_size * 2.5, "Blackjack! → WIN"
    else:
        if player_has_bj and dealer_has_bj:
            return bet_size, bet_size, "Both BJ → PUSH"
        if player_has_bj:
            return bet_size, bet_size * 2.5, "Blackjack! → WIN"

    # ── Determine available actions based on bankroll ────────────────
    cards_seen = get_cards_seen(deck_number, shoe)
    cards_seen.remove(dealer_down_card)

    hand = Hand(player_cards)
    hand_value, hand_ace = hand.value_ace()

    afford_extra = bankroll >= 2 * bet_size
    can_double = len(player_cards) == 2 and afford_extra
    can_split = (
        len(player_cards) == 2
        and player_cards[0] == player_cards[1]
        and afford_extra
    )
    can_surrender = surrender_allowed

    action, _ = mover.get_move(
        hand_value, bool(hand_ace), dealer_up_card,
        can_double, can_split, can_surrender, False,
        player_cards, cards_seen, deck_number,
        dealer_peeks_for_blackjack, das, dealer_stands_soft_17,
    )

    # PerfectMover returns full names ("stand", "hit", etc.) — normalize
    long_to_short = {"stand": "s", "hit": "h", "double": "d",
                     "split": "p", "surrender": "u"}
    if action in long_to_short:
        action = long_to_short[action]

    # ── Surrender ───────────────────────────────────────────────────
    if action == "u" and can_surrender:
        return bet_size, bet_size * 0.5, "Surrender"

    # ── Stand ───────────────────────────────────────────────────────
    if action == "s":
        dealer_val = play_dealer(
            (dealer_up_card, dealer_down_card), shoe, dealer_stands_soft_17
        )
        if player_loses_all:
            return bet_size, 0.0, f"Stand {hand_value} vs Dealer {dealer_str(dealer_val)} → LOSS (no peek)"
        if hand_value > dealer_val:
            return bet_size, bet_size * 2, f"Stand {hand_value} vs Dealer {dealer_str(dealer_val)} → WIN"
        if hand_value < dealer_val:
            return bet_size, 0.0, f"Stand {hand_value} vs Dealer {dealer_str(dealer_val)} → LOSS"
        return bet_size, bet_size, f"Stand {hand_value} vs Dealer {dealer_str(dealer_val)} → PUSH"

    # ── Double down ─────────────────────────────────────────────────
    if action == "d" and can_double:
        hand.add_card(get_card_from_shoe(shoe))
        wagered = bet_size * 2
        hv = hand.value()
        if player_loses_all:
            return wagered, 0.0, f"Double {hv} → LOSS (no peek)"
        if hv > 21:
            return wagered, 0.0, f"Double {hv} → BUST"
        dealer_val = play_dealer(
            (dealer_up_card, dealer_down_card), shoe, dealer_stands_soft_17
        )
        if hv > dealer_val:
            return wagered, wagered * 2, f"Double {hv} vs Dealer {dealer_str(dealer_val)} → WIN"
        if hv < dealer_val:
            return wagered, 0.0, f"Double {hv} vs Dealer {dealer_str(dealer_val)} → LOSS"
        return wagered, wagered, f"Double {hv} vs Dealer {dealer_str(dealer_val)} → PUSH"

    # ── Hit ─────────────────────────────────────────────────────────
    if action == "h":
        hand.add_card(get_card_from_shoe(shoe))
        if player_loses_all:
            return bet_size, 0.0, f"Hit {hand.value()} → LOSS (no peek)"
        if hand.value() > 21:
            return bet_size, 0.0, f"Hit {hand.value()} → BUST"
        # play_hand continues the hit/stand sequence (no double/split
        # possible with 3+ cards)
        hands, _ = play_hand(
            mover, [hand.cards], dealer_up_card, dealer_down_card,
            shoe, 3, deck_number,
            dealer_peeks_for_blackjack, das, dealer_stands_soft_17,
        )
        final = Hand(hands[0])
        fv = final.value()
        dealer_val = play_dealer(
            (dealer_up_card, dealer_down_card), shoe, dealer_stands_soft_17
        )
        if fv > 21:
            return bet_size, 0.0, f"Hit {fv} → BUST"
        if dealer_val > fv:
            return bet_size, 0.0, f"Hit {fv} vs Dealer {dealer_str(dealer_val)} → LOSS"
        if fv > dealer_val:
            return bet_size, bet_size * 2, f"Hit {fv} vs Dealer {dealer_str(dealer_val)} → WIN"
        return bet_size, bet_size, f"Hit {fv} vs Dealer {dealer_str(dealer_val)} → PUSH"

    # ── Split ───────────────────────────────────────────────────────
    if action == "p" and can_split:
        return _handle_split(
            mover, player_cards, dealer_up_card, dealer_down_card,
            shoe, bet_size, deck_number, player_loses_all,
            dealer_peeks_for_blackjack, das, dealer_stands_soft_17,
        )

    raise ValueError(f"Invalid action: {action}")



def _handle_split(
    mover, player_cards, dealer_up_card, dealer_down_card,
    shoe, bet_size, deck_number, player_loses_all,
    dealer_peeks_for_blackjack, das, dealer_stands_soft_17,
) -> tuple[float, float, str]:
    """Evaluate a split and return (wagered, returned, outcome)."""

    # ── Split aces: one card each, no further play ──────────────────
    if player_cards[0] == 11:
        hand1 = [player_cards[0], get_card_from_shoe(shoe)]
        hand2 = [player_cards[1], get_card_from_shoe(shoe)]
        all_hands = [hand1, hand2]
    else:
        # General split — delegate to play_hand for each sub-hand
        card1 = get_card_from_shoe(shoe)
        all_hands, splits_used = play_hand(
            mover, [[player_cards[0], card1]],
            dealer_up_card, dealer_down_card, shoe,
            2, deck_number,
            dealer_peeks_for_blackjack, das, dealer_stands_soft_17,
        )
        card2 = get_card_from_shoe(shoe)
        done, _ = play_hand(
            mover, [[player_cards[1], card2]],
            dealer_up_card, dealer_down_card, shoe,
            2 - splits_used, deck_number,
            dealer_peeks_for_blackjack, das, dealer_stands_soft_17,
        )
        all_hands += done

    # Each entry in all_hands = one bet_size wager
    # (doubled sub-hands appear twice, which is correct)
    num_hands = len(all_hands)
    wagered = num_hands * bet_size

    if player_loses_all:
        return wagered, 0.0, f"Split ({num_hands} hands) → ALL LOST (no peek)"

    dealer_val = play_dealer(
        (dealer_up_card, dealer_down_card), shoe, dealer_stands_soft_17
    )
    returned = 0.0
    wins = losses = pushes = 0
    for hc in all_hands:
        h = Hand(hc)
        hv = h.value()
        if hv > 21 or dealer_val > hv:
            losses += 1
        elif hv > dealer_val:
            returned += bet_size * 2
            wins += 1
        else:
            returned += bet_size
            pushes += 1
    parts = []
    if wins:   parts.append(f"W:{wins}")
    if losses: parts.append(f"L:{losses}")
    if pushes: parts.append(f"P:{pushes}")
    outcome = f"Split ({num_hands} hands) vs Dealer {dealer_str(dealer_val)} → {' '.join(parts)}"
    return wagered, returned, outcome


# ════════════════════════════════════════════════════════════════════
#  Session & simulation runners
# ════════════════════════════════════════════════════════════════════

def simulate_session(
    mover: action_strategies.BaseMover,
    starting_bankroll: float,
    bet_size: float,
    deck_number: int,
    shoe_penetration: float,
    dealer_peeks_for_blackjack: bool,
    das: bool,
    dealer_stands_soft_17: bool,
    surrender_allowed: bool,
    verbose: bool = False,
) -> tuple[float, int, float]:
    """
    Play until the bankroll can't cover a bet.

    Returns (total_withdrawn, hands_played, remaining_bankroll).
    """
    starting_shoe = DECK * deck_number
    reshuffle_at = int(len(starting_shoe) * shoe_penetration)
    shoe = starting_shoe.copy()
    random.shuffle(shoe)

    bankroll = starting_bankroll
    total_withdrawn = 0.0
    hands_played = 0

    if verbose:
        print(f"\n{'─' * 80}")
        print(f"  STARTING SESSION  │  Bankroll: ${bankroll:,.2f}  │  Bet: ${bet_size:,.2f}")
        print(f"{'─' * 80}")

    while bankroll >= bet_size:
        # Reshuffle when penetration is reached
        if len(shoe) < reshuffle_at:
            shoe = starting_shoe.copy()
            random.shuffle(shoe)
            if verbose:
                print(f"  {'🔄 Shoe reshuffled':>40}")

        # Deal
        player_cards = [get_card_from_shoe(shoe)]
        dealer_up_card = get_card_from_shoe(shoe)
        player_cards.append(get_card_from_shoe(shoe))
        dealer_down_card = get_card_from_shoe(shoe)

        wagered, returned, outcome = play_bankroll_hand(
            mover, player_cards, dealer_up_card, dealer_down_card,
            shoe, bankroll, bet_size, deck_number,
            dealer_peeks_for_blackjack, das, dealer_stands_soft_17,
            surrender_allowed,
        )

        bankroll -= wagered
        total_withdrawn += returned
        hands_played += 1

        if verbose:
            net = returned - wagered
            net_str = f"+${net:,.2f}" if net >= 0 else f"-${abs(net):,.2f}"
            player_display = hand_str(player_cards)
            dealer_display = card_str(dealer_up_card)
            print(
                f"  #{hands_played:<4} "
                f"Player: {player_display:<16} "
                f"Dealer: {dealer_display:<4} │ "
                f"{outcome:<38} │ "
                f"Wager: ${wagered:>7,.2f}  "
                f"Return: ${returned:>8,.2f}  "
                f"Net: {net_str:>9}  │ "
                f"Bankroll: ${bankroll:>9,.2f}  "
                f"Withdrawn: ${total_withdrawn:>10,.2f}"
            )

    if verbose:
        print(f"{'─' * 80}")
        print(f"  SESSION OVER  │  Bankroll: ${bankroll:,.2f}  │  "
              f"Withdrawn: ${total_withdrawn:,.2f}  │  Hands: {hands_played}")
        print(f"{'─' * 80}")

    return total_withdrawn, hands_played, bankroll


def _run_bankroll_batch(
    mover: action_strategies.BaseMover,
    starting_bankroll: float,
    bet_size: float,
    batch_size: int,
    deck_number: int,
    shoe_penetration: float,
    dealer_peeks_for_blackjack: bool,
    das: bool,
    dealer_stands_soft_17: bool,
    surrender_allowed: bool,
) -> tuple[list[float], list[int]]:
    """Run a batch of sessions (used by each worker process)."""
    all_withdrawn: list[float] = []
    all_hands: list[int] = []

    for _ in range(batch_size):
        withdrawn, hands, _ = simulate_session(
            mover, starting_bankroll, bet_size, deck_number,
            shoe_penetration, dealer_peeks_for_blackjack, das,
            dealer_stands_soft_17, surrender_allowed, False,
        )
        all_withdrawn.append(withdrawn)
        all_hands.append(hands)

    return all_withdrawn, all_hands


def run_simulation(
    mover: action_strategies.BaseMover,
    starting_bankroll: float,
    bet_size: float,
    sessions: int,
    deck_number: int,
    shoe_penetration: float,
    dealer_peeks_for_blackjack: bool,
    das: bool,
    dealer_stands_soft_17: bool,
    surrender_allowed: bool,
    show_plot: bool,
    verbose: bool = False,
    deposit: float | None = None,
    cores: int = 1,
) -> None:
    """Run many sessions, report aggregate results."""
    if deposit is None:
        deposit = starting_bankroll

    all_withdrawn: list[float] = []
    all_hands: list[int] = []

    cores_used = cores if cores != -1 else multiprocessing.cpu_count()
    # Verbose mode forces single process (interleaved output is unreadable)
    if verbose or cores_used <= 1:
        cores_used = 1

    if cores_used > 1:
        print(f"Running {sessions:,} sessions across {cores_used} cores ...")
        batch_size = sessions // cores_used
        remainder = sessions % cores_used

        pool_args = []
        for i in range(cores_used):
            n = batch_size + (1 if i < remainder else 0)
            pool_args.append((
                mover, starting_bankroll, bet_size, n,
                deck_number, shoe_penetration, dealer_peeks_for_blackjack,
                das, dealer_stands_soft_17, surrender_allowed,
            ))

        with multiprocessing.Pool(processes=cores_used) as pool:
            results = pool.starmap(_run_bankroll_batch, pool_args)

        for batch_w, batch_h in results:
            all_withdrawn.extend(batch_w)
            all_hands.extend(batch_h)

        print(f"All {len(all_withdrawn):,} sessions complete.")
    else:
        for i in range(sessions):
            if (i + 1) % 1000 == 0 or i == 0:
                print(f"Session {i + 1:,} / {sessions:,} ...")

            withdrawn, hands, _ = simulate_session(
                mover, starting_bankroll, bet_size, deck_number,
                shoe_penetration, dealer_peeks_for_blackjack, das,
                dealer_stands_soft_17, surrender_allowed, verbose,
            )
            all_withdrawn.append(withdrawn)
            all_hands.append(hands)

    # ── Derived data ────────────────────────────────────────────────
    nets = [w - deposit for w in all_withdrawn]
    profitable = [n for n in nets if n > 0]
    unprofitable = [n for n in nets if n <= 0]
    profit_count = len(profitable)
    profit_pct = profit_count / sessions * 100

    percentiles = [5, 10, 25, 50, 75, 90, 95]
    pct_values = {p: sorted(all_withdrawn)[int(len(all_withdrawn) * p / 100)]
                  for p in percentiles}

    # ── Summary Report ──────────────────────────────────────────────
    bar = "=" * 60

    print(f"\n{bar}")
    print(f"   BANKROLL WITHDRAWAL SIMULATION RESULTS")
    print(f"{bar}")
    print(f"  Sessions Played:     {sessions:,}")
    print(f"  Starting Bankroll:   ${starting_bankroll:,.2f}")
    if deposit != starting_bankroll:
        print(f"  Your Deposit:        ${deposit:,.2f}")
        print(f"  Casino Bonus:        ${starting_bankroll - deposit:,.2f}")
    print(f"  Bet Size:            ${bet_size:,.2f}")
    print(f"  Decks:               {deck_number}")
    print(f"{bar}\n")

    print(f"  --- Per-Session Averages ---")
    print(f"  Avg Hands Played:    {statistics.mean(all_hands):,.1f}")
    print(f"  Avg Total Withdrawn: ${statistics.mean(all_withdrawn):,.2f}")
    print(f"  Avg Net Profit:      ${statistics.mean(nets):+,.2f}")
    print()

    print(f"  --- Profit Likelihood ---")
    print(f"  Probability of Profit:  {profit_pct:.1f}%")
    if profitable:
        print(f"  Avg Profit (winners):   ${statistics.mean(profitable):+,.2f}")
    if unprofitable:
        print(f"  Avg Loss (losers):      ${statistics.mean(unprofitable):+,.2f}")
    print()

    print(f"  --- Percentile Breakdown ---")
    print(f"  {'Percentile':>12}   {'Withdrawn':>12}   {'Net Profit':>12}")
    for p in percentiles:
        w = pct_values[p]
        n = w - deposit
        print(f"  {p:>10}th   ${w:>10,.2f}   ${n:>+10,.2f}")
    print()

    print(f"  --- Withdrawal Distribution ---")
    print(f"  Best Session:        ${max(all_withdrawn):,.2f}")
    print(f"  Worst Session:       ${min(all_withdrawn):,.2f}")
    print(f"  Median Withdrawn:    ${statistics.median(all_withdrawn):,.2f}")
    if len(all_withdrawn) > 1:
        print(f"  Std Deviation:       ${statistics.stdev(all_withdrawn):,.2f}")
    print()

    print(f"  --- Totals Across All Sessions ---")
    print(f"  Sum of Withdrawals:  ${sum(all_withdrawn):,.2f}")
    print(f"  Total Hands Played:  {sum(all_hands):,}")
    print(f"  Sum of Net Profits:  ${sum(nets):+,.2f}")
    print(f"{bar}")

    # ── 4-Panel Dashboard ───────────────────────────────────────────
    if show_plot:
        _plot_dashboard(all_withdrawn, nets, deposit, starting_bankroll,
                        profit_pct, pct_values, percentiles, sessions)


def _plot_dashboard(
    all_withdrawn: list[float],
    nets: list[float],
    deposit: float,
    bankroll: float,
    profit_pct: float,
    pct_values: dict[int, float],
    percentiles: list[int],
    sessions: int,
) -> None:
    """Render the 4-panel profit likelihood dashboard."""
    import numpy as np

    fig, axes = plt.subplots(2, 2, figsize=(16, 10))
    fig.suptitle("Blackjack Bankroll Withdrawal \u2014 Profit Likelihood Dashboard",
                 fontsize=15, fontweight="bold", y=0.98)

    # ── Panel 1 (top-left): Profit/Loss Histogram ───────────────────
    ax1 = axes[0, 0]
    bin_edges = np.linspace(min(nets), max(nets), 51)
    for i in range(len(bin_edges) - 1):
        left, right = bin_edges[i], bin_edges[i + 1]
        mid = (left + right) / 2
        count = sum(1 for n in nets if left <= n < right)
        color = "#2ecc71" if mid >= 0 else "#e74c3c"
        ax1.bar(mid, count, width=(right - left) * 0.92,
                color=color, edgecolor="white", linewidth=0.3)
    ax1.axvline(0, color="black", linestyle="--", linewidth=1.5,
                label="Breakeven")
    ax1.axvline(statistics.mean(nets), color="#3498db", linestyle="--",
                linewidth=1.2,
                label=f"Mean: ${statistics.mean(nets):+,.0f}")
    ax1.set_xlabel("Net Profit ($)")
    ax1.set_ylabel("# of Sessions")
    ax1.set_title(f"Profit / Loss Distribution  ({profit_pct:.1f}% profitable)")
    ax1.legend(fontsize=9)

    # ── Panel 2 (top-right): CDF Curve ──────────────────────────────
    ax2 = axes[0, 1]
    sorted_w = sorted(all_withdrawn)
    # "% of sessions that withdrew at least X" = survival function
    y_vals = [(1 - i / len(sorted_w)) * 100 for i in range(len(sorted_w))]
    ax2.plot(sorted_w, y_vals, color="#2980b9", linewidth=2)
    ax2.fill_between(sorted_w, y_vals, alpha=0.08, color="#2980b9")
    ax2.axvline(deposit, color="#e74c3c", linestyle="--", linewidth=1.2,
                label=f"Breakeven (${deposit:,.0f})")
    if deposit != bankroll:
        ax2.axvline(bankroll, color="#27ae60", linestyle=":",
                    linewidth=1.2,
                    label=f"Full Bankroll (${bankroll:,.0f})")
    ax2.plot(deposit, profit_pct, "o", color="#e74c3c", markersize=8,
             zorder=5, label=f"{profit_pct:.1f}% withdraw \u2265 ${deposit:,.0f}")
    ax2.set_xlabel("Total Withdrawn ($)")
    ax2.set_ylabel("% of Sessions Withdrawing \u2265 This Amount")
    ax2.set_title("Cumulative Probability (Survival Curve)")
    ax2.legend(fontsize=9, loc="upper right")
    ax2.set_ylim(-2, 102)

    # ── Panel 3 (bottom-left): Percentile Bar Chart ─────────────────
    ax3 = axes[1, 0]
    pct_nets = [pct_values[p] - deposit for p in percentiles]
    bar_colors = ["#2ecc71" if n >= 0 else "#e74c3c" for n in pct_nets]
    labels = [f"{p}th" for p in percentiles]
    bars = ax3.barh(labels, pct_nets, color=bar_colors, edgecolor="white",
                    height=0.6)
    ax3.axvline(0, color="black", linestyle="-", linewidth=0.8)
    for bar_rect, val in zip(bars, pct_nets):
        x_pos = val + (15 if val >= 0 else -15)
        ax3.text(x_pos, bar_rect.get_y() + bar_rect.get_height() / 2,
                 f"${val:+,.0f}", va="center",
                 ha="left" if val >= 0 else "right",
                 fontsize=9, fontweight="bold")
    ax3.set_xlabel("Net Profit ($)")
    ax3.set_title("Net Profit by Percentile")
    ax3.invert_yaxis()

    # ── Panel 4 (bottom-right): Summary Stats ───────────────────────
    ax4 = axes[1, 1]
    ax4.axis("off")
    mean_net = statistics.mean(nets)
    median_net = statistics.median(nets)
    std_net = statistics.stdev(nets) if len(nets) > 1 else 0

    summary_lines = [
        ("Sessions Simulated", f"{sessions:,}"),
        ("", ""),
        ("Your Deposit", f"${deposit:,.2f}"),
        ("Casino Bonus", f"${bankroll - deposit:,.2f}"),
        ("Total Bankroll", f"${bankroll:,.2f}"),
        ("", ""),
        ("Probability of Profit", f"{profit_pct:.1f}%"),
        ("", ""),
        ("Mean Net Profit", f"${mean_net:+,.2f}"),
        ("Median Net Profit", f"${median_net:+,.2f}"),
        ("Std Deviation", f"${std_net:,.2f}"),
        ("", ""),
        ("Best Session", f"${max(nets):+,.2f}"),
        ("Worst Session", f"${min(nets):+,.2f}"),
    ]

    y_pos = 0.95
    for label, value in summary_lines:
        if not label and not value:
            y_pos -= 0.03
            continue
        weight = "bold" if label == "Probability of Profit" else "normal"
        size = 13 if label == "Probability of Profit" else 11
        ax4.text(0.05, y_pos, label, transform=ax4.transAxes,
                 fontsize=size, fontweight=weight, va="top",
                 fontfamily="monospace")
        color = "black"
        if "$" in value and "+" in value:
            color = "#2ecc71"
        elif "$" in value and "-" in value:
            color = "#e74c3c"
        ax4.text(0.95, y_pos, value, transform=ax4.transAxes,
                 fontsize=size, fontweight="bold", va="top", ha="right",
                 fontfamily="monospace", color=color)
        y_pos -= 0.065

    ax4.set_title("Summary", fontsize=12, fontweight="bold", pad=15)
    ax4.patch.set_edgecolor("#cccccc")
    ax4.patch.set_linewidth(1)
    ax4.patch.set_facecolor("#fafafa")

    plt.tight_layout(rect=[0, 0, 1, 0.95])
    plt.show()


# ════════════════════════════════════════════════════════════════════
#  CLI
# ════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        prog="Bankroll Withdrawal Simulator",
        description=(
            "Simulate a blackjack bankroll where every return "
            "(wins, pushes, surrenders) is immediately withdrawn as cash."
        ),
    )
    parser.add_argument("--bankroll", default=2000, type=float,
                        help="Starting bankroll in dollars. (default: 2000)")
    parser.add_argument("--deposit", default=None, type=float,
                        help="Your actual deposit (out-of-pocket cost). "
                             "Profit = withdrawn - deposit. "
                             "(default: same as bankroll)")
    parser.add_argument("--bet-size", default=25, type=float,
                        help="Flat bet per hand in dollars. (default: 25)")
    parser.add_argument("--sessions", default=1000, type=int,
                        help="Number of sessions to simulate. (default: 1000)")
    parser.add_argument("--cores", default=1, type=int,
                        help="How many CPU cores to use. -1 for all cores. (default: 1)")
    parser.add_argument("-m", "--mover", default="basic-strategy",
                        help="Playing strategy. (default: basic-strategy)")
    parser.add_argument("--decks", default=6, type=int,
                        help="Number of decks. (default: 6)")
    parser.add_argument("--deck-penetration", default=1.0, type=float,
                        help="Shoe reshuffle penetration. (default: 1.0)")
    parser.add_argument("--stand17", action="store_true",
                        help="Dealer stands on soft 17. (default)")
    parser.add_argument("--hit17", action="store_true",
                        help="Dealer hits on soft 17.")
    parser.add_argument("--das", action="store_true",
                        help="Allow double after split. (default)")
    parser.add_argument("--no-das", action="store_true",
                        help="Disallow double after split.")
    parser.add_argument("--peek", action="store_true",
                        help="Dealer peeks for blackjack. (default)")
    parser.add_argument("--no-peek", action="store_true",
                        help="Dealer doesn't peek for blackjack.")
    parser.add_argument("--surrender", action="store_true",
                        help="Allow surrendering. (default)")
    parser.add_argument("--no-surrender", action="store_true",
                        help="Disallow surrendering.")
    parser.add_argument("--plot", action="store_true",
                        help="Show 4-panel profit likelihood dashboard.")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Print every hand as it plays.")
    args = parser.parse_args()

    stand_soft_17 = args.stand17 or (not args.hit17)
    das_allowed = args.das or (not args.no_das)
    peek_for_bj = args.peek or (not args.no_peek)
    can_surrender = args.surrender or (not args.no_surrender)
    deposit_amount = args.deposit if args.deposit is not None else args.bankroll

    # Build mover
    from expected_value import get_mover_and_better
    mover_obj, _ = get_mover_and_better(args.mover, "simple")

    print(f"Starting simulation: ${args.bankroll:,.0f} bankroll, "
          f"${args.bet_size:,.0f}/hand, {args.sessions:,} sessions\n")

    run_simulation(
        mover_obj, args.bankroll, args.bet_size, args.sessions,
        args.decks, args.deck_penetration, peek_for_bj, das_allowed,
        stand_soft_17, can_surrender, args.plot, args.verbose,
        deposit_amount, args.cores,
    )
