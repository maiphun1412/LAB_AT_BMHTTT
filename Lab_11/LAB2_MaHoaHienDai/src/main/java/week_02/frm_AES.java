package week_02;

import javax.swing.*;
import java.awt.*;

public class frm_AES extends JFrame {
    private final JTextField txtUser = new JTextField(16);
    private final JPasswordField txtPass = new JPasswordField(16);
    private final JTextField txtTicket = new JTextField(28);
    private final JLabel lblAuth = new JLabel("Chưa đăng nhập");

    private final JTextArea txtPlain = new JTextArea(4, 42);
    private final JTextField txtKey = new JTextField("SecretPassphrase2026", 28);
    private final JTextArea txtCipher = new JTextArea(4, 42);

    private String currentUser = null;

    public frm_AES() {
        setTitle("2.3. AES-256-GCM + Register / Login (SQL Server)");
        setDefaultCloseOperation(DISPOSE_ON_CLOSE);
        setSize(720, 560);
        setLocationRelativeTo(null);

        txtTicket.setEditable(false);
        txtPlain.setLineWrap(true);
        txtCipher.setLineWrap(true);

        JPanel root = new JPanel(new BorderLayout(8, 8));
        root.setBorder(BorderFactory.createEmptyBorder(10, 12, 10, 12));

        JPanel authPanel = new JPanel(new GridBagLayout());
        authPanel.setBorder(BorderFactory.createTitledBorder("Xác thực tài khoản (dbo.app_users)"));
        GridBagConstraints g = new GridBagConstraints();
        g.insets = new Insets(4, 4, 4, 4);
        g.fill = GridBagConstraints.HORIZONTAL;

        g.gridx = 0; g.gridy = 0; authPanel.add(new JLabel("Username:"), g);
        g.gridx = 1; authPanel.add(txtUser, g);
        g.gridx = 2; authPanel.add(new JLabel("Password:"), g);
        g.gridx = 3; authPanel.add(txtPass, g);

        JButton btnReg = new JButton("Register");
        JButton btnLogin = new JButton("Login");
        JButton btnSql = new JButton("SQL Config");
        JPanel authBtns = new JPanel(new FlowLayout(FlowLayout.LEFT, 6, 0));
        authBtns.add(btnReg);
        authBtns.add(btnLogin);
        authBtns.add(btnSql);

        g.gridx = 0; g.gridy = 1; g.gridwidth = 2; authPanel.add(authBtns, g);
        g.gridx = 2; g.gridwidth = 2; authPanel.add(lblAuth, g);

        g.gridx = 0; g.gridy = 2; g.gridwidth = 1; authPanel.add(new JLabel("Ticket:"), g);
        g.gridx = 1; g.gridwidth = 3; authPanel.add(txtTicket, g);

        JPanel cryptoPanel = new JPanel(new GridBagLayout());
        cryptoPanel.setBorder(BorderFactory.createTitledBorder("Mã hóa AES/GCM/NoPadding"));
        GridBagConstraints cg = new GridBagConstraints();
        cg.insets = new Insets(5, 5, 5, 5);
        cg.fill = GridBagConstraints.BOTH;

        cg.gridx = 0; cg.gridy = 0; cg.weightx = 0.2; cg.weighty = 0.35;
        cryptoPanel.add(new JLabel("Plaintext:"), cg);
        cg.gridx = 1; cg.weightx = 0.8;
        cryptoPanel.add(new JScrollPane(txtPlain), cg);

        cg.gridx = 0; cg.gridy = 1; cg.weighty = 0;
        cryptoPanel.add(new JLabel("Password / Key:"), cg);
        cg.gridx = 1;
        cryptoPanel.add(txtKey, cg);

        cg.gridx = 0; cg.gridy = 2; cg.weighty = 0.35;
        cryptoPanel.add(new JLabel("Ciphertext (Salt:IV:CT):"), cg);
        cg.gridx = 1;
        cryptoPanel.add(new JScrollPane(txtCipher), cg);

        JPanel btns = new JPanel(new FlowLayout(FlowLayout.CENTER, 10, 4));
        JButton btnEnc = new JButton("Encrypt");
        JButton btnDec = new JButton("Decrypt");
        JButton btnOpen = new JButton("Open File");
        JButton btnSave = new JButton("Save File");
        btns.add(btnEnc);
        btns.add(btnDec);
        btns.add(btnOpen);
        btns.add(btnSave);

        btnSql.addActionListener(e -> new frm_KetNoiSQL().setVisible(true));
        btnReg.addActionListener(e -> doRegister());
        btnLogin.addActionListener(e -> doLogin());
        btnEnc.addActionListener(e -> doEncrypt());
        btnDec.addActionListener(e -> doDecrypt());
        btnOpen.addActionListener(e -> FileTextIO.openText(this, txtCipher));
        btnSave.addActionListener(e -> FileTextIO.saveText(this, txtCipher, "aes_gcm_cipher.txt"));

        root.add(authPanel, BorderLayout.NORTH);
        root.add(cryptoPanel, BorderLayout.CENTER);
        root.add(btns, BorderLayout.SOUTH);
        setContentPane(root);
    }

    public void doRegister() {
        try {
            UserDao.register(txtUser.getText(), txtPass.getPassword());
            JOptionPane.showMessageDialog(this, "Đăng ký tài khoản thành công.");
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Lỗi Register: " + ex.getMessage(),
                    "Lỗi Register", JOptionPane.ERROR_MESSAGE);
        }
    }

    public void doLogin() {
        try {
            if (!UserDao.login(txtUser.getText(), txtPass.getPassword())) {
                JOptionPane.showMessageDialog(this, "Sai username hoặc password.",
                        "Login thất bại", JOptionPane.WARNING_MESSAGE);
                return;
            }
            currentUser = txtUser.getText().trim();
            txtTicket.setText(UserDao.newTicket());
            lblAuth.setForeground(new Color(0, 128, 0));
            lblAuth.setText("Đã đăng nhập: " + currentUser);
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Lỗi Login: " + ex.getMessage(),
                    "Lỗi Login", JOptionPane.ERROR_MESSAGE);
        }
    }

    public void doEncrypt() {
        if (currentUser == null) {
            JOptionPane.showMessageDialog(this, "Hãy Login trước khi dùng AES.",
                    "Chưa đăng nhập", JOptionPane.WARNING_MESSAGE);
            return;
        }
        try {
            String out = AESCipher.encrypt(txtPlain.getText(), txtKey.getText());
            txtCipher.setText(out);
            HistoryDao.tryInsert("AES-GCM", "ENCRYPT", currentUser, txtPlain.getText().length(), out.length());
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Lỗi AES Encrypt: " + ex.getMessage(),
                    "Lỗi AES", JOptionPane.ERROR_MESSAGE);
        }
    }

    public void doDecrypt() {
        if (currentUser == null) {
            JOptionPane.showMessageDialog(this, "Hãy Login trước khi dùng AES.",
                    "Chưa đăng nhập", JOptionPane.WARNING_MESSAGE);
            return;
        }
        try {
            String out = AESCipher.decrypt(txtCipher.getText(), txtKey.getText());
            txtPlain.setText(out);
            HistoryDao.tryInsert("AES-GCM", "DECRYPT", currentUser, txtCipher.getText().length(), out.length());
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Lỗi AES Decrypt: " + ex.getMessage(),
                    "Lỗi AES", JOptionPane.ERROR_MESSAGE);
        }
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> new frm_AES().setVisible(true));
    }
}
