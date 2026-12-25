package week_04;

import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.net.Socket;
import java.security.KeyPair;
import java.security.PublicKey;

public final class SocketProtocol {

    public static final int DEFAULT_PORT = 12345;

    private SocketProtocol() {
    }

    public static final class Channel implements AutoCloseable {
        private final Socket socket;
        private final DataInputStream in;
        private final DataOutputStream out;
        private final byte[] key;
        public String lastCiphertext;

        private Channel(Socket socket, DataInputStream in, DataOutputStream out, byte[] key) {
            this.socket = socket;
            this.in = in;
            this.out = out;
            this.key = key;
        }

        public synchronized String send(String message) throws Exception {
            if (message.getBytes(java.nio.charset.StandardCharsets.UTF_8).length > 16000) {
                throw new IllegalArgumentException("Thông điệp quá dài (> 16 000 byte).");
            }
            String c = CryptoUtil.encryptAesGcm(message, key);
            out.writeUTF(c);
            out.flush();
            return c;
        }

        public String receive() throws Exception {
            lastCiphertext = in.readUTF();
            return CryptoUtil.decryptAesGcm(lastCiphertext, key);
        }

        public String keyFingerprint() throws Exception {
            return CryptoUtil.fingerprint(key);
        }

        @Override
        public void close() throws java.io.IOException {
            socket.close();
        }
    }

    public static Channel server(Socket socket) throws Exception {
        DataInputStream in = new DataInputStream(socket.getInputStream());
        DataOutputStream out = new DataOutputStream(socket.getOutputStream());
        socket.setSoTimeout(15000);
        KeyPair kp = CryptoUtil.generateDhKeyPair();
        out.writeUTF(CryptoUtil.toBase64(kp.getPublic().getEncoded()));
        out.flush();
        PublicKey clientPub = CryptoUtil.importPublicKey(CryptoUtil.fromBase64(in.readUTF()));
        byte[] secret = CryptoUtil.sharedSecret(kp.getPrivate(), clientPub);
        socket.setSoTimeout(0);
        return new Channel(socket, in, out, CryptoUtil.deriveAesKey(secret));
    }

    public static Channel client(Socket socket) throws Exception {
        DataInputStream in = new DataInputStream(socket.getInputStream());
        DataOutputStream out = new DataOutputStream(socket.getOutputStream());
        socket.setSoTimeout(15000);
        PublicKey serverPub = CryptoUtil.importPublicKey(CryptoUtil.fromBase64(in.readUTF()));
        KeyPair kp = CryptoUtil.generateDhKeyPair(serverPub);
        out.writeUTF(CryptoUtil.toBase64(kp.getPublic().getEncoded()));
        out.flush();
        byte[] secret = CryptoUtil.sharedSecret(kp.getPrivate(), serverPub);
        socket.setSoTimeout(0);
        return new Channel(socket, in, out, CryptoUtil.deriveAesKey(secret));
    }
}
