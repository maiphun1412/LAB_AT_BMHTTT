package week_05;

import java.awt.Color;
import java.awt.FlowLayout;
import java.awt.Font;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import javax.swing.BorderFactory;
import javax.swing.JButton;
import javax.swing.JFrame;
import javax.swing.JLabel;
import javax.swing.JOptionPane;
import javax.swing.JPanel;
import javax.swing.JPasswordField;
import javax.swing.JScrollPane;
import javax.swing.JTextArea;
import javax.swing.JTextField;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;

public class frm_BCrypt extends JFrame {

    private JTextField txt_user;
    private JPasswordField txt_password;
    private JButton btn_hash, btn_verify, btn_register, btn_login;
    private JTextArea txt_hash;
    private JLabel lbl_result, lbl_status;

    public frm_BCrypt() {
        initComponents();
        setLocationRelativeTo(null);
    }

    private void initComponents() {
        setTitle("BCrypt Password");
        setDefaultCloseOperation(JFrame.DISPOSE_ON_CLOSE);

        JPanel root = new JPanel(new GridBagLayout());
        root.setBorder(BorderFactory.createEmptyBorder(14, 16, 14, 16));
        GridBagConstraints g = new GridBagConstraints();
        g.insets = new Insets(6, 6, 6, 6);
        g.fill = GridBagConstraints.HORIZONTAL;

        JLabel title = new JLabel("BĂM MẬT KHẨU BẰNG BCRYPT");
        title.setFont(new Font("Segoe UI", Font.BOLD, 18));
        g.gridx = 0; g.gridy = 0; g.gridwidth = 2; g.weightx = 1.0;
        root.add(title, g);

        g.gridwidth = 1;
        g.gridx = 0; g.gridy = 1; g.weightx = 0; root.add(new JLabel("Username:"), g);
        txt_user = new JTextField("sinhvien01", 22);
        JPanel pUser = new JPanel(new FlowLayout(FlowLayout.LEFT, 0, 0)); pUser.add(txt_user);
        g.gridx = 1; g.weightx = 1.0; root.add(pUser, g);

        g.gridx = 0; g.gridy = 2; g.weightx = 0; root.add(new JLabel("Password:"), g);
        txt_password = new JPasswordField("", 22);
        JPanel pPass = new JPanel(new FlowLayout(FlowLayout.LEFT, 8, 0));
        pPass.add(txt_password); pPass.add(new JLabel("(ít nhất 8 ký tự)"));
        g.gridx = 1; g.weightx = 1.0; root.add(pPass, g);

        JPanel pB1 = new JPanel(new FlowLayout(FlowLayout.LEFT, 10, 0));
        btn_hash = new JButton("Hash Password");
        btn_verify = new JButton("Verify Password");
        pB1.add(btn_hash); pB1.add(btn_verify);
        g.gridx = 1; g.gridy = 3; root.add(pB1, g);

        g.gridx = 0; g.gridy = 4; g.weightx = 0; g.anchor = GridBagConstraints.NORTHWEST;
        root.add(new JLabel("BCrypt hash:"), g);
        txt_hash = new JTextArea(2, 48); txt_hash.setLineWrap(true); txt_hash.setFont(new Font("Monospaced", Font.PLAIN, 12));
        g.gridx = 1; g.weightx = 1.0; g.weighty = 0.5; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_hash), g);

        JPanel pB2 = new JPanel(new FlowLayout(FlowLayout.LEFT, 10, 0));
        btn_register = new JButton("Register SQL");
        btn_login = new JButton("Login SQL");
        pB2.add(btn_register); pB2.add(btn_login);
        g.gridx = 1; g.gridy = 5; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(pB2, g);

        g.gridx = 0; g.gridy = 6; g.weightx = 0; root.add(new JLabel("Kết quả:"), g);
        lbl_result = new JLabel("");
        lbl_result.setFont(new Font("Segoe UI", Font.BOLD, 20));
        g.gridx = 1; g.weightx = 1.0; root.add(lbl_result, g);

        lbl_status = new JLabel("Nhập mật khẩu rồi bấm Hash Password.");
        g.gridx = 0; g.gridy = 7; g.gridwidth = 2;
        root.add(lbl_status, g);

        btn_hash.addActionListener(evt -> {
            String password = new String(txt_password.getPassword());
            try {
                long start = System.currentTimeMillis();
                String hash = BCryptUtil.hash(password);
                txt_hash.setText(hash);
                lbl_result.setText("");
                lbl_status.setText("Băm mất " + (System.currentTimeMillis() - start) + " ms. Bấm lại: chuỗi khác (salt mới).");
            } catch (IllegalArgumentException ex) {
                JOptionPane.showMessageDialog(this, ex.getMessage(), "Mật khẩu không hợp lệ", JOptionPane.ERROR_MESSAGE);
            }
        });
        btn_verify.addActionListener(evt -> {
            String password = new String(txt_password.getPassword());
            try {
                boolean ok = BCryptUtil.verify(password, txt_hash.getText().trim());
                lbl_result.setText(ok ? "ĐÚNG mật khẩu" : "SAI mật khẩu");
                lbl_result.setForeground(ok ? new Color(0, 128, 0) : Color.RED);
            } catch (IllegalArgumentException ex) {
                JOptionPane.showMessageDialog(this, ex.getMessage(), "Lỗi", JOptionPane.ERROR_MESSAGE);
            }
        });
        btn_register.addActionListener(evt -> {
            String password = new String(txt_password.getPassword());
            try {
                UserDao.register(txt_user.getText(), password);
                lbl_result.setText("");
                lbl_status.setText("Đăng ký thành công (SQL Server chỉ lưu chuỗi BCrypt).");
            } catch (IllegalArgumentException ex) {
                JOptionPane.showMessageDialog(this, ex.getMessage(), "Lỗi", JOptionPane.ERROR_MESSAGE);
            } catch (java.sql.SQLException ex) {
                JOptionPane.showMessageDialog(this, "Lỗi SQL Server: " + ex.getMessage(), "Lỗi SQL Server", JOptionPane.ERROR_MESSAGE);
            }
        });
        btn_login.addActionListener(evt -> {
            String password = new String(txt_password.getPassword());
            try {
                boolean ok = UserDao.login(txt_user.getText(), password);
                lbl_result.setText(ok ? "ĐĂNG NHẬP THÀNH CÔNG" : "SAI USERNAME/MẬT KHẨU");
                lbl_result.setForeground(ok ? new Color(0, 128, 0) : Color.RED);
            } catch (java.sql.SQLException ex) {
                JOptionPane.showMessageDialog(this, "Lỗi SQL Server: " + ex.getMessage(), "Lỗi SQL Server", JOptionPane.ERROR_MESSAGE);
            }
        });

        setContentPane(root);
        setSize(700, 420);
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> {
            try { UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName()); } catch (Exception ignored) {}
            new frm_BCrypt().setVisible(true);
        });
    }
}
