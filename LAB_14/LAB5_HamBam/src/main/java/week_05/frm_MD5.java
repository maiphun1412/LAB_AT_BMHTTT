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
import javax.swing.JTextField;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;

public class frm_MD5 extends JFrame {

    private JTextArea txt_plaintext;
    private JButton btn_md5;
    private JTextField txt_hash;
    private JLabel lbl_status;

    public frm_MD5() {
        initComponents();
        setLocationRelativeTo(null);
    }

    private void initComponents() {
        setTitle("MD5 Hash");
        setDefaultCloseOperation(JFrame.DISPOSE_ON_CLOSE);

        JPanel root = new JPanel(new GridBagLayout());
        root.setBorder(BorderFactory.createEmptyBorder(14, 16, 14, 16));
        GridBagConstraints g = new GridBagConstraints();
        g.insets = new Insets(6, 6, 6, 6);
        g.fill = GridBagConstraints.HORIZONTAL;

        JLabel title = new JLabel("HÀM BĂM MD5");
        title.setFont(new Font("Segoe UI", Font.BOLD, 18));
        g.gridx = 0; g.gridy = 0; g.gridwidth = 2; g.weightx = 1.0;
        root.add(title, g);

        g.gridwidth = 1;
        g.gridx = 0; g.gridy = 1; g.weightx = 0; g.anchor = GridBagConstraints.NORTHWEST;
        root.add(new JLabel("Plaintext:"), g);
        txt_plaintext = new JTextArea(4, 48); txt_plaintext.setLineWrap(true);
        g.gridx = 1; g.weightx = 1.0; g.weighty = 0.7; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_plaintext), g);

        JPanel bar = new JPanel(new FlowLayout(FlowLayout.LEFT, 10, 0));
        btn_md5 = new JButton("MD5 Hash");
        bar.add(btn_md5); bar.add(new JLabel("(kết quả: 128 bit = 32 ký tự HEX)"));
        g.gridx = 1; g.gridy = 2; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(bar, g);

        g.gridx = 0; g.gridy = 3; g.weightx = 0;
        root.add(new JLabel("MD5:"), g);
        txt_hash = new JTextField(46);
        txt_hash.setEditable(false);
        txt_hash.setFont(new Font("Monospaced", Font.PLAIN, 13));
        g.gridx = 1; g.weightx = 1.0;
        root.add(txt_hash, g);

        lbl_status = new JLabel("Nhập văn bản rồi bấm MD5 Hash.");
        g.gridx = 0; g.gridy = 4; g.gridwidth = 2;
        root.add(lbl_status, g);

        btn_md5.addActionListener(evt -> {
            String text = txt_plaintext.getText();
            try {
                String hash = MD5Util.md5(text);
                txt_hash.setText(hash);
                lbl_status.setText("<html>Độ dài " + hash.length() + " ký tự HEX. "
                        + HistoryDao.tryInsertDigest("MD5", "TEXT", null, hash) + "</html>");
            } catch (Exception ex) {
                JOptionPane.showMessageDialog(this, ex.getMessage(), "Lỗi", JOptionPane.ERROR_MESSAGE);
            }
        });

        setContentPane(root);
        setSize(680, 320);
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> {
            try { UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName()); } catch (Exception ignored) {}
            new frm_MD5().setVisible(true);
        });
    }
}
