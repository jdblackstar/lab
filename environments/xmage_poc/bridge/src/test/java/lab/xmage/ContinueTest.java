package lab.xmage;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import mage.constants.PhaseStep;
import mage.game.GameOptions;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

import static org.junit.Assert.*;

public class ContinueTest {
    @Rule public TemporaryFolder temp = new TemporaryFolder();

    @Test public void continuationIsAnIndependentRecording() throws Exception {
        Path source = temp.newFolder("source").toPath();
        Path out = source.resolveSibling("continued");
        Path deck = temp.newFile("discard.txt").toPath();
        Files.write(deck, Arrays.asList("30 Swamp", "30 One with Nothing"));
        Path otherDeck = temp.newFile("other-lands.txt").toPath();
        Files.write(otherDeck, Arrays.asList("30 Forest", "30 Island"));
        // Keep both hands, play a Swamp, then discard the active player's hand.
        StringBuilder answers = new StringBuilder();
        for (int n = 1; n <= 32; n++) answers.append("{\"decision\":").append(n).append(",\"action\":0}\n");
        byte[] input = answers.toString().getBytes(StandardCharsets.UTF_8);
        InputStream in = System.in;
        PrintStream stdout = System.out;
        try {
            System.setOut(new PrintStream(new ByteArrayOutputStream()));
            System.setIn(new ByteArrayInputStream(input));
            GameOptions options = new GameOptions();
            options.stopOnTurn = 2;
            options.stopAtStep = PhaseStep.UNTAP;
            PocMain.playGame(new String[]{source.toString(), "7", deck.toString(), otherDeck.toString()}, options);

            Resume.Recording original = new Resume.Recording(source);
            // Decision 3 is the first priority prompt after both mulligans.
            assertThrows(FileAlreadyExistsException.class, () -> Resume.continueGame(original, 3,
                Collections.singletonMap("output", source.toString())));
            System.setIn(new ByteArrayInputStream(input));
            Map<String, String> continuation = new HashMap<>();
            continuation.put("output", out.toString());
            continuation.put("turn-cap", "1");
            continuation.put("shuffle-seed", "19");
            JsonObject result = Resume.continueGame(original, 3, continuation);
            Resume.Recording continued = new Resume.Recording(out);
            assertEquals(3, continued.manifest.get("source_decision").getAsInt());
            assertEquals(original.decision(3).get("actor"), continued.decision(1).get("actor"));
            assertEquals(original.decisions.size() - 2, continued.decisions.size());
            assertEquals(continued.decisions.size(), result.get("decisions").getAsInt());
            PocMain.main(new String[]{"verify", out.toString()});

            RecordedGame before = original.saved(original.decision(3));
            RecordedGame after = continued.saved(continued.decision(1));
            assertEquals(Integer.valueOf(2), after.getOptions().stopOnTurn);
            assertEquals(19, continued.manifest.get("shuffle_seed").getAsLong());
            JsonObject streams = continued.manifest.getAsJsonObject("shuffle_streams");
            for (UUID id : before.getPlayers().keySet()) {
                BridgePlayer saved = (BridgePlayer) before.getPlayer(id);
                BridgePlayer restored = (BridgePlayer) after.getPlayer(id);
                JsonObject stream = streams.getAsJsonObject(id.toString());
                assertEquals(saved.deckSeed * 1_000_003L + 20, restored.deckSeed);
                assertEquals(restored.deckSeed, stream.get("deck_seed").getAsLong());
                assertEquals(restored.shuffles, stream.get("shuffle_ordinal").getAsLong());
            }

            Resume.setContinuationCap(after, 0);
            assertNull(after.getOptions().stopOnTurn);
            assertEquals(PhaseStep.UNTAP, after.getOptions().stopAtStep);

            Path next = source.resolveSibling("chained");
            continuation.put("output", next.toString());
            continuation.remove("shuffle-seed");
            System.setIn(new ByteArrayInputStream(input));
            // Both seats get end-step priority, but only one can test an opponent hand.
            Resume.continueGame(continued, continued.decisions.size() - 1, continuation);
            Resume.Recording chained = new Resume.Recording(next);
            assertEquals(streams, chained.manifest.get("shuffle_streams"));
            assertEquals(19, chained.manifest.get("shuffle_seed").getAsLong());
            ByteArrayOutputStream report = new ByteArrayOutputStream();
            System.setOut(new PrintStream(report));
            PocMain.main(new String[]{"verify", next.toString()});
            JsonObject audit = JsonParser.parseString(report.toString("UTF-8")).getAsJsonObject();
            assertEquals(2, audit.get("counterfactual_seats").getAsInt());
            assertEquals(1, audit.get("hand_swap_seats").getAsInt());
        } finally {
            System.setIn(in);
            System.setOut(stdout);
        }
    }
}
