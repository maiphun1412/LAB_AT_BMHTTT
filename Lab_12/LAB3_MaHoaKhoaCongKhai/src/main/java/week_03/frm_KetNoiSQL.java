package week_03;

import java.awt.Font;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.awt.FlowLayout;
import javax.swing.BorderFactory;
import javax.swing.JButton;
import javax.swing.JFrame;
import javax.swing.JLabel;
import javax.swing.JOptionPane;
import javax.swing.JPanel;
import javax.swing.JPasswordField;
import javax.swing.JTextField;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;

public class frm_KetNoiSQL extends JFrame {

    private JTextField txt_server;
    private JTextField txt_port;
    private JTextField txt_database;
    private JTextField txt_user;
    private JPasswordField txt_password;
    private JButton btn_test;
    private JButton btn_history;
    private JLabel lbl_status;

    public frm_KetNoiSQL() {
        initComponents();
        setLocationRelativeTo(null);
    }

    private void initComponents() {
        setTitle("Kết nối Microsoft SQL Server");
        setDefaultCloseOperation(JFrame.DISPOSE_ON_CLOSE);

        JPanel root = new JPanel(new GridBagLayout());
        root.setBorder(BorderFactory.createEmptyBorder(16, 18, 16, 18));
        GridBagConstraints g = new GridBagConstraints();
        g.insets = new Insets(6, 6, 6, 6);
        g.fill = GridBagConstraints.HORIZONTAL;

        JLabel title = new JLabel("KẾT NỐI MICROSOFT SQL SERVER");
        title.setFont(new Font("Segoe UI", Font.BOLD, 18));
        g.gridx = 0; g.gridy = 0; g.gridwidth = 2; g.weightx = 1.0;
        root.add(title, g);

        g.gridwidth = 1;
        txt_server = new JTextField("127.0.0.1", 26);
        txt_port = new JTextField("1433", 10);
        txt_database = new JTextField("LAB3_MaHoaKhoaCongKhai", 26);
        txt_user = new JTextField("lab3_user", 26);
        txt_password = new JPasswordField("", 26);

        Object[][] rows = {
            {"Server:", txt_server},
            {"Port:", txt_port},
            {"Database:", txt_database},
            {"User:", txt_user},
            {"Password:", txt_password}
        };
        for (int i = 0; i < rows.length; i++) {
            g.gridy = i + 1;
            g.gridx = 0; g.weightx = 0;
            root.add(new JLabel((String) rows[i][0]), g);
            g.gridx = 1; g.weightx = 1.0;
            root.add((java.awt.Component) rows[i][1], g);
        }

        JPanel btnPanel = new JPanel(new FlowLayout(FlowLayout.LEFT, 10, 0));
        btn_test = new JButton("Test Connection");
        btn_history = new JButton("Xem lịch sử");
        btnPanel.add(btn_test);
        btnPanel.add(btn_history);

        g.gridx = 1; g.gridy = 6; g.weightx = 1.0;
        root.add(btnPanel, g);

        lbl_status = new JLabel("Chưa kết nối.");
        g.gridx = 0; g.gridy = 7; g.gridwidth = 2; g.weightx = 1.0;
        root.add(lbl_status, g);

        btn_test.addActionListener(evt -> btn_testActionPerformed());
        btn_history.addActionListener(evt -> btn_historyActionPerformed());

        setContentPane(root);
        pack();
        setSize(520, 340);
    }

    private void btn_testActionPerformed() {
        try {
            int port = Integer.parseInt(txt_port.getText().trim());
            DbConfig.set(txt_server.getText().trim(), port, txt_database.getText().trim(),
                    txt_user.getText().trim(), txt_password.getPassword());
            lbl_status.setText("<html>" + DbConfig.test() + "</html>");
        } catch (Exception ex) {
            DbConfig.clear();
            lbl_status.setText("<html>Kết nối thất bại: " + ex.getMessage() + "</html>");
            JOptionPane.showMessageDialog(this, ex.getMessage(),
                    "Không kết nối được SQL Server", JOptionPane.ERROR_MESSAGE);
        }
    }

    private void btn_historyActionPerformed() {
        new frm_LichSu().setVisible(true);
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> {
            try { UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName()); } catch (Exception ignored) {}
            new frm_KetNoiSQL().setVisible(true);
        });
    }
}
