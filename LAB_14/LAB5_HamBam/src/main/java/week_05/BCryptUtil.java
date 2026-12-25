package week_05;

import org.mindrot.jbcrypt.BCrypt;

public final class BCryptUtil {
    public static final int COST = 12;
    private BCryptUtil() {}

    public static String hash(String password) {
        if (password.length() < 8) {
            throw new IllegalArgumentException("Mật khẩu phải có ít nhất 8 ký tự.");
        }
        return BCrypt.hashpw(password, BCrypt.gensalt(COST));
    }

    public static boolean verify(String password, String hash) {
        if (hash == null || !hash.startsWith("$2")) {
            throw new IllegalArgumentException("Chuỗi BCrypt không hợp lệ (phải bắt đầu bằng $2).");
        }
        return BCrypt.checkpw(password, hash);
    }
}
