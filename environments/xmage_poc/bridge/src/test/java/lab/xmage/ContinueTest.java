package lab.xmage;

import com.google.gson.JsonObject;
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

import static org.junit.Assert.*;

public class ContinueTest {
    @Rule public TemporaryFolder temp = new TemporaryFolder();

    @Test public void continuationIsAnIndependentRecording() throws Exception {
        Path source = temp.newFolder("source").toPath();
        Path out = source.resolveSibling("continued");
        Path deck = temp.newFile("lands.txt").toPath();
        Files.write(deck, Arrays.asList("30 Plains", "30 Mountain"));
        // Keep both hands, play a land, and pass through the first turn.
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
            PocMain.playGame(new String[]{source.toString(), "7", deck.toString(), deck.toString()}, options);

            Resume.Recording original = new Resume.Recording(source);
            // Decision 3 is the first priority prompt after both mulligans.
            assertThrows(FileAlreadyExistsException.class, () -> Resume.continueGame(original, 3,
                Collections.singletonMap("output", source.toString())));
            System.setIn(new ByteArrayInputStream(input));
            JsonObject result = Resume.continueGame(original, 3, Collections.singletonMap("output", out.toString()));
            Resume.Recording continued = new Resume.Recording(out);
            assertEquals(3, continued.manifest.get("source_decision").getAsInt());
            assertEquals(original.decision(3).get("actor"), continued.decision(1).get("actor"));
            assertEquals(original.decisions.size() - 2, continued.decisions.size());
            assertEquals(continued.decisions.size(), result.get("decisions").getAsInt());
            PocMain.main(new String[]{"verify", out.toString()});
        } finally {
            System.setIn(in);
            System.setOut(stdout);
        }
    }
}
