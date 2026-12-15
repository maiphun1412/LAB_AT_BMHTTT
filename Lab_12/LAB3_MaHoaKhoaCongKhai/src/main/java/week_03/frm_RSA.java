package week_03;

import java.awt.FlowLayout;
import java.awt.Font;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import javax.swing.BorderFactory;
import javax.swing.JButton;
import javax.swing.JComboBox;
import javax.swing.JFrame;
import javax.swing.JLabel;
import javax.swing.JOptionPane;
import javax.swing.JPanel;
import javax.swing.JScrollPane;
import javax.swing.JTextArea;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;

public class frm_RSA extends JFrame {

    private final RSACipher rsa = new RSACipher();

    private JComboBox<String> cbo_bits;
    private JButton btn_generate;
    private JLabel lbl_keyinfo;
    private JTextArea txt_plaintext;
    private JTextArea txt_ciphertext;
    private JButton btn_encrypt;
    private JButton btn_decrypt;
    private JLabel lbl_status;

    public frm_RSA() {
        initComponents();
        setLocationRelativeTo(null);
    }

    private void initComponents() {
        setTitle("RSA Cipher");
        setDefaultCloseOperation(JFrame.DISPOSE_ON_CLOSE);

        JPanel root = new JPanel(new GridBagLayout());
        root.setBorder(BorderFactory.createEmptyBorder(14, 16, 14, 16));
        GridBagConstraints g = new GridBagConstraints();
        g.insets = new Insets(6, 6, 6, 6);
        g.fill = GridBagConstraints.HORIZONTAL;

        JLabel title = new JLabel("MẬT MÃ RSA (OAEP - SHA-256)");
        title.setFont(new Font("Segoe UI", Font.BOLD, 18));
        g.gridx = 0; g.gridy = 0; g.gridwidth = 2; g.weightx = 1.0;
        root.add(title, g);

        g.gridwidth = 1;
        g.gridx = 0; g.gridy = 1; g.weightx = 0;
        root.add(new JLabel("Key size:"), g);

        JPanel keyBar = new JPanel(new FlowLayout(FlowLayout.LEFT, 8, 0));
        cbo_bits = new JComboBox<>(new String[] {"2048", "3072"});
        btn_generate = new JButton("Generate Keys");
        lbl_keyinfo = new JLabel("Chưa có khóa.");
        keyBar.add(cbo_bits);
        keyBar.add(btn_generate);
        keyBar.add(lbl_keyinfo);
        g.gridx = 1; g.gridy = 1; g.weightx = 1.0;
        root.add(keyBar, g);

        g.gridx = 0; g.gridy = 2; g.weightx = 0; g.anchor = GridBagConstraints.NORTHWEST;
        root.add(new JLabel("Plaintext:"), g);
        txt_plaintext = new JTextArea(3, 50);
        txt_plaintext.setLineWrap(true);
        g.gridx = 1; g.gridy = 2; g.weightx = 1.0; g.weighty = 0.35; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_plaintext), g);

        g.gridx = 0; g.gridy = 3; g.weightx = 0; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(new JLabel("Ciphertext:"), g);
        txt_ciphertext = new JTextArea(5, 50);
        txt_ciphertext.setLineWrap(true);
        g.gridx = 1; g.gridy = 3; g.weightx = 1.0; g.weighty = 0.65; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_ciphertext), g);

        JPanel actions = new JPanel(new FlowLayout(FlowLayout.LEFT, 10, 0));
        btn_encrypt = new JButton("Encrypt");
        btn_decrypt = new JButton("Decrypt");
        actions.add(btn_encrypt);
        actions.add(btn_decrypt);
        g.gridx = 1; g.gridy = 4; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(actions, g);

        lbl_status = new JLabel("Bấm Generate Keys để tạo cặp khóa.");
        g.gridx = 0; g.gridy = 5; g.gridwidth = 2;
        root.add(lbl_status, g);

        btn_generate.addActionListener(evt -> btn_generateActionPerformed());
        btn_encrypt.addActionListener(evt -> btn_encryptActionPerformed());
        btn_decrypt.addActionListener(evt -> btn_decryptActionPerformed());

        setContentPane(root);
        setSize(740, 440);
    }

    private void btn_generateActionPerformed() {
        int bits = Integer.parseInt((String) cbo_bits.getSelectedItem());
        try {
            long start = System.currentTimeMillis();
            rsa.generateKeys(bits);
            long ms = System.currentTimeMillis() - start;
            lbl_keyinfo.setText("RSA-" + bits + ": tạo khóa " + ms + " ms, tối đa " + rsa.maxPlaintextBytes() + " byte");
            lbl_status.setText("Đã tạo cặp khóa. Khóa công khai dùng để mã hóa, khóa riêng để giải mã.");
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Không tạo được khóa: " + ex.getMessage(),
                    "Lỗi", JOptionPane.ERROR_MESSAGE);
        }
    }

    private void btn_encryptActionPerformed() {
        String plaintext = txt_plaintext.getText();
        if (plaintext.isEmpty()) {
            JOptionPane.showMessageDialog(this, "Hãy nhập Plaintext trước khi mã hóa.");
            return;
        }
        try {
            String ciphertext = rsa.encrypt(plaintext);
            txt_ciphertext.setText(ciphertext);
            txt_ciphertext.setCaretPosition(0);
            lbl_status.setText("Đã mã hóa RSA (" + ciphertext.length() + " ký tự Base64). "
                    + HistoryDao.tryInsert("RSA", "ENCRYPT", plaintext.length(), true));
        } catch (Exception ex) {
            HistoryDao.tryInsert("RSA", "ENCRYPT", plaintext.length(), false);
            JOptionPane.showMessageDialog(this, "Mã hóa thất bại: " + ex.getMessage(),
                    "Lỗi", JOptionPane.ERROR_MESSAGE);
        }
    }

    private void btn_decryptActionPerformed() {
        String ciphertext = txt_ciphertext.getText();
        if (ciphertext.isEmpty()) {
            JOptionPane.showMessageDialog(this, "Hãy nhập Ciphertext trước khi giải mã.");
            return;
        }
        try {
            String plaintext = rsa.decrypt(ciphertext);
            txt_plaintext.setText(plaintext);
            txt_plaintext.setCaretPosition(0);
            lbl_status.setText("Đã giải mã RSA. " + HistoryDao.tryInsert("RSA", "DECRYPT", ciphertext.length(), true));
        } catch (Exception ex) {
            HistoryDao.tryInsert("RSA", "DECRYPT", ciphertext.length(), false);
            lbl_status.setText("Giải mã RSA THẤT BẠI (sai khóa hoặc bản mã bị sửa).");
            JOptionPane.showMessageDialog(this, "Giải mã thất bại: sai khóa riêng hoặc bản mã bị sửa.\n" + ex,
                    "Giải mã thất bại", JOptionPane.ERROR_MESSAGE);
        }
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> {
            try { UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName()); } catch (Exception ignored) {}
            new frm_RSA().setVisible(true);
        });
    }
}
