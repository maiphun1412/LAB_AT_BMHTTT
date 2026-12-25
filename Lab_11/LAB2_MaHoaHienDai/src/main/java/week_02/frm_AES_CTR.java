package week_02;

import javax.swing.*;
import java.awt.*;

public class frm_AES_CTR extends JFrame {
    private final JTextArea txtPlain = new JTextArea(5, 44);
    private final JTextField txtKey = new JTextField(32);
    private final JTextField txtNonce = new JTextField(24);
    private final JTextArea txtCipher = new JTextArea(5, 44);

    public frm_AES_CTR() {
        setTitle("2.6. Bài 01 - AES-256-CTR (Java)");
        setDefaultCloseOperation(DISPOSE_ON_CLOSE);
        setSize(720, 500);
        setLocationRelativeTo(null);

        txtPlain.setLineWrap(true);
        txtCipher.setLineWrap(true);
        txtKey.setText(AESCTRCipher.newKey());
        txtNonce.setText(AESCTRCipher.newNonce());

        JPanel p = new JPanel(new BorderLayout(8, 8));
        p.setBorder(BorderFactory.createEmptyBorder(12, 12, 12, 12));

        JPanel form = new JPanel(new GridBagLayout());
        GridBagConstraints g = new GridBagConstraints();
        g.insets = new Insets(5, 5, 5, 5);
        g.fill = GridBagConstraints.BOTH;

        g.gridx = 0; g.gridy = 0; g.weightx = 0.2; g.weighty = 0.35;
        form.add(new JLabel("Plaintext:"), g);
        g.gridx = 1; g.weightx = 0.8;
        form.add(new JScrollPane(txtPlain), g);

        g.gridx = 0; g.gridy = 1; g.weighty = 0;
        form.add(new JLabel("Key (Base64 32B):"), g);
        JPanel keyPanel = new JPanel(new BorderLayout(6, 0));
        JButton btnGenKey = new JButton("Generate Key");
        keyPanel.add(txtKey, BorderLayout.CENTER);
        keyPanel.add(btnGenKey, BorderLayout.EAST);
        g.gridx = 1;
        form.add(keyPanel, g);

        g.gridx = 0; g.gridy = 2;
        form.add(new JLabel("Nonce (Base64 16B):"), g);
        JPanel noncePanel = new JPanel(new BorderLayout(6, 0));
        JButton btnGenNonce = new JButton("Generate Nonce");
        noncePanel.add(txtNonce, BorderLayout.CENTER);
        noncePanel.add(btnGenNonce, BorderLayout.EAST);
        g.gridx = 1;
        form.add(noncePanel, g);

        g.gridx = 0; g.gridy = 3; g.weighty = 0.35;
        form.add(new JLabel("Ciphertext (Base64):"), g);
        g.gridx = 1;
        form.add(new JScrollPane(txtCipher), g);

        JPanel btns = new JPanel(new FlowLayout(FlowLayout.CENTER, 10, 4));
        JButton btnEnc = new JButton("Encrypt");
        JButton btnDec = new JButton("Decrypt");
        JButton btnOpen = new JButton("Open File");
        JButton btnSave = new JButton("Save File");
        btns.add(btnEnc);
        btns.add(btnDec);
        btns.add(btnOpen);
        btns.add(btnSave);

        btnGenKey.addActionListener(e -> txtKey.setText(AESCTRCipher.newKey()));
        btnGenNonce.addActionListener(e -> txtNonce.setText(AESCTRCipher.newNonce()));
        btnEnc.addActionListener(e -> doEncrypt());
        btnDec.addActionListener(e -> doDecrypt());
        btnOpen.addActionListener(e -> {
            String raw = FileTextIO.openString(this);
            if (raw != null) {
                try {
                    String[] pair = AESCTRCipher.fromFile(raw);
                    txtNonce.setText(pair[0]);
                    txtCipher.setText(pair[1]);
                } catch (Exception ex) {
                    JOptionPane.showMessageDialog(this, "Lỗi đọc file AES-CTR: " + ex.getMessage(),
                            "Lỗi File", JOptionPane.ERROR_MESSAGE);
                }
            }
        });
        btnSave.addActionListener(e -> FileTextIO.saveString(this,
                AESCTRCipher.toFile(txtNonce.getText(), txtCipher.getText()), "aes_ctr_cipher.txt"));

        p.add(form, BorderLayout.CENTER);
        p.add(btns, BorderLayout.SOUTH);
        setContentPane(p);
    }

    public void setPlaintext(String s) { txtPlain.setText(s); }
    public void doEncrypt() {
        try {
            String out = AESCTRCipher.encrypt(txtPlain.getText(), txtKey.getText(), txtNonce.getText());
            txtCipher.setText(out);
            HistoryDao.tryInsert("AES-CTR", "ENCRYPT", "local", txtPlain.getText().length(), out.length());
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Lỗi AES-CTR Encrypt: " + ex.getMessage(),
                    "Lỗi AES-CTR", JOptionPane.ERROR_MESSAGE);
        }
    }

    public void doDecrypt() {
        try {
            String out = AESCTRCipher.decrypt(txtCipher.getText(), txtKey.getText(), txtNonce.getText());
            txtPlain.setText(out);
            HistoryDao.tryInsert("AES-CTR", "DECRYPT", "local", txtCipher.getText().length(), out.length());
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Lỗi AES-CTR Decrypt: " + ex.getMessage(),
                    "Lỗi AES-CTR", JOptionPane.ERROR_MESSAGE);
        }
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> new frm_AES_CTR().setVisible(true));
    }
}
