package week_04;

import java.net.Socket;
import java.util.Scanner;

public class socket_Client {

    public static void main(String[] args) throws Exception {
        String host = args.length > 0 ? args[0] : "127.0.0.1";
        int port = args.length > 1 ? Integer.parseInt(args[1]) : SocketProtocol.DEFAULT_PORT;
        try (Socket socket = new Socket(host, port); SocketProtocol.Channel ch = SocketProtocol.client(socket)) {
            System.out.println("CLIENT: da ket noi " + host + ":" + port + " | khoa AES (van tay) = " + ch.keyFingerprint());
            Scanner sc = new Scanner(System.in, "UTF-8");
            while (true) {
                System.out.print("Nhap thong diep (exit de thoat): ");
                if (!sc.hasNextLine()) {
                    break;
                }
                String text = sc.nextLine();
                if (text.equalsIgnoreCase("exit")) {
                    break;
                }
                System.out.println("  Da gui ciphertext: " + ch.send(text));
            }
        }
        System.out.println("CLIENT: da ngat ket noi.");
    }
}
