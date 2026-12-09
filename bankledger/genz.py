"""Analyse wording: Gen Z and plain lines, picked by rules (no AI).

Every situation has several Gen Z takes and one plain line. The pick is seeded by the period, so the
same month always reads the same, and a page never repeats a situation.
"""
from __future__ import annotations

import hashlib


def short(paise) -> str:
    """Indian short money: ₹850, ₹12.4k, ₹3.2L, ₹1.1Cr."""
    r = abs(paise or 0) / 100
    sign = "-" if (paise or 0) < 0 else ""
    for div, unit in ((1e7, "Cr"), (1e5, "L"), (1e3, "k")):
        if r >= div:
            v = f"{r / div:.1f}".rstrip("0").rstrip(".")
            return f"{sign}₹{v}{unit}"
    return f"{sign}₹{r:,.0f}"


def _seed(*parts) -> int:
    return int(hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:8], 16)


def _pick(pool, *seed):
    return pool[_seed(*seed) % len(pool)]


# ------------------------------------------------------------------ verdict (hero)
VERDICT = {
    "noincome": (
        ["No money in this time, just vibes and withdrawals.", "Zero income logged. The wallet is running on hopes.",
         "Money in: none. Money out: very much yes.", "Income said 'brb' and never came back.",
         "No credits this period, so it's spend-only lore.", "Nothing came in. Survival mode, unlocked."],
        "No money came in during this period.", "info"),
    "overspent": (
        ["You spent more than you earned. Main character energy, side character budget.",
         "Spent past the paycheck. The math is not mathing.", "Outflow beat inflow. That's a plot twist we don't love.",
         "Overspent era. Time for a soft reset.", "Your spending ate the whole salary and asked for seconds.",
         "Red flag: more went out than came in.", "The budget left the chat a while ago.",
         "Spent more than you made. Respectfully, we need to talk.", "Money out speedran past money in."],
        "You spent more than you received.", "bad"),
    "thin": (
        ["Barely saved anything. It's giving paycheck to paycheck.", "You saved a little. Emphasis on little.",
         "Positive, but just barely. Small W, big room to grow.", "Savings are on life support, but alive.",
         "Breaking even-ish. Not bad, not slay.", "Survived the month with crumbs left. Respect, kinda.",
         "Tiny savings. The vibe is 'we made it, somehow'.", "Low-key in the green. Very low-key."],
        "You saved under 10% of what came in.", "warn"),
    "ok": (
        ["Solid save. Not flashy, just quietly responsible.", "You kept a decent chunk. That's a W.",
         "Healthy savings energy. Your future self nods.", "Decent save rate. Stable, grounded behaviour.",
         "Money in > money out by a respectable margin.", "Balanced era. Spending and saving finally talk.",
         "You saved a fair share. No notes, just keep going.", "Not bad at all. The budget is budgeting."],
        "You saved a healthy share of your income.", "good"),
    "great": (
        ["Saving like it's a personality trait. Love that.", "Big save energy. Your bank balance is glowing.",
         "You kept a third or more. That's elite behaviour.", "Financially responsible arc, fully unlocked.",
         "Saved a lot and still lived. Balanced and iconic.", "Your savings rate ate and left no crumbs.",
         "Strong save. Compound interest is cheering.", "This is what peak budgeting looks like."],
        "You saved more than a quarter of your income.", "good"),
    "legend": (
        ["Saved a massive share. Are you okay? (In the best way.)", "Legendary save rate. Monk mode, but rich.",
         "40%+ saved. You're basically a finance influencer now.", "Absolute unit of a savings rate.",
         "Your wallet is in its villain era: nothing gets out.", "Saved a huge chunk. Retirement just got closer.",
         "Elite. Frugal. Unbothered. That's you this period."],
        "You saved 40% or more of your income.", "good"),
}


def verdict(c: dict) -> dict:
    f = c["fig"]
    rate = f["rate"]
    if not f["received"]:
        k = "noincome"
    elif rate < 0:
        k = "overspent"
    elif rate < 10:
        k = "thin"
    elif rate < 25:
        k = "ok"
    elif rate < 40:
        k = "great"
    else:
        k = "legend"
    pool, plain, tone = VERDICT[k]
    sub_plain = (f"{short(f['received'])} in, {short(f['spent'])} spent"
                 + (f", {short(f['invested'])} invested" if f["invested"] else "")
                 + (f", {rate}% saved." if rate is not None else "."))
    return {"key": k, "tone": tone, "genz": _pick(pool, c["view"], c["period"], "v"), "plain": plain, "sub": sub_plain}


# ------------------------------------------------------------------ insight pools
# Each entry: (gen z takes, plain line). Placeholders are filled from the facts of the period.
P = {
    "up_big": (["Spending jumped {pct}% vs {prev}. Who let the cart run wild?",
                "Up {pct}% from {prev}. Something got expensive and it was you.",
                "{pct}% more spent than {prev}. The glow-up nobody asked for.",
                "Spending went up {pct}%. That's not a trend, that's a launch.",
                "You out-spent {prev} by {diff}. Respectfully, why?",
                "Spending said 'level up' ({pct}% over {prev})."],
               "You spent {pct}% more than in {prev} ({diff} more)."),
    "up_small": (["Slightly more than {prev} (+{pct}%). Lowkey creep, keep an eye.",
                  "A little up from {prev}. Not a crisis, just a nudge.",
                  "+{pct}% vs {prev}. Small slip, still in control.",
                  "Spending inched up {pct}%. Tiny, but noticed.",
                  "A bit heavier than {prev}. We move, carefully."],
                 "Spending was up {pct}% on {prev}."),
    "down_big": (["Spending dropped {pct}% vs {prev}. Glow-up arc, confirmed.",
                  "You cut {diff} compared to {prev}. Discipline? In this economy?",
                  "{pct}% less than {prev}. Your wallet felt that and smiled.",
                  "Down {pct}%. Budget redemption era.",
                  "You spent way less than {prev}. That's growth, bestie.",
                  "Spending fell {pct}%. Silent flex."],
                 "You spent {pct}% less than in {prev} ({diff} less)."),
    "down_small": (["A little lighter than {prev} (-{pct}%). Quiet W.",
                    "Spent slightly less than {prev}. Small wins stack.",
                    "-{pct}% vs {prev}. Steady hands.",
                    "Trimmed a bit from {prev}. Love the consistency."],
                   "Spending was down {pct}% on {prev}."),
    "flat": (["Same spend as {prev}, give or take. Consistency icon.",
              "Basically identical to {prev}. Predictable, in a good way.",
              "Flat vs {prev}. Your habits are locked in.",
              "No big swings from {prev}. Stable vibes."],
             "Spending was about the same as {prev}."),
    "riser": (["{cat} climbed {amt} vs last time. It's having a moment.",
               "Biggest jump: {cat} (+{amt}). Main character of the increase.",
               "{cat} went up {amt}. We see you.",
               "{cat} spending rose by {amt}. Suspicious, but okay.",
               "The glow-up award goes to {cat}: +{amt}."],
              "{cat} rose the most, by {amt}."),
    "frequent": (["{payee} {n} times. At this point you're a regular, maybe a shareholder.",
                  "You visited {payee} {n} times. They should know your name by now.",
                  "{payee} on repeat: {n} payments, {amt} total.",
                  "{n} payments to {payee}. That's a whole relationship.",
                  "{payee} is your most-tapped payee ({n}x). Loyal much?",
                  "Paid {payee} {n} times. Comfort spend detected.",
                  "{payee} x{n}. Ride or die energy."],
                 "Most frequent payee: {payee}, {n} payments totalling {amt}."),
    "big": (["Biggest single spend: {amt} at {payee}. Hope it sparked joy.",
             "{amt} to {payee} in one go. Bold. Brave. Expensive.",
             "Your biggest flex: {amt} at {payee}.",
             "One payment of {amt} to {payee}. That one hit different.",
             "{payee} took {amt} in a single tap. No hesitation.",
             "The {amt} {payee} moment. We all saw it."],
            "Your largest single spend was {amt} to {payee}."),
    "nospend": (["{n} no-spend days. Wallet took a nap and woke up rich.",
                 "You went {n} days without spending. Monk mode, activated.",
                 "{n} zero-spend days. Underrated flex.",
                 "{n} days of spending nothing. Your bank app is proud.",
                 "{n} no-spend days. Peace and quiet, financially."],
                "You had {n} days with no spending."),
    "allspend": (["Zero no-spend days. Your card never got a day off.",
                  "Spent something every single day. Commitment, honestly.",
                  "Not one rest day for the wallet. It's tired.",
                  "Every day had a spend. Try one no-spend day, just for fun."],
                 "You spent money every day of this period."),
    "streak": (["Longest no-spend streak: {n} days. That's discipline with a capital D.",
                "{n} days in a row with no spend. Streak goals.",
                "A {n}-day no-spend run. Duolingo could never.",
                "Best streak: {n} days of zero spend. Iconic."],
               "Your longest run without spending was {n} days."),
    "weekend": (["Weekends cost {x}x a weekday. Saturday you is a different person.",
                 "Weekend spend is {x}x weekdays. Friday night has a budget? Apparently not.",
                 "You spend {x}x more per day on weekends. Weekend warrior, wallet edition.",
                 "{x}x the spend on weekends. Fun has a price tag.",
                 "Weekends hit {x}x harder. The 'treat yourself' is strong."],
                "You spend {x} times as much per day on weekends as on weekdays."),
    "weekday": (["You spend more on weekdays than weekends. Office life is expensive.",
                 "Weekdays out-spend weekends. Commute and lunch said hi.",
                 "Weekend you is calmer than weekday you. Interesting."],
                "Your weekday spending is higher than your weekend spending."),
    "small": (["{n} tiny payments under ₹100 added up to {amt}. Death by a thousand UPIs.",
               "{n} small taps = {amt}. Chai and snacks are a lifestyle.",
               "Little spends ({n} of them) quietly became {amt}.",
               "{amt} in micro-spends. Small but mighty, unfortunately.",
               "{n} UPI payments under ₹100. They're small, the total isn't ({amt})."],
              "{n} payments under ₹100 added up to {amt}."),
    "subs": (["Subscriptions and repeats: {amt}/month. That's {yearly} a year on autopilot.",
              "{amt} a month on things that renew. Cancel the one you forgot about.",
              "Your recurring bills: {amt}/month. Audit time?",
              "{yearly} a year on subscriptions. Streaming gods are eating well.",
              "Repeat payments cost {amt} monthly. Check if you still use them all."],
             "Recurring payments are about {amt} a month ({yearly} a year)."),
    "invest": (["Invested {amt}. Future you is literally screaming thank you.",
                "{amt} into investments. Building that empire, quietly.",
                "You put {amt} to work. Money making money, love it.",
                "{amt} invested ({pct}% of income). Big brain move.",
                "Investments: {amt}. Compounding has entered the chat."],
               "You invested {amt} ({pct}% of what came in)."),
    "noinvest": (["No investments this time. Even a small SIP is a vibe.",
                  "Zero invested. Future you would like a word.",
                  "Nothing went to investments. Maybe start tiny next time?"],
                 "Nothing went into investments this period."),
    "late": (["{pct}% of spending landed after the 24th. Month-end crunch is real.",
              "The last week took {pct}% of the spend. Payday can't come soon enough?",
              "Late-month spending: {pct}%. You went out with a bang."],
             "{pct}% of spending happened after the 24th."),
    "early": (["Most spending happened early. Big payday energy, then calm.",
               "Front-loaded month. Spent big early, chilled later.",
               "You spend fast after payday, then slow down. Classic."],
              "Most of your spending happened early in the month."),
    "salary_fast": (["Your {amt} credit was matched by spending in {days} days. Speedrun any%.",
                     "{days} days for spending to catch up with that {amt} credit. Fast. Too fast.",
                     "The {amt} that came in? Spent-equivalent in {days} days.",
                     "It took {days} days to spend as much as your main credit ({amt})."],
                    "Spending matched your biggest credit ({amt}) within {days} days."),
    "salary_last": (["Your main credit ({amt}) lasted the whole month. Budget hero.",
                     "That {amt} credit outlived the month. Elite pacing.",
                     "Spending never caught up with the {amt} that came in. Chef's kiss."],
                    "Spending stayed below your biggest credit ({amt}) all month."),
    "rising": (["Spending has risen three periods in a row. That's a pattern, not a vibe.",
                "Up, up and up. Three months of rising spend.",
                "Three straight months of more spending. Time to pump the brakes?"],
               "Spending has gone up three months in a row."),
    "best_month": (["Best saving month: {month} ({amt} saved). That month was locked in.",
                    "{month} was your saving era: {amt} kept.",
                    "Peak savings: {month}, {amt}. Recreate that energy."],
                   "Your best month for saving was {month} ({amt})."),
    "big_month": (["Most expensive month: {month} at {amt}. What happened there?",
                   "{month} took {amt}. The spendiest chapter.",
                   "{month} was a lot: {amt} out. Plot twist month."],
                  "Your highest-spending month was {month} ({amt})."),
    "uncat": (["{amt} is still Uncategorised. Your data needs a little tidying.",
               "Some spend ({amt}) has no category. Sort it for sharper insights.",
               "{amt} is floating with no label. Categorise it and the picture gets clearer."],
              "{amt} of spending has no category yet."),
    "delivery": (["Food delivery apps: {amt}. The delivery partner knows your gate code.",
                  "{amt} on delivery apps. Cooking is a myth, apparently.",
                  "Delivery spend hit {amt}. Your couch thanks you, your wallet doesn't.",
                  "{amt} to Swiggy/Zomato/quick-commerce. Convenience tax paid."],
                 "You spent {amt} on food and quick-delivery apps."),
    "cash": (["{amt} withdrawn as cash. Where did it go? Only the wallet knows.",
              "Cash out: {amt}. Untracked spend is the real mystery.",
              "{amt} in ATM cash. Old school, but hard to track."],
             "{amt} was withdrawn as cash, which can't be tracked further."),
}

# what the biggest spend category says about you
CAT = {
    "food-dining": ["Food & Dining took {amt} ({share}%). Your taste buds are on payroll.",
                    "{amt} on eating out. Foodie era, fully funded.", "Food & Dining is your top spend. Snack budget? Unlimited, apparently.",
                    "{share}% went to food. Respect the hustle of your stomach."],
    "groceries": ["Groceries led at {amt}. Adulting, but make it fresh.", "{amt} on groceries. Stocked fridge, stocked life.",
                  "Groceries took {share}%. Home chef energy."],
    "transportation": ["Transport took {amt}. You're always on the move.", "{amt} on getting around. Cabs, fuel, metro, the whole map.",
                       "Transportation is #1 ({share}%). Main road character."],
    "shopping": ["Shopping topped the list: {amt}. Add to cart is a lifestyle.", "{amt} on shopping. The delivery person knows you by name.",
                 "Shopping took {share}%. Retail therapy is still therapy?"],
    "entertainment": ["Entertainment led at {amt}. Living for the plot.", "{amt} on fun. No regrets, just memories.",
                      "Entertainment took {share}%. Joy is a valid expense."],
    "subscriptions": ["Subscriptions were your biggest spend ({amt}). Streaming royalty.", "{amt} on subscriptions. Autopay is doing a lot.",
                      "Subscriptions took {share}%. Time for a cancel spree?"],
    "education-career": ["Education & Career led at {amt}. Investing in the main character.", "{amt} on learning. Big brain budget.",
                         "Career spend took {share}%. Levelling up, literally."],
    "health-medical": ["Health took {amt}. Wellness first, always.", "{amt} on health and medical. Take care of yourself.",
                       "Health & Medical was {share}%. Necessary, hope you're okay."],
    "personal-care": ["Personal care led at {amt}. Self-care is not optional.", "{amt} on looking and feeling good. Glow maintained.",
                      "Personal Care took {share}%. The glow-up is funded."],
    "bills-utilities": ["Bills & Utilities led at {amt}. Adulting tax paid.", "{amt} on bills. Lights on, Wi-Fi strong.",
                        "Bills took {share}%. The boring stuff that keeps life running."],
    "travel": ["Travel was your top spend ({amt}). Passport era.", "{amt} on travel. Memories > money, honestly.",
               "Travel took {share}%. Wanderlust, fully funded."],
    "gifts-family": ["Gifts & Family led at {amt}. Generous icon behaviour.", "{amt} for family and gifts. Wholesome spend.",
                     "Gifts & Family took {share}%. Love language: giving."],
    "other-expenses": ["Other Expenses topped at {amt}. Mystery spending, mostly.", "{amt} in Other. Maybe give some of it a proper home?",
                       "Other Expenses took {share}%. The miscellaneous drawer is full."],
    "uncategorised": ["Uncategorised is the biggest bucket ({amt}). Sort it and see the real story.",
                      "{amt} has no category. The analysis is guessing a bit."],
}
CAT_ANY = ["{cat} took the biggest slice: {amt} ({share}%).", "{cat} led your spending at {amt}.",
           "Top spend: {cat}, {share}% of the total."]
CAT_PLAIN = "{cat} was your biggest spend: {amt} ({share}% of money out)."


def phrase_count() -> int:
    n = sum(len(v[0]) for v in VERDICT.values()) + sum(len(v[0]) for v in P.values())
    return n + sum(len(v) for v in CAT.values()) + len(CAT_ANY)


def insights(c: dict, limit: int = 6) -> list[dict]:
    f, seed = c["fig"], (c["view"], c["period"])
    cands: list[tuple[int, str, str, dict]] = []   # (priority, key, tone, values)

    def add(prio, key, tone, **v):
        cands.append((prio, key, tone, v))

    spend_cats = [x for x in c["categories"] if x["type"] != "investment"]
    d = c["delta"]
    if d and d["spent"] is not None:
        v = {"pct": abs(d["spent"]), "prev": c["prev_label"], "diff": short(abs(d["spent_diff"]))}
        if d["spent"] >= 20:
            add(95, "up_big", "bad", **v)
        elif d["spent"] >= 5:
            add(70, "up_small", "warn", **v)
        elif d["spent"] <= -20:
            add(92, "down_big", "good", **v)
        elif d["spent"] <= -5:
            add(68, "down_small", "good", **v)
        else:
            add(50, "flat", "info", **v)
        top_name = spend_cats[0]["name"] if spend_cats else None
        if d["riser"] and d["riser"]["amount"] >= 50_000 and d["riser"]["name"] != top_name:
            add(66, "riser", "warn", cat=d["riser"]["name"], amt=short(d["riser"]["amount"]))
    if spend_cats and spend_cats[0]["amount"]:
        top = spend_cats[0]
        add(90, "cat:" + (top["slug"] if top["slug"] in CAT else "any"), "info",
            cat=top["name"], amt=short(top["amount"]), share=round(top["share"]))
    fq = c["frequent"]
    if fq and fq["count"] >= 3:
        add(80, "frequent", "info", payee=fq["name"], n=fq["count"], amt=short(fq["amount"]))
    if c["biggest"]:
        b = c["biggest"][0]
        if not f["spent"] or b["amount"] >= 0.08 * f["spent"]:
            add(72, "big", "info", payee=b["payee"], amt=short(b["amount"]))
    if c["view"] == "month" and c["days"] >= 20:
        if c["no_spend"] == 0:
            add(55, "allspend", "warn")
        elif c["best_streak"] >= 4:
            add(62, "streak", "good", n=c["best_streak"])
        else:
            add(58, "nospend", "good", n=c["no_spend"])
    elif c["view"] != "month" and c["best_streak"] >= 5:
        add(48, "streak", "good", n=c["best_streak"])
    r = c["we_ratio"]
    if r and r >= 1.3:
        add(64, "weekend", "warn", x=r)
    elif r and r <= 0.75:
        add(40, "weekday", "info")
    if c["small_n"] >= 8:
        add(63, "small", "warn", n=c["small_n"], amt=short(c["small_sum"]))
    if c["subs_monthly"] >= 30_000 and c["subs"]:
        add(60, "subs", "info", amt=short(c["subs_monthly"]), yearly=short(c["subs_monthly"] * 12))
    if f["invested"]:
        add(76, "invest", "good", amt=short(f["invested"]),
            pct=round(f["invested"] / f["received"] * 100) if f["received"] else 0)
    elif f["received"] and f["spent"]:
        add(35, "noinvest", "info")
    if c["late_share"] is not None:
        if c["late_share"] >= 35:
            add(57, "late", "warn", pct=c["late_share"])
        elif c["late_share"] <= 12:
            add(38, "early", "info")
    s = c["salary"]
    if s:
        if s["days"] is not None and s["days"] <= 20:
            add(78, "salary_fast", "bad", amt=short(s["amount"]), days=max(s["days"], 1))
        elif s["days"] is None and f["spent"]:
            add(52, "salary_last", "good", amt=short(s["amount"]))
    if c["rising"]:
        add(85, "rising", "bad")
    if c["wrapped"]:
        add(74, "best_month", "good", month=c["wrapped"]["best_month"]["label"], amt=short(c["wrapped"]["best_month"]["saved"]))
        add(54, "big_month", "info", month=c["wrapped"]["big_month"]["label"], amt=short(c["wrapped"]["big_month"]["spent"]))
    if c["delivery"] >= 100_000:
        add(61, "delivery", "warn", amt=short(c["delivery"]))
    big_atm = bool(c["biggest"]) and c["biggest"][0]["payee"] == "ATM WITHDRAWAL"
    if c["cash"] and f["spent"] and c["cash"] >= 0.1 * f["spent"] and not big_atm:
        add(46, "cash", "info", amt=short(c["cash"]))
    if c["uncat"] and f["spent"] and c["uncat"] >= 0.1 * f["spent"]:
        add(88, "uncat", "warn", amt=short(c["uncat"]))

    out = []
    for prio, key, tone, v in sorted(cands, key=lambda x: -x[0])[:limit]:
        if key.startswith("cat:"):
            slug = key[4:]
            pool, plain = (CAT[slug] if slug in CAT else CAT_ANY), CAT_PLAIN
        else:
            pool, plain = P[key]
        out.append({"key": key, "tone": tone, "genz": _pick(pool, *seed, key).format(**v), "plain": plain.format(**v)})
    return out
