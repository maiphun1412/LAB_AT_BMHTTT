package week_04;

import java.awt.BorderLayout;
import java.awt.Font;
import java.awt.GridLayout;
import javax.swing.BorderFactory;
import javax.swing.JButton;
import javax.swing.JFrame;
import javax.swing.JLabel;
import javax.swing.JPanel;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;

public class frm_Menu extends JFrame {

    public frm_Menu() {
        initComponents();
        setLocationRelativeTo(null);
    }

    private void initComponents() {
        setTitle("LAB 4 - Diffie-Hellman và Socket");
        setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);

        JPanel root = new JPanel(new BorderLayout(10, 12));
        root.setBorder(BorderFactory.createEmptyBorder(18, 22, 18, 22));

        JPanel top = new JPanel(new GridLayout(2, 1, 0, 6));
        JLabel title = new JLabel("LAB 4 - DIFFIE-HELLMAN VÀ TCP SOCKET");
        title.setFont(new Font("Segoe UI", Font.BOLD, 20));
        JLabel sub = new JLabel("Chọn form cần mở (có thể mở nhiều form cùng lúc):");
        top.add(title);
        top.add(sub);
        root.add(top, BorderLayout.NORTH);

        JPanel grid = new JPanel(new GridLayout(3, 3, 12, 12));
        JButton btn_alice = new JButton("4.1 Alice");
        JButton btn_bob = new JButton("4.1 Bob");
        JButton btn_descs = new JButton("4.1 DESCS");
        JButton btn_server = new JButton("4.2 Socket Server");
        JButton btn_client = new JButton("4.2 Socket Client");
        JButton btn_sql = new JButton("Kết nối SQL Server");
        JButton btn_history = new JButton("Xem lịch sử");

        grid.add(btn_alice);
        grid.add(btn_bob);
        grid.add(btn_descs);
        grid.add(btn_server);
        grid.add(btn_client);
        grid.add(btn_sql);
        grid.add(btn_history);
        root.add(grid, BorderLayout.CENTER);

        btn_alice.addActionListener(evt -> new frm_Alice().setVisible(true));
        btn_bob.addActionListener(evt -> new frm_Bob().setVisible(true));
        btn_descs.addActionListener(evt -> new frm_DESCS().setVisible(true));
        btn_server.addActionListener(evt -> new frm_socket_Server().setVisible(true));
        btn_client.addActionListener(evt -> new frm_socket_Client().setVisible(true));
        btn_sql.addActionListener(evt -> new frm_KetNoiSQL().setVisible(true));
        btn_history.addActionListener(evt -> new frm_LichSu().setVisible(true));

        setContentPane(root);
        setSize(680, 270);
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> {
            try { UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName()); } catch (Exception ignored) {}
            new frm_Menu().setVisible(true);
        });
    }
}
