package week_04;

import java.awt.FlowLayout;
import java.awt.Font;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.security.KeyPair;
import java.security.PublicKey;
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

public class frm_Alice extends JFrame {

    private KeyPair myKeys;
    private PublicKey peerKey;
    private byte[] secret;

    private JButton btn_generate;
    private JTextArea txt_mykey;
    private JButton btn_display;
    private JTextArea txt_peerkey;
    private JButton btn_secret;
    private JTextArea txt_secret;
    private JTextField txt_fingerprint;
    private JButton btn_encryptkey;
    private JTextField txt_deskey;
    private JLabel lbl_status;

    public frm_Alice() {
        initComponents();
        setLocationRelativeTo(null);
    }

    private void initComponents() {
        setTitle("Alice - Diffie-Hellman");
        setDefaultCloseOperation(JFrame.DISPOSE_ON_CLOSE);

        JPanel root = new JPanel(new GridBagLayout());
        root.setBorder(BorderFactory.createEmptyBorder(12, 14, 12, 14));
        GridBagConstraints g = new GridBagConstraints();
        g.insets = new Insets(4, 6, 4, 6);
        g.fill = GridBagConstraints.HORIZONTAL;

        JLabel title = new JLabel("ALICE - TRAO ĐỔI KHÓA DIFFIE-HELLMAN");
        title.setFont(new Font("Segoe UI", Font.BOLD, 17));
        g.gridx = 0; g.gridy = 0; g.gridwidth = 2; g.weightx = 1.0;
        root.add(title, g);

        g.gridwidth = 1;
        // Row 1: Generate button
        JPanel p1 = new JPanel(new FlowLayout(FlowLayout.LEFT, 8, 0));
        btn_generate = new JButton("Alice's Key Generate");
        p1.add(btn_generate); p1.add(new JLabel("→ lưu data_lab4\\A.pub"));
        g.gridx = 1; g.gridy = 1; root.add(p1, g);

        // Row 2: My key
        g.gridx = 0; g.gridy = 2; g.weightx = 0; g.anchor = GridBagConstraints.NORTHWEST;
        root.add(new JLabel("Alice public key:"), g);
        txt_mykey = new JTextArea(2, 46); txt_mykey.setLineWrap(true); txt_mykey.setEditable(false);
        g.gridx = 1; g.weightx = 1.0; g.weighty = 0.25; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_mykey), g);

        // Row 3: Display peer button
        JPanel p2 = new JPanel(new FlowLayout(FlowLayout.LEFT, 8, 0));
        btn_display = new JButton("Bob's Key Display");
        p2.add(btn_display); p2.add(new JLabel("← đọc data_lab4\\B.pub"));
        g.gridx = 1; g.gridy = 3; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(p2, g);

        // Row 4: Peer key
        g.gridx = 0; g.gridy = 4; g.weightx = 0;
        root.add(new JLabel("Bob public key:"), g);
        txt_peerkey = new JTextArea(2, 46); txt_peerkey.setLineWrap(true); txt_peerkey.setEditable(false);
        g.gridx = 1; g.weightx = 1.0; g.weighty = 0.25; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_peerkey), g);

        // Row 5: Make Secret Key
        JPanel p3 = new JPanel(new FlowLayout(FlowLayout.LEFT, 8, 0));
        btn_secret = new JButton("Make Secret Key");
        p3.add(btn_secret);
        g.gridx = 1; g.gridy = 5; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(p3, g);

        // Row 6: Shared secret
        g.gridx = 0; g.gridy = 6; g.weightx = 0;
        root.add(new JLabel("Shared secret:"), g);
        txt_secret = new JTextArea(2, 46); txt_secret.setLineWrap(true); txt_secret.setEditable(false);
        g.gridx = 1; g.weightx = 1.0; g.weighty = 0.25; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_secret), g);

        // Row 7: Fingerprint
        g.gridx = 0; g.gridy = 7; g.weightx = 0; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(new JLabel("Vân tay SHA-256:"), g);
        JPanel p4 = new JPanel(new FlowLayout(FlowLayout.LEFT, 8, 0));
        txt_fingerprint = new JTextField(18); txt_fingerprint.setEditable(false);
        p4.add(txt_fingerprint); p4.add(new JLabel("(so sánh với form bên kia: phải giống nhau)"));
        g.gridx = 1; g.gridy = 7; root.add(p4, g);

        // Row 8: Encrypt Secret Key
        JPanel p5 = new JPanel(new FlowLayout(FlowLayout.LEFT, 8, 0));
        btn_encryptkey = new JButton("Encrypt Secret Key");
        p5.add(btn_encryptkey); p5.add(new JLabel("→ tạo khóa DES, lưu data_lab4\\A.txt"));
        g.gridx = 1; g.gridy = 8; root.add(p5, g);

        // Row 9: DES Key
        g.gridx = 0; g.gridy = 9; g.weightx = 0;
        root.add(new JLabel("Khóa DES (HEX):"), g);
        txt_deskey = new JTextField(18); txt_deskey.setEditable(false);
        JPanel p6 = new JPanel(new FlowLayout(FlowLayout.LEFT, 8, 0));
        p6.add(txt_deskey);
        g.gridx = 1; g.gridy = 9; root.add(p6, g);

        // Row 10: Status
        lbl_status = new JLabel("Sẵn sàng.");
        g.gridx = 0; g.gridy = 10; g.gridwidth = 2;
        root.add(lbl_status, g);

        btn_generate.addActionListener(evt -> btn_generateActionPerformed());
        btn_display.addActionListener(evt -> btn_displayActionPerformed());
        btn_secret.addActionListener(evt -> btn_secretActionPerformed());
        btn_encryptkey.addActionListener(evt -> btn_encryptkeyActionPerformed());

        setContentPane(root);
        setSize(680, 560);
    }

    private void btn_generateActionPerformed() {
        try {
            myKeys = CryptoUtil.generateDhKeyPair();
            LocalExchange.savePublicKey("A.pub", myKeys.getPublic());
            txt_mykey.setText(CryptoUtil.toBase64(myKeys.getPublic().getEncoded()));
            txt_mykey.setCaretPosition(0);
            secret = null;
            txt_secret.setText("");
            txt_fingerprint.setText("");
            txt_deskey.setText("");
            lbl_status.setText("<html>Đã tạo khóa Alice, lưu " + LocalExchange.path("A.pub") + " "
                    + HistoryDao.tryInsert("Alice", "GENERATE_KEY", "SUCCESS") + "</html>");
        } catch (Exception ex) {
            HistoryDao.tryInsert("Alice", "GENERATE_KEY", "FAIL");
            JOptionPane.showMessageDialog(this, ex.getMessage(), "Lỗi", JOptionPane.ERROR_MESSAGE);
        }
    }

    private void btn_displayActionPerformed() {
        try {
            peerKey = LocalExchange.loadPublicKey("B.pub");
            txt_peerkey.setText(CryptoUtil.toBase64(peerKey.getEncoded()));
            txt_peerkey.setCaretPosition(0);
            lbl_status.setText("Đã đọc khóa công khai của Bob. " + HistoryDao.tryInsert("Alice", "READ_B.PUB", "SUCCESS"));
        } catch (Exception ex) {
            HistoryDao.tryInsert("Alice", "READ_B.PUB", "FAIL");
            JOptionPane.showMessageDialog(this, ex.getMessage(), "Lỗi", JOptionPane.ERROR_MESSAGE);
        }
    }

    private void btn_secretActionPerformed() {
        if (myKeys == null || peerKey == null) {
            JOptionPane.showMessageDialog(this, "Cần bấm Alice's Key Generate và Bob's Key Display trước.");
            return;
        }
        try {
            secret = CryptoUtil.sharedSecret(myKeys.getPrivate(), peerKey);
            txt_secret.setText(CryptoUtil.toHex(secret));
            txt_secret.setCaretPosition(0);
            txt_fingerprint.setText(CryptoUtil.fingerprint(secret));
            lbl_status.setText("Bí mật chung " + secret.length + " byte. " + HistoryDao.tryInsert("Alice", "MAKE_SECRET", "SUCCESS"));
        } catch (Exception ex) {
            HistoryDao.tryInsert("Alice", "MAKE_SECRET", "FAIL");
            JOptionPane.showMessageDialog(this, ex.getMessage(), "Lỗi", JOptionPane.ERROR_MESSAGE);
        }
    }

    private void btn_encryptkeyActionPerformed() {
        if (secret == null) {
            JOptionPane.showMessageDialog(this, "Hãy bấm Make Secret Key trước.");
            return;
        }
        try {
            String desKey = CryptoUtil.toHex(CryptoUtil.deriveDesKey(secret));
            LocalExchange.saveText("A.txt", desKey);
            txt_deskey.setText(desKey);
            lbl_status.setText("<html>Đã lưu khóa DES vào " + LocalExchange.path("A.txt") + " "
                    + HistoryDao.tryInsert("Alice", "SAVE_A.TXT", "SUCCESS") + "</html>");
        } catch (Exception ex) {
            HistoryDao.tryInsert("Alice", "SAVE_A.TXT", "FAIL");
            JOptionPane.showMessageDialog(this, ex.getMessage(), "Lỗi", JOptionPane.ERROR_MESSAGE);
        }
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> {
            try { UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName()); } catch (Exception ignored) {}
            new frm_Alice().setVisible(true);
        });
    }
}
