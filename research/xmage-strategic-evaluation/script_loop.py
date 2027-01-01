"""Bounded, model-free reproduction of the script's non-progress at seed 5058."""

from hashlib import sha256
import json
from pathlib import Path
import tempfile

from xmage_poc.transport import GameSession, ROOT, advance_action

FILE = Path(__file__).resolve().parent / "data/script_loop.json"
FIRST = 438
SEED = 5058


def signature(o):
    """Ignore object IDs. Require the same seat, stage and ordered labeled menus."""
    return (
        json.dumps(
            [
                o["player"],
                o["view"]["turn"],
                o["view"].get("step"),
                o["query_type"],
                [[a["kind"], a["label"]] for a in o["actions"]],
            ],
            ensure_ascii=True,
        ).encode()
        + b"\n"
    )


def verify_menu(obs, index):
    assert obs["player"] == "player_b" and obs["view"]["turn"] == 17
    assert obs["view"]["step"] == "DECLARE_BLOCKERS"
    actions = obs["actions"]
    if index == 0:
        assert [q["kind"] for q in actions] == ["block", "remove_blocker", "pass"]
        assert actions[0]["label"] == "Choose blocker Youthful Knight"
        assert actions[1]["label"] == "Remove Serra Angel from combat selection"
    else:
        assert [q["kind"] for q in actions] == ["cancel"]
    assert advance_action(obs) == 0


class Loop:
    """Additional checks during streaming audit of the interrupted recording only."""

    def __init__(self):
        self.actions = []
        self.digest = sha256()
        self.menus = {}
        self.tail = 0
        self.partial_bytes = 0

    def observe(self, obs, act):
        n = obs["decision"]
        idx = act["response"]["action"]
        if obs["player"] == "player_b":
            assert advance_action(obs) == idx
        if n < FIRST:
            self.actions.append(idx)
            self.digest.update(signature(obs))
            return
        k = (n - FIRST) % 2
        verify_menu(obs, k)
        key = (signature(obs), act["selected"]["value"])
        expected = self.menus.setdefault(k, key)
        assert key == expected
        self.tail += 1

    def partial(self, stream, n, seat):
        assert n == FIRST + self.tail and seat == "player_b"
        try:
            next(stream)
        except json.JSONDecodeError as e:
            assert e.doc and not e.doc.endswith("\n")
            self.partial_bytes = len(e.doc.encode())
        else:
            raise ValueError("Expected exactly one torn final script observation")

    def result(self):
        assert self.partial_bytes and self.tail > 128 and self.tail % 2 == 0
        assert len(self.actions) == FIRST - 1
        return dict(
            seed=SEED,
            role=2,
            first_block=FIRST,
            turn=17,
            script_pairs=self.tail // 2,
            partial_script_bytes=self.partial_bytes,
            menu_digest=self.digest.hexdigest(),
            indices=self.actions,
        )


def replay(spec, pairs):
    """Terminate before the next action, irrespective of which player would win."""
    assert (
        spec["seed"] == SEED and spec["role"] == 2 and len(spec["indices"]) == FIRST - 1
    )
    assert 0 <= pairs <= 64
    with tempfile.TemporaryDirectory(prefix="xse-blocker-") as tmp:
        session = GameSession(
            Path(tmp) / "replay",
            SEED,
            deck_a=ROOT / "decks/red.txt",
            deck_b=ROOT / "decks/white.txt",
            recording_mode="benchmark",
            starting_player="player_a",
        )
        try:
            digest = sha256()
            for n, action in enumerate(spec["indices"], 1):
                obs = session.receive()["observation"]
                assert obs["decision"] == n
                digest.update(signature(obs))
                if obs["player"] == "player_b":
                    assert advance_action(obs) == action
                session.send(obs, action)
            assert digest.hexdigest() == spec["menu_digest"]
            for step in range(2 * pairs):
                obs = session.receive()["observation"]
                verify_menu(obs, step % 2)
                session.send(obs, advance_action(obs))
            obs = session.receive()["observation"]
            verify_menu(obs, 0)
            session.send(obs, 2)
            following = session.receive()["observation"]
            assert following["player"] == "player_a"
            assert following["view"]["step"] == "DECLARE_BLOCKERS"
            print(
                "Verified prefix",
                FIRST - 1,
                "repeated pairs",
                pairs,
                "pass returns control to player_a",
            )
        finally:
            session.close()


if __name__ == "__main__":
    data = json.loads(FILE.read_text())
    for count in (0, 64):
        replay(data, count)
