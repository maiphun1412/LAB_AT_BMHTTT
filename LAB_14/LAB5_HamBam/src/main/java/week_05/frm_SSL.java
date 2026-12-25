package week_05;

import java.awt.FlowLayout;
import java.awt.Font;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.security.cert.X509Certificate;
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

public class frm_SSL extends JFrame {

    private X509Certificate certificate;

    private JTextField txt_cn, txt_o, txt_ou, txt_l, txt_st, txt_c;
    private JButton btn_generate, btn_save;
    private JTextArea txt_info, txt_certificate;
    private JLabel lbl_status;

    public frm_SSL() {
        initComponents();
        setLocationRelativeTo(null);
    }

    private void initComponents() {
        setTitle("X.509 Certificate");
        setDefaultCloseOperation(JFrame.DISPOSE_ON_CLOSE);

        JPanel root = new JPanel(new GridBagLayout());
        root.setBorder(BorderFactory.createEmptyBorder(12, 16, 12, 16));
        GridBagConstraints g = new GridBagConstraints();
        g.insets = new Insets(4, 6, 4, 6);
        g.fill = GridBagConstraints.HORIZONTAL;

        JLabel title = new JLabel("CHỨNG CHỈ X.509 TỰ KÝ (RSA 2048 + SHA256withRSA)");
        title.setFont(new Font("Segoe UI", Font.BOLD, 17));
        g.gridx = 0; g.gridy = 0; g.gridwidth = 4; g.weightx = 1.0;
        root.add(title, g);

        g.gridwidth = 1;
        txt_cn = new JTextField("lab5.local", 16);
        txt_o = new JTextField("Truong Dai hoc", 18);
        txt_ou = new JTextField("Khoa CNTT", 16);
        txt_l = new JTextField("Ho Chi Minh", 18);
        txt_st = new JTextField("Ho Chi Minh", 16);
        txt_c = new JTextField("VN", 6);

        Object[][] fields = {
            {"CN (tên miền):", txt_cn, "O (tổ chức):", txt_o},
            {"OU (đơn vị):", txt_ou, "L (thành phố):", txt_l},
            {"ST (tỉnh):", txt_st, "C (quốc gia):", txt_c},
        };
        for (int r = 0; r < fields.length; r++) {
            g.gridy = r + 1;
            g.gridx = 0; g.weightx = 0; root.add(new JLabel((String) fields[r][0]), g);
            g.gridx = 1; g.weightx = 0.5; root.add((JTextField) fields[r][1], g);
            g.gridx = 2; g.weightx = 0; root.add(new JLabel((String) fields[r][2]), g);
            g.gridx = 3; g.weightx = 0.5; root.add((JTextField) fields[r][3], g);
        }

        JPanel pBtns = new JPanel(new FlowLayout(FlowLayout.LEFT, 10, 0));
        btn_generate = new JButton("Generate Certificate");
        btn_save = new JButton("Save Certificate");
        pBtns.add(btn_generate); pBtns.add(btn_save);
        g.gridx = 1; g.gridy = 4; g.gridwidth = 3;
        root.add(pBtns, g);

        Font mono = new Font("Monospaced", Font.PLAIN, 12);
        g.gridwidth = 1; g.gridx = 0; g.gridy = 5; g.weightx = 0; g.anchor = GridBagConstraints.NORTHWEST;
        root.add(new JLabel("Thông tin:"), g);
        txt_info = new JTextArea(6, 54); txt_info.setLineWrap(true); txt_info.setEditable(false); txt_info.setFont(mono);
        g.gridx = 1; g.gridwidth = 3; g.weightx = 1.0; g.weighty = 0.42; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_info), g);

        g.gridwidth = 1; g.gridx = 0; g.gridy = 6; g.weightx = 0; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(new JLabel("PEM:"), g);
        txt_certificate = new JTextArea(8, 54); txt_certificate.setLineWrap(false); txt_certificate.setEditable(false); txt_certificate.setFont(mono);
        g.gridx = 1; g.gridwidth = 3; g.weightx = 1.0; g.weighty = 0.58; g.fill = GridBagConstraints.BOTH;
        root.add(new JScrollPane(txt_certificate), g);

        lbl_status = new JLabel("Nhập thông tin rồi bấm Generate Certificate.");
        g.gridx = 0; g.gridy = 7; g.gridwidth = 4; g.weighty = 0; g.fill = GridBagConstraints.HORIZONTAL;
        root.add(lbl_status, g);

        btn_generate.addActionListener(evt -> {
            try {
                certificate = SSLUtil.generate(txt_cn.getText(), txt_o.getText(), txt_ou.getText(),
                        txt_l.getText(), txt_st.getText(), txt_c.getText());
                txt_info.setText(SSLUtil.describe(certificate));
                txt_info.setCaretPosition(0);
                txt_certificate.setText(SSLUtil.toPem(certificate));
                txt_certificate.setCaretPosition(0);
                lbl_status.setText("<html>Đã tạo chứng chỉ. " + HistoryDao.tryInsertCertificate(certificate) + "</html>");
            } catch (Exception ex) {
                JOptionPane.showMessageDialog(this, "Không tạo được chứng chỉ: " + ex.getMessage(),
                        "Lỗi", JOptionPane.ERROR_MESSAGE);
            }
        });
        btn_save.addActionListener(evt -> {
            if (certificate == null) {
                JOptionPane.showMessageDialog(this, "Hãy Generate Certificate trước.");
                return;
            }
            String path = FileTextIO.saveString(this, txt_certificate.getText(), "lab5_certificate.pem.txt");
            if (path != null) lbl_status.setText("<html>Đã lưu chứng chỉ PEM: " + path + "</html>");
        });

        setContentPane(root);
        setSize(760, 560);
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> {
            try { UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName()); } catch (Exception ignored) {}
            new frm_SSL().setVisible(true);
        });
    }
}
