package week_04;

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
import javax.swing.JTextField;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;

public class frm_DESCS extends JFrame {

    private JTextField txt_key;
    private JButton btn_alicekey;
    private JButton btn_bobkey;
    private JTextArea txt_plaintext;
    private JTextArea txt_ciphertext;
    private JButton btn_encrypt;
    private JButton btn_decrypt;
    private JButton btn_save;
    private JButton btn_open;
    private JLabel lbl_status;

    public frm_DESCS() {
        initComponents();
        setLocationRelativeTo(null);
    }

    private void initComponents() {
        setTitle("DESCS - DES với khóa Diffie-Hellman");
        setDefaultCloseOperation(JFrame.DISPOSE_ON_CLOSE);

        JPanel root = new JPanel(new GridBagLayout());
        root.setBorder(BorderFactory.createEmptyBorder(14, 16, 14, 16));
        GridBagConstraints g = new GridBagConstraints();
        g.insets = new Insets(6, 6, 6, 6);
        g.fill = GridBagConstraints.HORIZONTAL;

        JLabel title = new JLabel("MÃ HÓA DES BẰNG KHÓA CHUNG DIFFIE-HELLMAN");
        title.setFont(new Font("Segoe UI", Font.BOLD, 17));
        g.gridx = 0; g.gridy = 0; g.gridwidth = 2; g.weightx = 1.0;
        root.add(title, g);

        g.gridwidth = 1;
        g.gridx = 0; g.gridy = 1; g.weightx = 0;
        root.add(new JLabel("Key (HEX):"), g);

        JPanel keyBar = new JPanel(new FlowLayout(FlowLayout.LEFT, 8, 0));
        txt_key = new JTextField(18);
        btn_alicekey = new JButton("Open Alice's Key");
        btn_bobkey = new JButton("Open Bob's Key");
        keyBar.add(txt_key); keyBar.add(btn_alicekey); keyBar.add(btn_bobkey);
        g.gridx = 1; g.gridy = 1; g.weightx = 1.0;
        root.add(keyBar, g);

        g.gridx = 0; g.gridy = 2; g.weightx = 0; g.anchor = GridBagConstraints.NORTHWEST;
        root.add(new JLabel("Plaintext:"), g);
        txt_plaintext = new JTextArea(3, 50); txt_plaintext.setLineWrap(true);
        g.gridx = 1; g.gridy = 2; g.weightx = 1.0; g.weighty = 0.45; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_plaintext), g);

        g.gridx = 0; g.gridy = 3; g.weightx = 0; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(new JLabel("Ciphertext:"), g);
        txt_ciphertext = new JTextArea(3, 50); txt_ciphertext.setLineWrap(true);
        g.gridx = 1; g.gridy = 3; g.weightx = 1.0; g.weighty = 0.45; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_ciphertext), g);

        JPanel btns = new JPanel(new FlowLayout(FlowLayout.LEFT, 10, 0));
        btn_encrypt = new JButton("Encrypt");
        btn_decrypt = new JButton("Decrypt");
        btn_save = new JButton("Save to File");
        btn_open = new JButton("Open File");
        btns.add(btn_encrypt); btns.add(btn_decrypt); btns.add(btn_save); btns.add(btn_open);
        g.gridx = 1; g.gridy = 4; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(btns, g);

        lbl_status = new JLabel("Bấm Open Alice's Key hoặc Open Bob's Key.");
        g.gridx = 0; g.gridy = 5; g.gridwidth = 2;
        root.add(lbl_status, g);

        btn_alicekey.addActionListener(evt -> {
            try {
                txt_key.setText(LocalExchange.loadText("A.txt"));
                lbl_status.setText("Đã nạp khóa DES của Alice từ A.txt.");
            } catch (Exception ex) {
                JOptionPane.showMessageDialog(this, ex.getMessage(), "Lỗi", JOptionPane.ERROR_MESSAGE);
            }
        });
        btn_bobkey.addActionListener(evt -> {
            try {
                txt_key.setText(LocalExchange.loadText("B.txt"));
                lbl_status.setText("Đã nạp khóa DES của Bob từ B.txt.");
            } catch (Exception ex) {
                JOptionPane.showMessageDialog(this, ex.getMessage(), "Lỗi", JOptionPane.ERROR_MESSAGE);
            }
        });
        btn_encrypt.addActionListener(evt -> {
            String plaintext = txt_plaintext.getText();
            try {
                txt_ciphertext.setText(CryptoUtil.encryptDes(plaintext, txt_key.getText()));
                lbl_status.setText("Đã mã hóa DES. " + HistoryDao.tryInsert("DESCS", "ENCRYPT", "SUCCESS"));
            } catch (Exception ex) {
                HistoryDao.tryInsert("DESCS", "ENCRYPT", "FAIL");
                JOptionPane.showMessageDialog(this, ex.getMessage(), "Lỗi", JOptionPane.ERROR_MESSAGE);
            }
        });
        btn_decrypt.addActionListener(evt -> {
            try {
                txt_plaintext.setText(CryptoUtil.decryptDes(txt_ciphertext.getText(), txt_key.getText()));
                lbl_status.setText("Đã giải mã DES. " + HistoryDao.tryInsert("DESCS", "DECRYPT", "SUCCESS"));
            } catch (Exception ex) {
                HistoryDao.tryInsert("DESCS", "DECRYPT", "FAIL");
                JOptionPane.showMessageDialog(this, "Giải mã thất bại (sai khóa hoặc bản mã hỏng): " + ex.getMessage(),
                        "Lỗi", JOptionPane.ERROR_MESSAGE);
            }
        });
        btn_save.addActionListener(evt -> {
            String path = FileTextIO.saveText(this, txt_ciphertext, "descs_ciphertext.txt");
            if (path != null) lbl_status.setText("Đã lưu: " + path);
        });
        btn_open.addActionListener(evt -> {
            String path = FileTextIO.openText(this, txt_ciphertext);
            if (path != null) lbl_status.setText("Đã mở: " + path);
        });

        setContentPane(root);
        setSize(720, 410);
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> {
            try { UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName()); } catch (Exception ignored) {}
            new frm_DESCS().setVisible(true);
        });
    }
}
