"""Observation-only policies for the bundled fixtures. No seed or opponent identity."""

from __future__ import annotations

from dataclasses import dataclass

from xmage_poc.transport import advance_action

FLIERS = {"Healer's Hawk", "Serra Angel"}
FIRST = {"Youthful Knight", "Blood Ogre"}
BURN = {"Shock": 2, "Lightning Strike": 3}
PUMP = {"Mighty Leap", "Brute Strength"}
REMOVAL = {"Pacifism", "Reprisal"}


@dataclass(frozen=True)
class Style:
    attack: str
    block: str
    burn: str
    timing: str
    keep: str
    curve: str


# Dimensions are crossed differently by each policy. All use the same basic rules
# for recognizing cards and legal targets. The script is the unchanged host policy.
STYLES = {
    "Race": Style("all", "lethal", "face", "early", "loose", "small"),
    "Raid": Style("all", "trade", "kill", "combat", "normal", "large"),
    "Guard": Style("safe", "all", "hold", "combat", "strict", "large"),
    "Trade": Style("trade", "trade", "kill", "early", "loose", "small"),
    "Tempo": Style("lead", "safe", "hold", "combat", "normal", "large"),
    "Swarm": Style("wide", "lethal", "face", "combat", "strict", "small"),
    "Start": Style("trade", "all", "face", "early", "loose", "large"),
}
PANEL = ("Race", "Raid", "Guard", "Trade", "Tempo", "Swarm")
SCRIPT = "scripted_v1"
REFERENCES = ("Race", "Guard", "Raid", "Swarm")


def power(card):
    return int(card.get("power") or 0)


def life(card):
    return int(card.get("toughness") or 0) - int(card.get("damage") or 0)


def value(card):
    return 2 * power(card) + life(card) + 2 * (card["name"] in FLIERS | FIRST)


def creatures(zone):
    return {i: c for i, c in zone.items() if "CREATURE" in c["cardTypes"]}


def trades(a, b):
    """Would a kill b in simple unassisted combat? Ignore tricks and double blocks."""
    return power(a) >= life(b) and not (
        b["name"] in FIRST and a["name"] not in FIRST and power(b) >= life(a)
    )


def obstructs(b, a):
    return not b.get("tapped") and (a["name"] not in FLIERS or b["name"] in FLIERS)


class Controller:
    def __init__(self, style):
        self.style = style  # None is the stock controller
        self.pending = None

    def __call__(self, o):
        if self.style is None:
            return advance_action(o)
        acts = o["actions"]
        if len(acts) == 1:
            return acts[0]["index"]
        kinds = {}
        for a in acts:
            kinds.setdefault(a["kind"], []).append(a)

        def choose(k):
            return kinds[k][0]["index"]

        s = self.style
        view = o["view"]
        hand = view["myHand"]
        own, opp = sorted(
            view["players"], key=lambda p: p["playerId"] != o["player_id"]
        )
        mine = creatures(own["battlefield"])
        theirs = creatures(opp["battlefield"])
        attacks = {
            k: v
            for g in view["combat"]
            for k, v in g["attackers"].items()
            if not g["isBlocked"]
        }
        incoming = sum(map(power, attacks.values()))
        if "no" in kinds:
            if (o.get("message") or "").startswith("Mulligan"):
                lands = sum("LAND" in c["cardTypes"] for c in hand.values())
                lo, hi = {"loose": (0, 7), "normal": (1, 5), "strict": (2, 4)}[s.keep]
                # At most one mulligan. XMage's prompt states the next hand size.
                if "6 cards" in o["message"] and not lo <= lands <= hi:
                    return choose("yes")
            return choose("no")
        if "attack" in kinds:

            def willing(a):
                enemy = [b for b in theirs.values() if obstructs(b, a)]
                if s.attack == "all" or a["name"] == "Serra Angel":
                    return True
                if s.attack == "wide" and len(mine) > len(theirs) + 1:
                    return True
                if s.attack == "lead" and (
                    own["life"] > opp["life"] + 2
                    or opp["life"] <= sum(map(power, mine.values()))
                ):
                    return True
                return all(
                    not trades(b, a)
                    or (
                        s.attack == "trade"
                        and trades(a, b)
                        and value(b) >= value(a) - 2
                    )
                    for b in enemy
                )

            return next(
                (a["index"] for a in kinds["attack"] if willing(mine[a["value"]])),
                choose("pass"),
            )
        if "block" in kinds:
            ranked = []
            for a in kinds["block"]:
                b = mine[a["value"]]
                for oid, c in attacks.items():
                    if not obstructs(b, c):
                        continue
                    safe = not trades(c, b)
                    kill = trades(b, c)
                    if (
                        s.block == "all"
                        or incoming >= own["life"]
                        or (s.block == "safe" and safe)
                        or (s.block == "trade" and (safe or kill))
                    ):
                        ranked.append(
                            (int(safe) * 8 + int(kill) * 6 + power(c), -a["index"], oid)
                        )
            if ranked:
                # Use the offered order for ties, never the random UUID.
                _, neg_idx, oid = max(ranked, key=lambda x: x[:2])
                self.pending = oid
                return -neg_idx
            return choose("pass")
        if "land" in kinds:
            return choose("land")
        if "cast" in kinds:
            ranked = []
            for a in kinds["cast"]:
                name = a["label"]
                card = hand.get(a["value"], {})
                rank = 0
                if name in BURN:
                    damage = BURN[name]
                    if opp["life"] <= damage:
                        rank = 100
                    elif s.burn != "face" and any(
                        life(c) <= damage for c in theirs.values()
                    ):
                        rank = 60
                    elif (
                        s.burn == "face"
                        or (s.burn == "kill" and not theirs)
                        or opp["life"] <= 5
                    ):
                        rank = 12
                elif name in REMOVAL:
                    if any(
                        name == "Pacifism" or power(c) >= 4 for c in theirs.values()
                    ):
                        rank = 55
                elif name in PUMP or name == "Shelter":
                    if mine and (
                        s.timing == "early"
                        or (view.get("step") == "DECLARE_BLOCKERS" and view["combat"])
                        or (
                            name == "Shelter"
                            and any(
                                c["name"] in set(BURN) | {"Pacifism"}
                                for c in view["stack"].values()
                            )
                        )
                    ):
                        rank = 50 if s.timing == "combat" else 15
                elif name == "Dangerous Wager":
                    if len(hand) <= 2 or all(
                        "LAND" in c["cardTypes"] or c["name"] == name
                        for c in hand.values()
                    ):
                        rank = 8
                elif "CREATURE" in card.get("cardTypes", []):
                    rank = 30 + card["manaValue"] * (1 if s.curve == "large" else -1)
                if rank:
                    ranked.append((rank, -a["index"], name))
            if ranked:
                _, idx, self.pending = max(ranked)
                return -idx
            return choose("pass")
        if "target" in kinds:
            targets = kinds["target"]
            by_id = {a["value"]: a["index"] for a in targets}
            if self.pending in by_id:
                return by_id[self.pending]

            def best(cards, score=value):
                options = [a for a in targets if a["value"] in cards]
                return (
                    max(options, key=lambda a: score(cards[a["value"]]))["index"]
                    if options
                    else None
                )

            if "discard" in (o["message"] or "").lower() or any(
                k in hand for k in by_id
            ):
                lands = sum(
                    "LAND" in c["cardTypes"] for c in own["battlefield"].values()
                )
                ix = best(
                    hand,
                    lambda c: (
                        (12 if lands >= 4 else -6)
                        if "LAND" in c["cardTypes"]
                        else (9 if c["name"] == "Dangerous Wager" else -c["manaValue"])
                    ),
                )
                if ix is not None:
                    return ix
            if self.pending in BURN:
                dmg = BURN[self.pending]
                if s.burn != "face" and opp["life"] > dmg:
                    ix = best({i: c for i, c in theirs.items() if life(c) <= dmg})
                    if ix is not None:
                        return ix
            if opp["playerId"] in by_id:
                return by_id[opp["playerId"]]
            if self.pending in PUMP or self.pending == "Shelter":
                in_combat = {
                    k
                    for g in view["combat"]
                    for zone in ("attackers", "blockers")
                    for k in g[zone]
                }
                ix = best(
                    mine,
                    lambda c: (
                        value(c)
                        + 20 * (c["id"] in in_combat)
                        - 10 * bool(c.get("summoningSickness"))
                    ),
                )
            else:
                ix = best(theirs)
            if ix is not None:
                return ix
        if "choice" in kinds:
            desired = (
                "Red"
                if any(c["name"] in BURN for c in view["stack"].values())
                else "White"
            )
            return next(
                (a["index"] for a in kinds["choice"] if a["label"] == desired),
                choose("choice"),
            )
        return advance_action(o)
