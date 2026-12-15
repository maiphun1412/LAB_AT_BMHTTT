package week_03;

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
import javax.swing.JScrollPane;
import javax.swing.JTextArea;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;

public class frm_ECC_Signature extends JFrame {

    private final ECCSignature ecdsa = new ECCSignature();

    private JTextArea txt_public;
    private JTextArea txt_private;
    private JButton btn_generate;
    private JButton btn_savekeys;
    private JButton btn_loadkeys;
    private JTextArea txt_message;
    private JTextArea txt_signature;
    private JButton btn_sign;
    private JButton btn_verify;
    private JLabel lbl_result;
    private JLabel lbl_status;

    public frm_ECC_Signature() {
        initComponents();
        setLocationRelativeTo(null);
    }

    private void initComponents() {
        setTitle("ECDSA Signature");
        setDefaultCloseOperation(JFrame.DISPOSE_ON_CLOSE);

        JPanel root = new JPanel(new GridBagLayout());
        root.setBorder(BorderFactory.createEmptyBorder(14, 16, 14, 16));
        GridBagConstraints g = new GridBagConstraints();
        g.insets = new Insets(5, 6, 5, 6);
        g.fill = GridBagConstraints.HORIZONTAL;

        JLabel title = new JLabel("CHỮ KÝ SỐ ECDSA (SHA256withECDSA)");
        title.setFont(new Font("Segoe UI", Font.BOLD, 18));
        g.gridx = 0; g.gridy = 0; g.gridwidth = 2; g.weightx = 1.0;
        root.add(title, g);

        g.gridwidth = 1;
        txt_public = new JTextArea(2, 52); txt_public.setLineWrap(true); txt_public.setEditable(false);
        txt_private = new JTextArea(2, 52); txt_private.setLineWrap(true); txt_private.setEditable(false);
        txt_message = new JTextArea(2, 52); txt_message.setLineWrap(true);
        txt_signature = new JTextArea(2, 52); txt_signature.setLineWrap(true);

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
        root.add(new JLabel("Message:"), g);
        g.gridx = 1; g.weightx = 1.0; g.weighty = 0.4; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_message), g);

        g.gridx = 0; g.gridy = 5; g.weightx = 0; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(new JLabel("Signature:"), g);
        g.gridx = 1; g.weightx = 1.0; g.weighty = 0.4; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_signature), g);

        JPanel actBtns = new JPanel(new FlowLayout(FlowLayout.LEFT, 12, 0));
        btn_sign = new JButton("Sign");
        btn_verify = new JButton("Verify");
        lbl_result = new JLabel("");
        lbl_result.setFont(new Font("Segoe UI", Font.BOLD, 20));
        actBtns.add(btn_sign); actBtns.add(btn_verify); actBtns.add(lbl_result);
        g.gridx = 1; g.gridy = 6; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(actBtns, g);

        lbl_status = new JLabel("Bấm Generate Keys hoặc Load Keys.");
        g.gridx = 0; g.gridy = 7; g.gridwidth = 2;
        root.add(lbl_status, g);

        btn_generate.addActionListener(evt -> btn_generateActionPerformed());
        btn_savekeys.addActionListener(evt -> btn_savekeysActionPerformed());
        btn_loadkeys.addActionListener(evt -> btn_loadkeysActionPerformed());
        btn_sign.addActionListener(evt -> btn_signActionPerformed());
        btn_verify.addActionListener(evt -> btn_verifyActionPerformed());

        setContentPane(root);
        setSize(740, 500);
    }

    private void showKeys() {
        txt_public.setText(ecdsa.getPublicKeyBase64());
        txt_private.setText(ecdsa.getPrivateKeyBase64());
        txt_public.setCaretPosition(0);
        txt_private.setCaretPosition(0);
    }

    private void btn_generateActionPerformed() {
        try {
            ecdsa.generateKeys();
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
        String path = FileTextIO.saveString(this, content, "ecdsa_keys.txt");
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
            ecdsa.loadKeys(keys[0], keys[1]);
            txt_public.setText(keys[0]);
            txt_private.setText(keys[1]);
            lbl_status.setText("Đã nạp khóa từ tệp.");
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Tệp khóa không hợp lệ: " + ex.getMessage(),
                    "Lỗi", JOptionPane.ERROR_MESSAGE);
        }
    }

    private void btn_signActionPerformed() {
        String message = txt_message.getText();
        try {
            txt_signature.setText(ecdsa.sign(message));
            lbl_result.setText("");
            lbl_status.setText("Đã ký bằng KHÓA RIÊNG. " + HistoryDao.tryInsert("ECDSA", "SIGN", message.length(), true));
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Ký thất bại: " + ex.getMessage(),
                    "Lỗi", JOptionPane.ERROR_MESSAGE);
        }
    }

    private void btn_verifyActionPerformed() {
        String message = txt_message.getText();
        try {
            boolean ok = ecdsa.verify(message, txt_signature.getText());
            lbl_result.setText(ok ? "VALID" : "INVALID");
            lbl_result.setForeground(ok ? new Color(0, 128, 0) : Color.RED);
            lbl_status.setText("Đã xác minh bằng KHÓA CÔNG KHAI. " + HistoryDao.tryInsert("ECDSA", "VERIFY", message.length(), ok));
        } catch (Exception ex) {
            JOptionPane.showMessageDialog(this, "Xác minh thất bại: " + ex.getMessage(),
                    "Lỗi", JOptionPane.ERROR_MESSAGE);
        }
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> {
            try { UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName()); } catch (Exception ignored) {}
            new frm_ECC_Signature().setVisible(true);
        });
    }
}
