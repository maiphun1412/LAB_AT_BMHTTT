package week_05;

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

public class frm_SHA extends JFrame {

    private JTextArea txt_plaintext;
    private JButton btn_sha;
    private JTextArea txt_sha1;
    private JTextArea txt_sha256;
    private JTextArea txt_sha512;
    private JLabel lbl_status;

    public frm_SHA() {
        initComponents();
        setLocationRelativeTo(null);
    }

    private void initComponents() {
        setTitle("SHA Hash");
        setDefaultCloseOperation(JFrame.DISPOSE_ON_CLOSE);

        JPanel root = new JPanel(new GridBagLayout());
        root.setBorder(BorderFactory.createEmptyBorder(14, 16, 14, 16));
        GridBagConstraints g = new GridBagConstraints();
        g.insets = new Insets(5, 6, 5, 6);
        g.fill = GridBagConstraints.HORIZONTAL;

        JLabel title = new JLabel("HỌ HÀM BĂM SHA (SHA-1, SHA-256, SHA-512)");
        title.setFont(new Font("Segoe UI", Font.BOLD, 18));
        g.gridx = 0; g.gridy = 0; g.gridwidth = 2; g.weightx = 1.0;
        root.add(title, g);

        g.gridwidth = 1;
        Font mono = new Font("Monospaced", Font.PLAIN, 12);

        g.gridx = 0; g.gridy = 1; g.weightx = 0; g.anchor = GridBagConstraints.NORTHWEST;
        root.add(new JLabel("Plaintext:"), g);
        txt_plaintext = new JTextArea(2, 52); txt_plaintext.setLineWrap(true);
        g.gridx = 1; g.weightx = 1.0; g.weighty = 0.25; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_plaintext), g);

        JPanel bar = new JPanel(new FlowLayout(FlowLayout.LEFT, 0, 0));
        btn_sha = new JButton("SHA Hash");
        bar.add(btn_sha);
        g.gridx = 1; g.gridy = 2; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(bar, g);

        txt_sha1 = new JTextArea(1, 52); txt_sha1.setLineWrap(true); txt_sha1.setEditable(false); txt_sha1.setFont(mono);
        txt_sha256 = new JTextArea(2, 52); txt_sha256.setLineWrap(true); txt_sha256.setEditable(false); txt_sha256.setFont(mono);
        txt_sha512 = new JTextArea(3, 52); txt_sha512.setLineWrap(true); txt_sha512.setEditable(false); txt_sha512.setFont(mono);

        Object[][] outs = {{"SHA-1:", txt_sha1, 0.18}, {"SHA-256:", txt_sha256, 0.22}, {"SHA-512:", txt_sha512, 0.35}};
        for (int i = 0; i < outs.length; i++) {
            g.gridx = 0; g.gridy = 3 + i; g.weightx = 0; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
            root.add(new JLabel((String) outs[i][0]), g);
            g.gridx = 1; g.weightx = 1.0; g.weighty = (Double) outs[i][2]; g.fill = GridBagConstraints.BOTH;
            root.add(new JScrollPane((JTextArea) outs[i][1]), g);
        }

        lbl_status = new JLabel("Nhập văn bản rồi bấm SHA Hash.");
        g.gridx = 0; g.gridy = 6; g.gridwidth = 2; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(lbl_status, g);

        btn_sha.addActionListener(evt -> {
            String text = txt_plaintext.getText();
            try {
                txt_sha1.setText(SHAUtil.sha1(text));
                txt_sha256.setText(SHAUtil.sha256(text));
                txt_sha512.setText(SHAUtil.sha512(text));
                HistoryDao.tryInsertDigest("SHA-1", "TEXT", null, txt_sha1.getText());
                HistoryDao.tryInsertDigest("SHA-512", "TEXT", null, txt_sha512.getText());
                lbl_status.setText("<html>Độ dài: 40 / 64 / 128 ký tự HEX. "
                        + HistoryDao.tryInsertDigest("SHA-256", "TEXT", null, txt_sha256.getText()) + "</html>");
            } catch (Exception ex) {
                JOptionPane.showMessageDialog(this, ex.getMessage(), "Lỗi", JOptionPane.ERROR_MESSAGE);
            }
        });

        setContentPane(root);
        setSize(720, 440);
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> {
            try { UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName()); } catch (Exception ignored) {}
            new frm_SHA().setVisible(true);
        });
    }
}
