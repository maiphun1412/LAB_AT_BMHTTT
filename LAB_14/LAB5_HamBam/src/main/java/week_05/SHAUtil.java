package week_05;

public final class SHAUtil {
    private SHAUtil() {}
    public static String sha1(String text) throws Exception { return HashUtil.hashText(text, "SHA-1"); }
    public static String sha256(String text) throws Exception { return HashUtil.hashText(text, "SHA-256"); }
    public static String sha512(String text) throws Exception { return HashUtil.hashText(text, "SHA-512"); }
}
