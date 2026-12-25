package week_02;

import javax.swing.*;
import java.awt.*;

public class frm_Twofish extends JFrame {
    private final JTextArea txtPlain = new JTextArea(4, 42);
    private final JTextField txtKey = new JTextField("TwofishKey2026!!", 28);
    private final JTextField txtIv = new JTextField(28);
    private final JTextArea txtCipher = new JTextArea(4, 42);

    public frm_Twofish() {
        setTitle("2.5. Mã hóa Twofish (Twofish/CBC/PKCS5Padding)");
        setDefaultCloseOperation(DISPOSE_ON_CLOSE);
        setSize(680, 470);
        setLocationRelativeTo(null);

        txtPlain.setLineWrap(true);
        txtCipher.setLineWrap(true);
        txtIv.setText(TwofishCipher.newIv());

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
        form.add(new JLabel("Key:"), g);
        g.gridx = 1;
        form.add(txtKey, g);

        g.gridx = 0; g.gridy = 2;
        form.add(new JLabel("IV (Base64 16B):"), g);
        JPanel ivPanel = new JPanel(new BorderLayout(6, 0));
        JButton btnGenIv = new JButton("Generate IV");
        ivPanel.add(txtIv, BorderLayout.CENTER);
        ivPanel.add(btnGenIv, BorderLayout.EAST);
        g.gridx = 1;
        form.add(ivPanel, g);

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

        btnGenIv.addActionListener(e -> txtIv.setText(TwofishCipher.newIv()));
        btnEnc.addActionListener(e -> doEncrypt());
        btnDec.addActionListener(e -> doDecrypt());
        btnOpen.addActionListener(e -> {
            String raw = FileTextIO.openString(this);
            if (raw != null) {
                try {
                    String[] pair = TwofishCipher.fromFile(raw);
                    txtIv.setText(pair[0]);
                    txtCipher.setText(pair[1]);
                } catch (Exception ex) {
                    JOptionPane.showMessageDialog(this, "Lỗi đọc file Twofish: " + ex.getMessage(),
                            "Lỗi File", JOptionPane.ERROR_MESSAGE);
                }
            }
        });
        btnSave.addActionListener(e -> FileTextIO.saveString(this,
                TwofishCipher.toFile(txtIv.getText(), txtCipher.getText()), "twofish_cipher.txt"));

        p.add(form, BorderLayout.CENTER);
        p.add(btns, BorderLayout.SOUTH);
        setContentPane(p);
    }

    public void setPlaintext(String s) { txtPlain.setText(s); }
    public void setKey(String s) { txtKey.setText(s); }
    public void setIv(String s) { txtIv.setText(s); }
    public String getIv() { return txtIv.getText(); }

    public void doEncrypt() {
        try {
            String out = TwofishCipher.encrypt(txtPlain.getText(), txtKey.getText(), txtIv.getText());
            txtCipher.setText(out);
            HistoryDao.tryInsert("Twofish", "ENCRYPT", "local", txtPlain.getText().length(), out.length());
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Lỗi Twofish Encrypt: " + ex.getMessage(),
                    "Lỗi Twofish", JOptionPane.ERROR_MESSAGE);
        }
    }

    public void doDecrypt() {
        try {
            String out = TwofishCipher.decrypt(txtCipher.getText(), txtKey.getText(), txtIv.getText());
            txtPlain.setText(out);
            HistoryDao.tryInsert("Twofish", "DECRYPT", "local", txtCipher.getText().length(), out.length());
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Lỗi Twofish Decrypt: " + ex.getMessage(),
                    "Lỗi Twofish", JOptionPane.ERROR_MESSAGE);
        }
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> new frm_Twofish().setVisible(true));
    }
}
