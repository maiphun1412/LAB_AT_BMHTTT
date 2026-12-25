package week_05;

public final class MD5Util {
    private MD5Util() {}
    public static String md5(String text) throws Exception {
        return HashUtil.hashText(text, "MD5");
    }
}
