package week_02;

import javax.swing.*;
import java.awt.*;

public class frm_TripleDES extends JFrame {
    private final JTextArea txtPlain = new JTextArea(5, 42);
    private final JTextField txtKey = new JTextField("123456789012345678901234", 32);
    private final JTextArea txtCipher = new JTextArea(5, 42);

    public frm_TripleDES() {
        setTitle("2.2. Mã hóa TripleDES (DESede/CBC/PKCS5Padding)");
        setDefaultCloseOperation(DISPOSE_ON_CLOSE);
        setSize(680, 460);
        setLocationRelativeTo(null);

        txtPlain.setLineWrap(true);
        txtCipher.setLineWrap(true);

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
        form.add(new JLabel("Key (>=24 byte):"), g);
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
        btnSave.addActionListener(e -> FileTextIO.saveText(this, txtCipher, "3des_cipher.txt"));

        p.add(form, BorderLayout.CENTER);
        p.add(btns, BorderLayout.SOUTH);
        setContentPane(p);
    }

    public void setPlaintext(String s) { txtPlain.setText(s); }
    public void setKey(String s) { txtKey.setText(s); }
    public void setCiphertext(String s) { txtCipher.setText(s); }

    public void doEncrypt() {
        try {
            String out = TripleDESCipher.encrypt(txtPlain.getText(), txtKey.getText());
            txtCipher.setText(out);
            HistoryDao.tryInsert("3DES", "ENCRYPT", "local", txtPlain.getText().length(), out.length());
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Lỗi TripleDES Encrypt: " + ex.getMessage(),
                    "Lỗi TripleDES", JOptionPane.ERROR_MESSAGE);
        }
    }

    public void doDecrypt() {
        try {
            String out = TripleDESCipher.decrypt(txtCipher.getText(), txtKey.getText());
            txtPlain.setText(out);
            HistoryDao.tryInsert("3DES", "DECRYPT", "local", txtCipher.getText().length(), out.length());
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Lỗi TripleDES Decrypt: " + ex.getMessage(),
                    "Lỗi TripleDES", JOptionPane.ERROR_MESSAGE);
        }
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> new frm_TripleDES().setVisible(true));
    }
}
