package week_04;

import java.net.ServerSocket;
import java.net.Socket;

public class socket_Server {

    public static void main(String[] args) throws Exception {
        int port = args.length > 0 ? Integer.parseInt(args[0]) : SocketProtocol.DEFAULT_PORT;
        try (ServerSocket server = new ServerSocket(port)) {
            System.out.println("SERVER: dang nghe cong TCP " + port + " ...");
            while (true) {
                try (Socket socket = server.accept(); SocketProtocol.Channel ch = SocketProtocol.server(socket)) {
                    System.out.println("Client ket noi tu " + socket.getRemoteSocketAddress()
                            + " | khoa AES (van tay) = " + ch.keyFingerprint());
                    while (true) {
                        String plain = ch.receive();
                        System.out.println("  Ciphertext nhan duoc: " + ch.lastCiphertext);
                        System.out.println("  Plaintext giai ma   : " + plain);
                    }
                } catch (java.io.EOFException ex) {
                    System.out.println("Client da ngat ket noi. Cho client moi...");
                } catch (Exception ex) {
                    System.out.println("Loi ket noi: " + ex);
                }
            }
        }
    }
}
