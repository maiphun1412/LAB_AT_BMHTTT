package week_03;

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
import javax.swing.JScrollPane;
import javax.swing.JTextArea;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;

public class frm_RSA_AES extends JFrame {

    private final RSA_AES_Cipher hybrid = new RSA_AES_Cipher();

    private JTextArea txt_public;
    private JTextArea txt_private;
    private JButton btn_generate;
    private JButton btn_savekeys;
    private JButton btn_loadkeys;
    private JTextArea txt_plaintext;
    private JTextArea txt_ciphertext;
    private JButton btn_encrypt;
    private JButton btn_decrypt;
    private JButton btn_tamper;
    private JLabel lbl_status;

    public frm_RSA_AES() {
        initComponents();
        setLocationRelativeTo(null);
    }

    private void initComponents() {
        setTitle("RSA + AES Cipher");
        setDefaultCloseOperation(JFrame.DISPOSE_ON_CLOSE);

        JPanel root = new JPanel(new GridBagLayout());
        root.setBorder(BorderFactory.createEmptyBorder(14, 16, 14, 16));
        GridBagConstraints g = new GridBagConstraints();
        g.insets = new Insets(5, 6, 5, 6);
        g.fill = GridBagConstraints.HORIZONTAL;

        JLabel title = new JLabel("HỆ MÃ LAI RSA + AES-GCM (VĂN BẢN DÀI)");
        title.setFont(new Font("Segoe UI", Font.BOLD, 18));
        g.gridx = 0; g.gridy = 0; g.gridwidth = 2; g.weightx = 1.0;
        root.add(title, g);

        g.gridwidth = 1;
        txt_public = new JTextArea(2, 54); txt_public.setLineWrap(true); txt_public.setEditable(false);
        txt_private = new JTextArea(2, 54); txt_private.setLineWrap(true); txt_private.setEditable(false);
        txt_plaintext = new JTextArea(4, 54); txt_plaintext.setLineWrap(true);
        txt_ciphertext = new JTextArea(4, 54); txt_ciphertext.setLineWrap(true);

        g.gridx = 0; g.gridy = 1; g.weightx = 0; g.anchor = GridBagConstraints.NORTHWEST;
        root.add(new JLabel("Public key:"), g);
        g.gridx = 1; g.weightx = 1.0; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_public), g);

        g.gridx = 0; g.gridy = 2; g.weightx = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(new JLabel("Private key:"), g);
        g.gridx = 1; g.weightx = 1.0; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_private), g);

        JPanel keyBtns = new JPanel(new FlowLayout(FlowLayout.LEFT, 10, 0));
        btn_generate = new JButton("Generate Keys");
        btn_savekeys = new JButton("Save Keys");
        btn_loadkeys = new JButton("Load Keys");
        keyBtns.add(btn_generate); keyBtns.add(btn_savekeys); keyBtns.add(btn_loadkeys);
        g.gridx = 1; g.gridy = 3; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(keyBtns, g);

        g.gridx = 0; g.gridy = 4; g.weightx = 0;
        root.add(new JLabel("Plaintext:"), g);
        g.gridx = 1; g.weightx = 1.0; g.weighty = 0.45; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_plaintext), g);

        g.gridx = 0; g.gridy = 5; g.weightx = 0; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(new JLabel("Ciphertext:"), g);
        g.gridx = 1; g.weightx = 1.0; g.weighty = 0.55; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_ciphertext), g);

        JPanel actBtns = new JPanel(new FlowLayout(FlowLayout.LEFT, 10, 0));
        btn_encrypt = new JButton("Encrypt");
        btn_decrypt = new JButton("Decrypt");
        btn_tamper = new JButton("Sửa 1 ký tự bản mã");
        actBtns.add(btn_encrypt); actBtns.add(btn_decrypt); actBtns.add(btn_tamper);
        g.gridx = 1; g.gridy = 6; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(actBtns, g);

        lbl_status = new JLabel("Bấm Generate Keys hoặc Load Keys.");
        g.gridx = 0; g.gridy = 7; g.gridwidth = 2;
        root.add(lbl_status, g);

        btn_generate.addActionListener(evt -> btn_generateActionPerformed());
        btn_savekeys.addActionListener(evt -> btn_savekeysActionPerformed());
        btn_loadkeys.addActionListener(evt -> btn_loadkeysActionPerformed());
        btn_encrypt.addActionListener(evt -> btn_encryptActionPerformed());
        btn_decrypt.addActionListener(evt -> btn_decryptActionPerformed());
        btn_tamper.addActionListener(evt -> btn_tamperActionPerformed());

        setContentPane(root);
        setSize(760, 560);
    }

    private void showKeys() {
        txt_public.setText(hybrid.getPublicKeyBase64());
        txt_private.setText(hybrid.getPrivateKeyBase64());
        txt_public.setCaretPosition(0);
        txt_private.setCaretPosition(0);
    }

    private void btn_generateActionPerformed() {
        try {
            hybrid.generateKeys();
            showKeys();
            lbl_status.setText("Đã tạo cặp khóa mới. Bản mã/chữ ký cũ sẽ không dùng được với khóa mới.");
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Không tạo được khóa: " + ex.getMessage(),
                    "Lỗi", JOptionPane.ERROR_MESSAGE);
        }
    }

    private void btn_savekeysActionPerformed() {
        if (txt_public.getText().isEmpty()) {
            JOptionPane.showMessageDialog(this, "Chưa có khóa để lưu.");
            return;
        }
        String content = CryptoSupport.toKeyFile(txt_public.getText(), txt_private.getText());
        String path = FileTextIO.saveString(this, content, "rsa_aes_keys.txt");
        if (path != null) {
            lbl_status.setText("Đã lưu khóa vào: " + path + " (giữ bí mật dòng PRIVATE).");
        }
    }

    private void btn_loadkeysActionPerformed() {
        String content = FileTextIO.openString(this);
        if (content == null) {
            return;
        }
        try {
            String[] keys = CryptoSupport.fromKeyFile(content);
            hybrid.loadKeys(keys[0], keys[1]);
            txt_public.setText(keys[0]);
            txt_private.setText(keys[1]);
            lbl_status.setText("Đã nạp khóa từ tệp.");
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Tệp khóa không hợp lệ: " + ex.getMessage(),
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
            String ciphertext = hybrid.encrypt(plaintext);
            txt_ciphertext.setText(ciphertext);
            txt_ciphertext.setCaretPosition(0);
            lbl_status.setText("Đã mã hóa RSA-AES (" + ciphertext.length() + " ký tự Base64). "
                    + HistoryDao.tryInsert("RSA-AES", "ENCRYPT", plaintext.length(), true));
        } catch (Exception ex) {
            HistoryDao.tryInsert("RSA-AES", "ENCRYPT", plaintext.length(), false);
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
            String plaintext = hybrid.decrypt(ciphertext);
            txt_plaintext.setText(plaintext);
            txt_plaintext.setCaretPosition(0);
            lbl_status.setText("Đã giải mã RSA-AES. " + HistoryDao.tryInsert("RSA-AES", "DECRYPT", ciphertext.length(), true));
        } catch (Exception ex) {
            HistoryDao.tryInsert("RSA-AES", "DECRYPT", ciphertext.length(), false);
            lbl_status.setText("Giải mã RSA-AES THẤT BẠI (sai khóa hoặc bản mã bị sửa).");
            JOptionPane.showMessageDialog(this, "Giải mã thất bại: sai khóa riêng hoặc bản mã bị sửa.\n" + ex,
                    "Giải mã thất bại", JOptionPane.ERROR_MESSAGE);
        }
    }

    private void btn_tamperActionPerformed() {
        String c = txt_ciphertext.getText();
        if (c.length() < 400) {
            JOptionPane.showMessageDialog(this, "Hãy Encrypt trước.");
            return;
        }
        int i = c.length() / 2;
        char replaced = c.charAt(i) == 'A' ? 'B' : 'A';
        txt_ciphertext.setText(c.substring(0, i) + replaced + c.substring(i + 1));
        lbl_status.setText("Đã sửa ký tự thứ " + i + " của bản mã. Bấm Decrypt để xem AES-GCM phát hiện.");
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> {
            try { UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName()); } catch (Exception ignored) {}
            new frm_RSA_AES().setVisible(true);
        });
    }
}
