package lab.xmage;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import mage.cards.Card;
import mage.constants.Zone;
import mage.game.Game;
import mage.players.Player;

import java.io.BufferedReader;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

import static lab.xmage.Json.GSON;
import static lab.xmage.Json.object;

/**
 * The {@code verify} subcommand: restores every full_audit checkpoint, checks it against the
 * recorded summary and delivered views, and tests hidden information for every bridge seat.
 */
final class CheckpointVerifier {
    private final Path internal;
    private final JsonObject manifest;

    private CheckpointVerifier(Path output) throws IOException {
        internal = output.resolve("internal");
        String text = new String(Files.readAllBytes(internal.resolve("manifest.json")), StandardCharsets.UTF_8);
        manifest = JsonParser.parseString(text).getAsJsonObject();
    }

    static void verify(Path output) throws Exception {
        CheckpointVerifier verifier = new CheckpointVerifier(output);
        Set<UUID> bridgePlayers = verifier.bridgePlayers();
        int count = verifier.verifyStates();
        int handSwaps = verifier.verifyDecisions(bridgePlayers);
        System.out.println(GSON.toJson(object("checkpoints_restored", count,
            "counterfactual_seats", bridgePlayers.size(), "hand_swap_seats", handSwaps)));
    }

    /** The manifest's controller seats; older manifests without bridge_players list both players. */
    private Set<UUID> bridgePlayers() {
        if (manifest.has("recording_mode") && !manifest.get("recording_mode").getAsString().equals("full_audit")) {
            throw new IllegalArgumentException("Checkpoint restoration/counterfactual audit requires recording_mode=full_audit; benchmark only retains decision projections");
        }
        Set<UUID> bridgePlayers = new HashSet<>();
        String key = manifest.has("bridge_players") ? "bridge_players" : "players";
        for (JsonElement id : manifest.getAsJsonArray(key)) {
            bridgePlayers.add(UUID.fromString(id.getAsString()));
        }
        return bridgePlayers;
    }

    /** Every restored checkpoint must reproduce its recorded summary; returns the checkpoint count. */
    private int verifyStates() throws Exception {
        int count = 0;
        try (BufferedReader input = Files.newBufferedReader(internal.resolve("states.jsonl"), StandardCharsets.UTF_8)) {
            String line;
            while ((line = input.readLine()) != null) {
                JsonObject recorded = JsonParser.parseString(line).getAsJsonObject();
                Game game = Checkpoints.read(internal.resolve(recorded.get("checkpoint").getAsString()));
                JsonObject restored = GameJson.summary(game);
                for (Map.Entry<String, JsonElement> e : restored.entrySet()) {
                    if (!e.getValue().equals(recorded.get(e.getKey()))) {
                        throw new IllegalStateException("Checkpoint differs: " + recorded.get("sequence") + " field " + e.getKey());
                    }
                }
                count++;
            }
        }
        return count;
    }

    /** Check every delivered view and report how many seats could also test the opponent's hand. */
    private int verifyDecisions(Set<UUID> bridgePlayers) throws Exception {
        boolean continuation = manifest.has("source_decision");
        Set<UUID> reversed = new HashSet<>();
        Set<UUID> swapped = new HashSet<>();
        for (String line : Files.readAllLines(internal.resolve("decisions.jsonl"), StandardCharsets.UTF_8)) {
            JsonObject decision = JsonParser.parseString(line).getAsJsonObject();
            JsonObject obs = decision.getAsJsonObject("observation");
            UUID actor = UUID.fromString(obs.get("player_id").getAsString());
            Path checkpoint = internal.resolve(Checkpoints.fileName(decision.get("state_sequence").getAsInt()));
            Game restored = Checkpoints.read(checkpoint);
            JsonElement expectedView = obs.get("view").deepCopy();
            GameJson.stripClock(expectedView);
            if (!expectedView.equals(GameJson.playerView(restored, actor))) {
                throw new IllegalStateException("Restored checkpoint differs from delivered view at decision " + decision.get("decision"));
            }
            if (!continuation && !obs.get("query_type").getAsString().equals("ASK")) continue;
            if (!reversed.contains(actor) && reverseLibraries(restored)) {
                checkHiddenView(restored, actor, expectedView);
                reversed.add(actor);
            }
            // An empty hand may become swappable after a later draw.
            if (!swapped.contains(actor) && swapHandCard(restored, actor)) {
                checkHiddenView(restored, actor, expectedView);
                swapped.add(actor);
            }
        }
        // Fresh games require the mulligan swap. A continuation can end before the next draw.
        Set<UUID> tested = new HashSet<>(swapped);
        if (continuation) tested.addAll(reversed);
        if (bridgePlayers.isEmpty() || !tested.equals(bridgePlayers)) {
            throw new IllegalStateException("Counterfactual test must cover every controller seat");
        }
        return swapped.size();
    }

    private static void checkHiddenView(Game game, UUID actor, JsonElement expectedView) {
        if (!expectedView.equals(GameJson.playerView(game, actor))) {
            throw new IllegalStateException("Hidden state changed player view for " + actor);
        }
    }

    private static boolean reverseLibraries(Game game) {
        boolean changed = false;
        for (Player p : game.getPlayers().values()) {
            List<Card> original = p.getLibrary().getCards(game);
            if (original.size() < 2) continue;
            for (Card c : original) p.getLibrary().putOnTop(c, game);
            changed = true;
        }
        return changed;
    }

    private static boolean swapHandCard(Game game, UUID actor) {
        Player opponent = game.getPlayers().values().stream()
            .filter(p -> !p.getId().equals(actor))
            .findFirst()
            .get();
        if (opponent.getHand().isEmpty()) return false;
        Card hidden = opponent.getHand().getCards(game).iterator().next();
        Card replacement = opponent.getLibrary().getCards(game).stream()
            .filter(c -> !c.getName().equals(hidden.getName()))
            .findFirst()
            .orElse(null);
        if (replacement == null) return false;
        opponent.getHand().remove(hidden.getId());
        opponent.getLibrary().remove(replacement.getId(), game);
        opponent.getLibrary().putOnTop(hidden, game);
        opponent.getHand().add(replacement);
        replacement.setZone(Zone.HAND, game);
        return true;
    }
}
