package week_02;

import javax.swing.*;
import java.awt.*;

public class frm_KetNoiSQL extends JFrame {
    private final JTextField txtHost = new JTextField("127.0.0.1", 18);
    private final JTextField txtPort = new JTextField("1433", 8);
    private final JTextField txtDb = new JTextField("LAB2_MaHoaHienDai", 18);
    private final JTextField txtUser = new JTextField("lab2_user", 18);
    private final JPasswordField txtPass = new JPasswordField("", 18);
    private final JLabel lblStatus = new JLabel("Chưa kết nối");
    private final Runnable onConnected;

    public frm_KetNoiSQL() {
        this(null);
    }

    public frm_KetNoiSQL(Runnable onConnected) {
        this.onConnected = onConnected;
        setTitle("Kết nối SQL Server - LAB 2");
        setDefaultCloseOperation(DISPOSE_ON_CLOSE);
        setSize(480, 320);
        setLocationRelativeTo(null);

        JPanel p = new JPanel(new GridBagLayout());
        p.setBorder(BorderFactory.createEmptyBorder(14, 14, 14, 14));
        GridBagConstraints g = new GridBagConstraints();
        g.insets = new Insets(5, 5, 5, 5);
        g.fill = GridBagConstraints.HORIZONTAL;

        addRow(p, g, 0, "Host / IP:", txtHost);
        addRow(p, g, 1, "Port:", txtPort);
        addRow(p, g, 2, "Database:", txtDb);
        addRow(p, g, 3, "SQL User:", txtUser);
        addRow(p, g, 4, "Password:", txtPass);

        JPanel btns = new JPanel(new FlowLayout(FlowLayout.RIGHT));
        JButton btnTest = new JButton("Test Connection");
        JButton btnClear = new JButton("Ngắt cấu hình");
        JButton btnClose = new JButton("Đóng");
        btns.add(btnTest);
        btns.add(btnClear);
        btns.add(btnClose);

        g.gridx = 0; g.gridy = 5; g.gridwidth = 2;
        p.add(btns, g);

        g.gridy = 6;
        lblStatus.setForeground(new Color(0, 70, 140));
        p.add(lblStatus, g);

        btnTest.addActionListener(e -> testConnect());
        btnClear.addActionListener(e -> {
            DbConfig.clear();
            lblStatus.setForeground(Color.DARK_GRAY);
            lblStatus.setText("Đã xóa cấu hình kết nối tạm.");
        });
        btnClose.addActionListener(e -> dispose());

        setContentPane(p);
    }

    private void addRow(JPanel p, GridBagConstraints g, int row, String label, JComponent comp) {
        g.gridwidth = 1;
        g.gridx = 0; g.gridy = row; g.weightx = 0.25;
        p.add(new JLabel(label), g);
        g.gridx = 1; g.weightx = 0.75;
        p.add(comp, g);
    }

    public void testConnect() {
        try {
            int port = Integer.parseInt(txtPort.getText().trim());
            DbConfig.set(txtHost.getText().trim(), port, txtDb.getText().trim(),
                    txtUser.getText().trim(), txtPass.getPassword());
            String info = DbConfig.test();
            lblStatus.setForeground(new Color(0, 128, 0));
            lblStatus.setText("Kết nối thành công: " + info);
            if (onConnected != null) onConnected.run();
        } catch (Exception ex) {
            DbConfig.clear();
            lblStatus.setForeground(Color.RED);
            lblStatus.setText("Lỗi: " + ex.getMessage());
            JOptionPane.showMessageDialog(this, "Không kết nối được SQL Server:\n" + ex.getMessage(),
                    "Lỗi kết nối SQL", JOptionPane.ERROR_MESSAGE);
        }
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> new frm_KetNoiSQL().setVisible(true));
    }
}
