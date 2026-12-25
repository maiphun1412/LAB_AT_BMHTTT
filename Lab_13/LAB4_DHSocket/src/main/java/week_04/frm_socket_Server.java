package week_04;

import java.awt.BorderLayout;
import java.awt.FlowLayout;
import java.awt.Font;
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

public class frm_socket_Server extends JFrame {

    private ServerWorker worker;

    private JTextField txt_port;
    private JButton btn_start;
    private JButton btn_stop;
    private JTextArea txt_log;
    private JLabel lbl_status;

    public frm_socket_Server() {
        initComponents();
        setLocationRelativeTo(null);
        btn_stop.setEnabled(false);
    }

    private void initComponents() {
        setTitle("Socket Server - DH + AES-GCM");
        setDefaultCloseOperation(JFrame.DISPOSE_ON_CLOSE);

        JPanel root = new JPanel(new BorderLayout(8, 8));
        root.setBorder(BorderFactory.createEmptyBorder(14, 16, 14, 16));

        JPanel top = new JPanel(new BorderLayout(4, 6));
        JLabel title = new JLabel("TCP SOCKET SERVER (DIFFIE-HELLMAN + AES-GCM)");
        title.setFont(new Font("Segoe UI", Font.BOLD, 17));
        top.add(title, BorderLayout.NORTH);

        JPanel bar = new JPanel(new FlowLayout(FlowLayout.LEFT, 10, 2));
        txt_port = new JTextField("12345", 8);
        btn_start = new JButton("Start");
        btn_stop = new JButton("Stop");
        bar.add(new JLabel("Port:"));
        bar.add(txt_port);
        bar.add(btn_start);
        bar.add(btn_stop);
        top.add(bar, BorderLayout.CENTER);
        top.add(new JLabel("Nhật ký: bản mã nhận được và bản rõ sau khi giải mã"), BorderLayout.SOUTH);
        root.add(top, BorderLayout.NORTH);

        txt_log = new JTextArea(12, 56);
        txt_log.setLineWrap(true);
        txt_log.setEditable(false);
        root.add(new JScrollPane(txt_log), BorderLayout.CENTER);

        lbl_status = new JLabel("Server chưa chạy.");
        root.add(lbl_status, BorderLayout.SOUTH);

        btn_start.addActionListener(evt -> {
            try {
                int port = Integer.parseInt(txt_port.getText().trim());
                worker = new ServerWorker(port, this::log);
                worker.start();
                btn_start.setEnabled(false);
                btn_stop.setEnabled(true);
                lbl_status.setText("Đang chạy ở cổng " + port + ". " + HistoryDao.tryInsert("Server", "START " + port, "SUCCESS"));
            } catch (Exception ex) {
                JOptionPane.showMessageDialog(this, "Không mở được cổng: " + ex.getMessage(),
                        "Lỗi", JOptionPane.ERROR_MESSAGE);
            }
        });
        btn_stop.addActionListener(evt -> {
            if (worker != null) worker.stop();
            btn_start.setEnabled(true);
            btn_stop.setEnabled(false);
            lbl_status.setText("Đã dừng server. " + HistoryDao.tryInsert("Server", "STOP", "SUCCESS"));
        });

        setContentPane(root);
        setSize(700, 440);
    }

    private void log(String line) {
        SwingUtilities.invokeLater(() -> txt_log.append(line + "\n"));
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> {
            try { UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName()); } catch (Exception ignored) {}
            new frm_socket_Server().setVisible(true);
        });
    }
}
