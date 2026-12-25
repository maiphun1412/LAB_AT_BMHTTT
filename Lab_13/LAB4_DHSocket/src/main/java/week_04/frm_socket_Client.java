package week_04;

import java.awt.FlowLayout;
import java.awt.Font;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.net.Socket;
import javax.swing.BorderFactory;
import javax.swing.JButton;
import javax.swing.JFrame;
import javax.swing.JLabel;
import javax.swing.JOptionPane;
import javax.swing.JPanel;
import javax.swing.JScrollPane;
import javax.swing.JTextArea;
import javax.swing.JTextField;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;

public class frm_socket_Client extends JFrame {

    private SocketProtocol.Channel channel;

    private JTextField txt_host;
    private JTextField txt_port;
    private JButton btn_connect;
    private JButton btn_disconnect;
    private JTextArea txt_message;
    private JButton btn_send;
    private JTextArea txt_log;
    private JLabel lbl_status;

    public frm_socket_Client() {
        initComponents();
        setLocationRelativeTo(null);
        btn_send.setEnabled(false);
        btn_disconnect.setEnabled(false);
    }

    private void initComponents() {
        setTitle("Socket Client - DH + AES-GCM");
        setDefaultCloseOperation(JFrame.DISPOSE_ON_CLOSE);

        JPanel root = new JPanel(new GridBagLayout());
        root.setBorder(BorderFactory.createEmptyBorder(14, 16, 14, 16));
        GridBagConstraints g = new GridBagConstraints();
        g.insets = new Insets(5, 6, 5, 6);
        g.fill = GridBagConstraints.HORIZONTAL;

        JLabel title = new JLabel("TCP SOCKET CLIENT (DIFFIE-HELLMAN + AES-GCM)");
        title.setFont(new Font("Segoe UI", Font.BOLD, 17));
        g.gridx = 0; g.gridy = 0; g.weightx = 1.0;
        root.add(title, g);

        JPanel bar = new JPanel(new FlowLayout(FlowLayout.LEFT, 8, 0));
        txt_host = new JTextField("127.0.0.1", 12);
        txt_port = new JTextField("12345", 6);
        btn_connect = new JButton("Connect");
        btn_disconnect = new JButton("Disconnect");
        bar.add(new JLabel("Server IP:")); bar.add(txt_host);
        bar.add(new JLabel("Port:")); bar.add(txt_port);
        bar.add(btn_connect); bar.add(btn_disconnect);
        g.gridy = 1; root.add(bar, g);

        g.gridy = 2; root.add(new JLabel("Thông điệp:"), g);
        txt_message = new JTextArea(3, 52); txt_message.setLineWrap(true);
        g.gridy = 3; g.weighty = 0.35; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_message), g);

        JPanel sendBar = new JPanel(new FlowLayout(FlowLayout.LEFT, 0, 0));
        btn_send = new JButton("Send to Server");
        sendBar.add(btn_send);
        g.gridy = 4; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(sendBar, g);

        g.gridy = 5; root.add(new JLabel("Nhật ký phía Client:"), g);
        txt_log = new JTextArea(6, 52); txt_log.setLineWrap(true); txt_log.setEditable(false);
        g.gridy = 6; g.weighty = 0.65; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_log), g);

        lbl_status = new JLabel("Chưa kết nối.");
        g.gridy = 7; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(lbl_status, g);

        btn_connect.addActionListener(evt -> {
            try {
                String host = txt_host.getText().trim();
                int port = Integer.parseInt(txt_port.getText().trim());
                Socket socket = new Socket(host, port);
                channel = SocketProtocol.client(socket);
                txt_log.append("Đã kết nối " + host + ":" + port + " | vân tay khóa AES = " + channel.keyFingerprint() + "\n");
                btn_connect.setEnabled(false);
                btn_send.setEnabled(true);
                btn_disconnect.setEnabled(true);
                lbl_status.setText("Đã kết nối. " + HistoryDao.tryInsert("Client", "CONNECT " + host + ":" + port, "SUCCESS"));
            } catch (Exception ex) {
                HistoryDao.tryInsert("Client", "CONNECT", "FAIL");
                JOptionPane.showMessageDialog(this, "Không kết nối được (Server đã Start chưa?): " + ex.getMessage(),
                        "Lỗi", JOptionPane.ERROR_MESSAGE);
            }
        });
        btn_send.addActionListener(evt -> {
            String message = txt_message.getText();
            if (message.isEmpty()) {
                JOptionPane.showMessageDialog(this, "Hãy nhập thông điệp.");
                return;
            }
            try {
                String ciphertext = channel.send(message);
                txt_log.append("Đã gửi ciphertext: " + ciphertext + "\n");
                lbl_status.setText("Đã gửi " + message.length() + " ký tự. " + HistoryDao.tryInsert("Client", "SEND", "SUCCESS"));
            } catch (Exception ex) {
                HistoryDao.tryInsert("Client", "SEND", "FAIL");
                JOptionPane.showMessageDialog(this, ex.getMessage(), "Lỗi", JOptionPane.ERROR_MESSAGE);
            }
        });
        btn_disconnect.addActionListener(evt -> {
            try { channel.close(); } catch (Exception ignored) {}
            channel = null;
            txt_log.append("Đã ngắt kết nối.\n");
            btn_connect.setEnabled(true);
            btn_send.setEnabled(false);
            btn_disconnect.setEnabled(false);
            lbl_status.setText("Đã ngắt kết nối. " + HistoryDao.tryInsert("Client", "DISCONNECT", "SUCCESS"));
        });

        setContentPane(root);
        setSize(700, 460);
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> {
            try { UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName()); } catch (Exception ignored) {}
            new frm_socket_Client().setVisible(true);
        });
    }
}
