package week_02;

import javax.swing.*;
import java.awt.*;

public class frm_DES extends JFrame {
    private final JTextArea txtPlain = new JTextArea(5, 42);
    private final JTextField txtKey = new JTextField("12345678", 30);
    private final JTextArea txtCipher = new JTextArea(5, 42);

    public frm_DES() {
        setTitle("2.1. Mã hóa DES (DES/CBC/PKCS5Padding)");
        setDefaultCloseOperation(DISPOSE_ON_CLOSE);
        setSize(660, 460);
        setLocationRelativeTo(null);

        txtPlain.setLineWrap(true);
        txtCipher.setLineWrap(true);

        JPanel p = new JPanel(new BorderLayout(8, 8));
        p.setBorder(BorderFactory.createEmptyBorder(12, 12, 12, 12));

        JPanel form = new JPanel(new GridBagLayout());
        GridBagConstraints g = new GridBagConstraints();
        g.insets = new Insets(5, 5, 5, 5);
        g.fill = GridBagConstraints.BOTH;

        g.gridx = 0; g.gridy = 0; g.weightx = 0.18; g.weighty = 0.35;
        form.add(new JLabel("Plaintext:"), g);
        g.gridx = 1; g.weightx = 0.82;
        form.add(new JScrollPane(txtPlain), g);

        g.gridx = 0; g.gridy = 1; g.weighty = 0;
        form.add(new JLabel("Key (>=8 byte):"), g);
        g.gridx = 1;
        form.add(txtKey, g);

        g.gridx = 0; g.gridy = 2; g.weighty = 0.35;
        form.add(new JLabel("Ciphertext (IV:Data):"), g);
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

        btnEnc.addActionListener(e -> doEncrypt());
        btnDec.addActionListener(e -> doDecrypt());
        btnOpen.addActionListener(e -> FileTextIO.openText(this, txtCipher));
        btnSave.addActionListener(e -> FileTextIO.saveText(this, txtCipher, "des_cipher.txt"));

        p.add(form, BorderLayout.CENTER);
        p.add(btns, BorderLayout.SOUTH);
        setContentPane(p);
    }

    public void setPlaintext(String s) { txtPlain.setText(s); }
    public void setKey(String s) { txtKey.setText(s); }
    public void setCiphertext(String s) { txtCipher.setText(s); }
    public String getCiphertext() { return txtCipher.getText(); }

    public void doEncrypt() {
        try {
            String out = DESCipher.encrypt(txtPlain.getText(), txtKey.getText());
            txtCipher.setText(out);
            HistoryDao.tryInsert("DES", "ENCRYPT", "local", txtPlain.getText().length(), out.length());
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Lỗi DES Encrypt: " + ex.getMessage(),
                    "Lỗi DES", JOptionPane.ERROR_MESSAGE);
        }
    }

    public void doDecrypt() {
        try {
            String out = DESCipher.decrypt(txtCipher.getText(), txtKey.getText());
            txtPlain.setText(out);
            HistoryDao.tryInsert("DES", "DECRYPT", "local", txtCipher.getText().length(), out.length());
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Lỗi DES Decrypt: " + ex.getMessage(),
                    "Lỗi DES", JOptionPane.ERROR_MESSAGE);
        }
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> new frm_DES().setVisible(true));
    }
}
