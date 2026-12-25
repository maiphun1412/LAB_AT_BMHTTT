package week_05;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

public final class FileHashUtil {
    private FileHashUtil() {}

    public static String sha256(Path file) throws Exception {
        return HashUtil.hashFile(file, "SHA-256");
    }

    public static Path sidecar(Path file) {
        return file.resolveSibling(file.getFileName() + ".sha256");
    }

    public static Path saveHash(Path file) throws Exception {
        Path side = sidecar(file);
        Files.writeString(side, sha256(file) + "  " + file.getFileName() + System.lineSeparator(), StandardCharsets.UTF_8);
        return side;
    }

    public static boolean verify(Path file) throws Exception {
        Path side = sidecar(file);
        if (!Files.exists(side)) {
            throw new IllegalStateException("Chưa có tệp " + side.getFileName() + ". Hãy bấm Save Hash trước.");
        }
        String saved = Files.readString(side, StandardCharsets.UTF_8).trim().split("\\s+")[0];
        return saved.equalsIgnoreCase(sha256(file));
    }
}
