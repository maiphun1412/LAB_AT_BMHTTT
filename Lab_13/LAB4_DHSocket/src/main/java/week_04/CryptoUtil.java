package week_04;

import java.nio.charset.StandardCharsets;
import java.security.KeyFactory;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.MessageDigest;
import java.security.PrivateKey;
import java.security.PublicKey;
import java.security.SecureRandom;
import java.security.spec.X509EncodedKeySpec;
import java.util.Arrays;
import java.util.Base64;
import javax.crypto.Cipher;
import javax.crypto.KeyAgreement;
import javax.crypto.interfaces.DHPublicKey;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.IvParameterSpec;
import javax.crypto.spec.SecretKeySpec;

/** Tiện ích Lab 4: Diffie-Hellman, tạo khóa phiên, DES (minh họa) và AES-GCM (dùng cho socket). */
public final class CryptoUtil {

    private static final SecureRandom RANDOM = new SecureRandom();

    private CryptoUtil() {
    }

    public static String toHex(byte[] data) {
        StringBuilder sb = new StringBuilder();
        for (byte b : data) {
            sb.append(String.format("%02X", b & 0xFF));
        }
        return sb.toString();
    }

    public static byte[] fromHex(String hex) {
        String s = hex.trim();
        if (s.isEmpty() || s.length() % 2 != 0 || !s.matches("[0-9A-Fa-f]+")) {
            throw new IllegalArgumentException("Khóa HEX không hợp lệ.");
        }
        byte[] out = new byte[s.length() / 2];
        for (int i = 0; i < out.length; i++) {
            out[i] = (byte) Integer.parseInt(s.substring(2 * i, 2 * i + 2), 16);
        }
        return out;
    }

    public static String toBase64(byte[] data) {
        return Base64.getEncoder().encodeToString(data);
    }

    public static byte[] fromBase64(String s) {
        try {
            return Base64.getDecoder().decode(s.trim());
        } catch (IllegalArgumentException ex) {
            throw new IllegalArgumentException("Dữ liệu không phải Base64 hợp lệ.");
        }
    }

    public static KeyPair generateDhKeyPair() throws Exception {
        KeyPairGenerator gen = KeyPairGenerator.getInstance("DH");
        gen.initialize(2048);
        return gen.generateKeyPair();
    }

    public static KeyPair generateDhKeyPair(PublicKey peer) throws Exception {
        KeyPairGenerator gen = KeyPairGenerator.getInstance("DH");
        gen.initialize(((DHPublicKey) peer).getParams());
        return gen.generateKeyPair();
    }

    public static PublicKey importPublicKey(byte[] x509) throws Exception {
        return KeyFactory.getInstance("DH").generatePublic(new X509EncodedKeySpec(x509));
    }

    public static byte[] sharedSecret(PrivateKey mine, PublicKey peer) throws Exception {
        KeyAgreement ka = KeyAgreement.getInstance("DH");
        ka.init(mine);
        ka.doPhase(peer, true);
        return ka.generateSecret();
    }

    public static String fingerprint(byte[] secret) throws Exception {
        return toHex(MessageDigest.getInstance("SHA-256").digest(secret)).substring(0, 16);
    }

    public static byte[] deriveDesKey(byte[] secret) throws Exception {
        MessageDigest sha = MessageDigest.getInstance("SHA-256");
        sha.update("LAB4-DES".getBytes(StandardCharsets.US_ASCII));
        return Arrays.copyOf(sha.digest(secret), 8);
    }

    public static byte[] deriveAesKey(byte[] secret) throws Exception {
        MessageDigest sha = MessageDigest.getInstance("SHA-256");
        sha.update("LAB4-AES".getBytes(StandardCharsets.US_ASCII));
        return Arrays.copyOf(sha.digest(secret), 16);
    }

    public static String encryptDes(String text, String keyHex) throws Exception {
        byte[] iv = new byte[8];
        RANDOM.nextBytes(iv);
        Cipher c = Cipher.getInstance("DES/CBC/PKCS5Padding");
        c.init(Cipher.ENCRYPT_MODE, desKey(keyHex), new IvParameterSpec(iv));
        byte[] enc = c.doFinal(text.getBytes(StandardCharsets.UTF_8));
        byte[] out = new byte[8 + enc.length];
        System.arraycopy(iv, 0, out, 0, 8);
        System.arraycopy(enc, 0, out, 8, enc.length);
        return toBase64(out);
    }

    public static String decryptDes(String encoded, String keyHex) throws Exception {
        byte[] all = fromBase64(encoded);
        if (all.length < 16) {
            throw new IllegalArgumentException("Bản mã quá ngắn.");
        }
        Cipher c = Cipher.getInstance("DES/CBC/PKCS5Padding");
        c.init(Cipher.DECRYPT_MODE, desKey(keyHex), new IvParameterSpec(Arrays.copyOf(all, 8)));
        return new String(c.doFinal(all, 8, all.length - 8), StandardCharsets.UTF_8);
    }

    private static SecretKeySpec desKey(String keyHex) {
        byte[] key = fromHex(keyHex);
        if (key.length != 8) {
            throw new IllegalArgumentException("Khóa DES phải 8 byte = 16 ký tự HEX. Bấm Open Alice's Key / Open Bob's Key.");
        }
        return new SecretKeySpec(key, "DES");
    }

    public static String encryptAesGcm(String plain, byte[] aesKey) throws Exception {
        byte[] iv = new byte[12];
        RANDOM.nextBytes(iv);
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.ENCRYPT_MODE, new SecretKeySpec(aesKey, "AES"), new GCMParameterSpec(128, iv));
        byte[] enc = c.doFinal(plain.getBytes(StandardCharsets.UTF_8));
        byte[] out = new byte[12 + enc.length];
        System.arraycopy(iv, 0, out, 0, 12);
        System.arraycopy(enc, 0, out, 12, enc.length);
        return toBase64(out);
    }

    public static String decryptAesGcm(String encoded, byte[] aesKey) throws Exception {
        byte[] all = fromBase64(encoded);
        if (all.length < 28) {
            throw new IllegalArgumentException("Bản mã không hợp lệ.");
        }
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.DECRYPT_MODE, new SecretKeySpec(aesKey, "AES"), new GCMParameterSpec(128, all, 0, 12));
        return new String(c.doFinal(all, 12, all.length - 12), StandardCharsets.UTF_8);
    }
}
