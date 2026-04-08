"""Simulate a casino bonus playthrough requirement.

Instead of withdrawing winnings, the bankroll fluctuates up and down.
The session strictly ends when one of two conditions is met:
1. Bankroll < bet size (Bust - loss of deposit and bonus)
2. Total wagered >= wager_target (Bonus Cleared - you can withdraw the remaining bankroll)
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


from utils import DECK
from expected_value import get_card_from_shoe
import action_strategies
from simulate_bankroll import (
    play_bankroll_hand,
    hand_str,
    card_str,
    dealer_str,
)


def simulate_playthrough_session(
    mover: action_strategies.BaseMover,
    starting_bankroll: float,
    wager_target: float,
    bet_size: float,
    deck_number: int,
    shoe_penetration: float,
    dealer_peeks_for_blackjack: bool,
    das: bool,
    dealer_stands_soft_17: bool,
    surrender_allowed: bool,
    verbose: bool = False,
) -> tuple[float, float, int]:
    """
    Play until bankroll busts OR wager target is reached.

    Returns (ending_bankroll, total_wagered, hands_played).
    """
    starting_shoe = DECK * deck_number
    reshuffle_at = int(len(starting_shoe) * shoe_penetration)
    shoe = starting_shoe.copy()
    random.shuffle(shoe)

    bankroll = starting_bankroll
    total_wagered = 0.0
    hands_played = 0

    if verbose:
        print(f"\n{'─' * 80}")
        print(f"  STARTING SESSION  │  Bankroll: ${bankroll:,.2f}  │  Target: ${wager_target:,.2f}")
        print(f"{'─' * 80}")

    while bankroll >= bet_size and total_wagered < wager_target:
        if len(shoe) < reshuffle_at:
            shoe = starting_shoe.copy()
            random.shuffle(shoe)
            if verbose:
                print(f"  {'🔄 Shoe reshuffled':>40}")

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

        bankroll += (returned - wagered)
        total_wagered += wagered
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
                f"Net: {net_str:>9}  │ "
                f"Bankroll: ${bankroll:>9,.2f}  "
                f"Playthrough: ${total_wagered:>10,.2f}"
            )

    result_status = "🎉 CLEARED" if total_wagered >= wager_target else "💀 BUSTED"

    if verbose:
        print(f"{'─' * 80}")
        print(f"  SESSION OVER: {result_status}  │  End Bankroll: ${bankroll:,.2f}  │  "
              f"Wagered: ${total_wagered:,.2f}  │  Hands: {hands_played}")
        print(f"{'─' * 80}")

    return bankroll, total_wagered, hands_played


def _run_session_batch(
    mover: action_strategies.BaseMover,
    starting_bankroll: float,
    wager_target: float,
    bet_size: float,
    batch_size: int,
    deck_number: int,
    shoe_penetration: float,
    dealer_peeks_for_blackjack: bool,
    das: bool,
    dealer_stands_soft_17: bool,
    surrender_allowed: bool,
) -> tuple[list[float], list[float], list[int]]:
    """Run a batch of sessions (used by each worker process)."""
    end_bankrolls: list[float] = []
    end_wagers: list[float] = []
    end_hands: list[int] = []

    for _ in range(batch_size):
        eb, ew, eh = simulate_playthrough_session(
            mover, starting_bankroll, wager_target, bet_size, deck_number,
            shoe_penetration, dealer_peeks_for_blackjack, das,
            dealer_stands_soft_17, surrender_allowed, False,
        )
        end_bankrolls.append(eb)
        end_wagers.append(ew)
        end_hands.append(eh)

    return end_bankrolls, end_wagers, end_hands


def run_playthrough_simulation(
    mover: action_strategies.BaseMover,
    starting_bankroll: float,
    deposit: float,
    wager_target: float,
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
    cores: int = 1,
) -> None:
    """Run multiple playthrough sessions and report stats."""
    
    end_bankrolls: list[float] = []
    end_wagers: list[float] = []
    end_hands: list[int] = []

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
            # Distribute remainder across first workers
            n = batch_size + (1 if i < remainder else 0)
            pool_args.append((
                mover, starting_bankroll, wager_target, bet_size, n,
                deck_number, shoe_penetration, dealer_peeks_for_blackjack,
                das, dealer_stands_soft_17, surrender_allowed,
            ))

        with multiprocessing.Pool(processes=cores_used) as pool:
            results = pool.starmap(_run_session_batch, pool_args)

        for batch_bk, batch_wg, batch_hd in results:
            end_bankrolls.extend(batch_bk)
            end_wagers.extend(batch_wg)
            end_hands.extend(batch_hd)

        print(f"All {len(end_bankrolls):,} sessions complete.")
    else:
        for i in range(sessions):
            if (i + 1) % 1000 == 0 or i == 0:
                print(f"Session {i + 1:,} / {sessions:,} ...")

            eb, ew, eh = simulate_playthrough_session(
                mover, starting_bankroll, wager_target, bet_size, deck_number,
                shoe_penetration, dealer_peeks_for_blackjack, das,
                dealer_stands_soft_17, surrender_allowed, verbose,
            )
            end_bankrolls.append(eb)
            end_wagers.append(ew)
            end_hands.append(eh)

    # ── Derived Stats ───────────────────────────────────────────────
    # A session "cleared" if it hit the wager target
    cleared = [i for i, w in enumerate(end_wagers) if w >= wager_target]
    busted = [i for i, w in enumerate(end_wagers) if w < wager_target]
    
    cleared_count = len(cleared)
    busted_count = len(busted)
    survival_rate = (cleared_count / sessions) * 100

    # Net profits:
    # If clear, profit is ending bankroll - deposit
    # If bust, profit is -$deposit (you lose the deposit)
    nets = [eb - deposit if ew >= wager_target else -deposit for eb, ew in zip(end_bankrolls, end_wagers)]
    
    loss_count = sum(1 for n in nets if n < 0)
    loss_rate = (loss_count / sessions) * 100

    cleared_bankrolls = [end_bankrolls[i] for i in cleared]
    cleared_profits = [nets[i] for i in cleared]
    busted_hands = [end_hands[i] for i in busted]
    cleared_hands = [end_hands[i] for i in cleared]

    # ── Summary Report ──────────────────────────────────────────────
    bar = "=" * 60

    print(f"\n{bar}")
    print(f"   PLAYTHROUGH CASINO BONUS SIMULATION RESULTS")
    print(f"{bar}")
    print(f"  Sessions Played:     {sessions:,}")
    print(f"  Starting Bankroll:   ${starting_bankroll:,.2f}")
    if deposit != starting_bankroll:
        print(f"  Your Deposit:        ${deposit:,.2f}")
        print(f"  Casino Bonus:        ${starting_bankroll - deposit:,.2f}")
    print(f"  Wagering Target:     ${wager_target:,.2f}")
    print(f"  Bet Size:            ${bet_size:,.2f}")
    print(f"{bar}\n")

    print(f"  --- Bonus Clearing (Survival) ---")
    print(f"  Probability to Clear:   {survival_rate:.1f}%")
    print(f"  Sessions Cleared:       {cleared_count:,} / {sessions:,}")
    print(f"  Sessions Busted:        {busted_count:,} / {sessions:,}")
    print()

    print(f"  --- Statistics (When Cleared) ---")
    if cleared_count > 0:
        print(f"  Avg Ending Bankroll:    ${statistics.mean(cleared_bankrolls):,.2f}")
        print(f"  Avg Expected Profit:    ${statistics.mean(cleared_profits):+,.2f}")
        print(f"  Median Ending Bankroll: ${statistics.median(cleared_bankrolls):,.2f}")
        print(f"  Best Ending Bankroll:   ${max(cleared_bankrolls):,.2f}")
        print(f"  Avg Hands to Clear:     {statistics.mean(cleared_hands):,.1f}")
    else:
        print("  (No sessions cleared the requirement)")
    print()

    print(f"  --- Statistics (When Busted) ---")
    if busted_count > 0:
        print(f"  Avg Hands to Bust:      {statistics.mean(busted_hands):,.1f}")
    else:
        print("  (No sessions busted)")
    print()

    print(f"  --- Overall Economics ---")
    print(f"  Prob. of Net Loss:      {loss_rate:.1f}% (End Bankroll < Deposit)")
    print(f"  Overall Expected Value: ${statistics.mean(nets):+,.2f}")
    print(f"  Total Wagers Placed:    ${sum(end_wagers):,.2f}")
    print(f"{bar}")

    if show_plot:
        _plot_dashboard(
            end_bankrolls, end_hands, nets, cleared, busted, deposit,
            survival_rate, wager_target, sessions
        )


def _plot_dashboard(
    end_bankrolls: list[float],
    end_hands: list[int],
    nets: list[float],
    cleared: list[int],
    busted: list[int],
    deposit: float,
    survival_rate: float,
    wager_target: float,
    sessions: int,
) -> None:
    """Render the 2-panel dashboard for playthroughs."""
    import numpy as np

    # Modern color palette
    COLOR_CLEARED = "#10b981"  # Emerald green
    COLOR_BUSTED = "#ef4444"   # Rose red
    COLOR_TEXT = "#1e293b"     # Slate dark
    COLOR_GRID = "#e2e8f0"

    fig, axes = plt.subplots(1, 2, figsize=(14, 6.5))
    fig.patch.set_facecolor('#f8fafc')  # Very light background
    
    # Configure global text color
    fig.suptitle(f"Bonus Playthrough Dashboard (${wager_target:,.0f} Wager Target)",
                 fontsize=18, fontweight="bold", y=0.96, color=COLOR_TEXT)

    # ── Panel 1 (left): Ending Bankroll Distribution ────────────────
    ax1 = axes[0]
    ax1.set_facecolor('#f8fafc')
    
    cleared_bks = [end_bankrolls[i] for i in cleared]
    busted_bks = [end_bankrolls[i] for i in busted]
    
    if cleared_bks:
        bins = np.linspace(min(cleared_bks), max(cleared_bks), 40)
        ax1.hist(cleared_bks, bins=bins, color=COLOR_CLEARED, edgecolor="white", 
                 alpha=0.85, label=f"Cleared (Avg: ${statistics.mean(cleared_bks):,.0f})", zorder=3)
    
    if busted_bks:
        bar_width = max(cleared_bks)/40 if cleared_bks else 50
        ax1.bar([0], [len(busted_bks)], width=bar_width, 
                color=COLOR_BUSTED, edgecolor="white", alpha=0.85, align='center',
                label=f"Busted ({len(busted_bks):,})", zorder=3)

    ax1.set_xlabel("Ending Bankroll ($)", fontsize=12, fontweight='medium', color=COLOR_TEXT)
    ax1.set_ylabel("Number of Sessions", fontsize=12, fontweight='medium', color=COLOR_TEXT)
    ax1.set_title("Distribution of Final Balances", fontsize=14, fontweight='bold', color=COLOR_TEXT, pad=15)
    
    ax1.tick_params(colors=COLOR_TEXT, labelsize=10)
    ax1.xaxis.set_major_locator(plt.MaxNLocator(nbins=12)) 
    
    ax1.axvline(x=deposit, color="#0f172a", linestyle="--", linewidth=2.5, alpha=0.8,
                label=f"Deposit (${deposit:,.0f})", zorder=4)
    
    ax1.grid(axis='y', color=COLOR_GRID, linestyle='-', linewidth=1, alpha=0.9, zorder=0)
    ax1.set_axisbelow(True)
    for spine in ['top', 'right']:
        ax1.spines[spine].set_visible(False)
    for spine in ['left', 'bottom']:
        ax1.spines[spine].set_color(COLOR_GRID)
        ax1.spines[spine].set_linewidth(1.5)
        
    legend = ax1.legend(frameon=True, facecolor='white', edgecolor=COLOR_GRID, fontsize=11)
    for text in legend.get_texts():
        text.set_color(COLOR_TEXT)

    # ── Panel 2 (right): Survival Donut & Statistics ────────────────
    ax2 = axes[1]
    ax2.set_facecolor('#f8fafc')
    
    sizes = [len(cleared), len(busted)]
    labels = [f"Cleared\n{survival_rate:.1f}%", f"Busted\n{100-survival_rate:.1f}%"]
    colors = [COLOR_CLEARED, COLOR_BUSTED]
    explode = (0.02, 0.02) if len(cleared) > 0 and len(busted) > 0 else (0, 0)
    
    if sizes[0] == 0 or sizes[1] == 0:
        valid_idx = 0 if sizes[0] > 0 else 1
        wedges, texts = ax2.pie(
            [sizes[valid_idx]], labels=[labels[valid_idx]], colors=[colors[valid_idx]], 
            startangle=90, wedgeprops=dict(width=0.4, edgecolor='w', linewidth=2)
        )
    else:
        wedges, texts = ax2.pie(
            sizes, explode=explode, labels=labels, colors=colors, 
            shadow=False, startangle=140, 
            wedgeprops=dict(width=0.4, edgecolor='w', linewidth=2)
        )
    
    for text in texts:
        text.set_color(COLOR_TEXT)
        text.set_fontsize(6)
        text.set_fontweight('bold')

    ax2.set_title("Playthrough Survival Rate", fontsize=14, fontweight='bold', color=COLOR_TEXT, pad=15)
    
    ev = statistics.mean(nets)
    ev_color = COLOR_CLEARED if ev >= 0 else COLOR_BUSTED
    ax2.text(0, 0, f"Expected Value\n${ev:+,.2f}", ha='center', va='center', 
             fontsize=9, fontweight='bold', color=ev_color)
    
    loss_count = sum(1 for n in nets if n < 0)
    loss_rate = (loss_count / sessions) * 100
    cleared_hands = [end_hands[i] for i in cleared]
    avg_hands = statistics.mean(cleared_hands) if cleared_hands else 0
    total_avg_hands = statistics.mean(end_hands)
    
    # Time calculations (20s per hand)
    time_to_clear_mins = (avg_hands * 20) / 60
    hours_tc = int(time_to_clear_mins // 60)
    mins_tc = int(time_to_clear_mins % 60)
    time_str = f"{hours_tc}h {mins_tc}m" if hours_tc > 0 else f"{mins_tc}m"
    
    # Hourly rate calculation (Overall EV / Expected Time per session)
    expected_time_hrs = (total_avg_hands * 20) / 3600
    hourly_rate = ev / expected_time_hrs if expected_time_hrs > 0 else 0
    
    best_bk = max(end_bankrolls) if end_bankrolls else 0
    worst_bk = min(end_bankrolls) if end_bankrolls else 0

    stats_str = (
        f"{'Prob. Net Loss:':<26}{loss_rate:>6.1f}%\n"
        f"{'Avg Hands to Clear:':<26}{avg_hands:>7,.0f}\n"
        f"{'Est. Time to Clear:':<26}{time_str:>7}\n"
        f"{'Expected \\$/hr:':<26}${hourly_rate:>6.2f}\n"
        f"{'Best End Bankroll:':<26}${best_bk:>6,.0f}\n"
        f"{'Worst End Bankroll:':<26}${worst_bk:>6,.0f}"
    )

    props = dict(boxstyle='round,pad=0.8', facecolor='white', alpha=0.9, edgecolor=COLOR_GRID, linewidth=1.5)
    ax2.text(0.5, -0.05, stats_str, transform=ax2.transAxes, fontsize=11,
             verticalalignment='top', horizontalalignment='center',
             bbox=props, color=COLOR_TEXT, fontfamily='monospace')

    plt.tight_layout(rect=[0, 0.20, 1, 0.92])
    plt.show()


# ════════════════════════════════════════════════════════════════════
#  CLI
# ════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        prog="Playthrough Bonus Simulator",
        description=(
            "Simulate churning a casino bankroll until a total wagering "
            "requirement is met or the bankroll busts."
        ),
    )
    parser.add_argument("--bankroll", default=2000, type=float,
                        help="Starting bankroll (Deposit + Bonus). (default: 2000)")
    parser.add_argument("--deposit", default=1000, type=float,
                        help="Your actual deposit (out-of-pocket cost). "
                             "Profit = ending bankroll - deposit. "
                             "(default: 1000)")
    parser.add_argument("--wager-target", default=150000, type=float,
                        help="Total cumulative wagers required to clear the bonus. "
                             "(default: 150000)")
    parser.add_argument("--bet-size", default=100, type=float,
                        help="Flat bet per hand in dollars. (default: 100)")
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
                        help="Show end-result distribution charts.")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Print every hand as it plays.")
    args = parser.parse_args()

    stand_soft_17 = args.stand17 or (not args.hit17)
    das_allowed = args.das or (not args.no_das)
    peek_for_bj = args.peek or (not args.no_peek)
    can_surrender = args.surrender or (not args.no_surrender)

    # Build mover
    from expected_value import get_mover_and_better
    mover_obj, _ = get_mover_and_better(args.mover, "simple")

    run_playthrough_simulation(
        mover_obj, args.bankroll, args.deposit, args.wager_target, args.bet_size, 
        args.sessions, args.decks, args.deck_penetration, peek_for_bj, das_allowed,
        stand_soft_17, can_surrender, args.plot, args.verbose, args.cores,
    )
