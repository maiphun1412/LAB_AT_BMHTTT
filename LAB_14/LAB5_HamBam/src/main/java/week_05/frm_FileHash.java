package week_05;

import java.awt.Color;
import java.awt.FlowLayout;
import java.awt.Font;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.nio.file.Path;
import javax.swing.BorderFactory;
import javax.swing.JButton;
import javax.swing.JFileChooser;
import javax.swing.JFrame;
import javax.swing.JLabel;
import javax.swing.JOptionPane;
import javax.swing.JPanel;
import javax.swing.JTextField;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;

public class frm_FileHash extends JFrame {

    private JTextField txt_path;
    private JButton btn_choose;
    private JButton btn_hash;
    private JButton btn_save;
    private JButton btn_verify;
    private JTextField txt_hash;
    private JLabel lbl_result;
    private JLabel lbl_status;

    public frm_FileHash() {
        initComponents();
        setLocationRelativeTo(null);
    }

    private Path selectedFile() {
        if (txt_path.getText().isBlank()) {
            throw new IllegalStateException("Hãy bấm Choose File để chọn tệp.");
        }
        return Path.of(txt_path.getText().trim());
    }

    private void initComponents() {
        setTitle("File Hash - SHA-256");
        setDefaultCloseOperation(JFrame.DISPOSE_ON_CLOSE);

        JPanel root = new JPanel(new GridBagLayout());
        root.setBorder(BorderFactory.createEmptyBorder(14, 16, 14, 16));
        GridBagConstraints g = new GridBagConstraints();
        g.insets = new Insets(6, 6, 6, 6);
        g.fill = GridBagConstraints.HORIZONTAL;

        JLabel title = new JLabel("KIỂM TRA TÍNH TOÀN VẸN TỆP (SHA-256)");
        title.setFont(new Font("Segoe UI", Font.BOLD, 18));
        g.gridx = 0; g.gridy = 0; g.gridwidth = 2; g.weightx = 1.0;
        root.add(title, g);

        g.gridwidth = 1;
        g.gridx = 0; g.gridy = 1; g.weightx = 0;
        root.add(new JLabel("Tệp:"), g);
        JPanel pFile = new JPanel(new FlowLayout(FlowLayout.LEFT, 8, 0));
        txt_path = new JTextField(38);
        btn_choose = new JButton("Choose File");
        pFile.add(txt_path); pFile.add(btn_choose);
        g.gridx = 1; g.weightx = 1.0;
        root.add(pFile, g);

        JPanel pBtns = new JPanel(new FlowLayout(FlowLayout.LEFT, 10, 0));
        btn_hash = new JButton("File Hash");
        btn_save = new JButton("Save Hash");
        btn_verify = new JButton("Verify Hash");
        pBtns.add(btn_hash); pBtns.add(btn_save); pBtns.add(btn_verify);
        g.gridx = 1; g.gridy = 2;
        root.add(pBtns, g);

        g.gridx = 0; g.gridy = 3; g.weightx = 0;
        root.add(new JLabel("SHA-256:"), g);
        txt_hash = new JTextField(48);
        txt_hash.setEditable(false);
        txt_hash.setFont(new Font("Monospaced", Font.PLAIN, 12));
        g.gridx = 1; g.weightx = 1.0;
        root.add(txt_hash, g);

        g.gridx = 0; g.gridy = 4; g.weightx = 0;
        root.add(new JLabel("Kết quả:"), g);
        lbl_result = new JLabel("");
        lbl_result.setFont(new Font("Segoe UI", Font.BOLD, 22));
        g.gridx = 1; g.weightx = 1.0;
        root.add(lbl_result, g);

        lbl_status = new JLabel("Bấm Choose File để chọn tệp.");
        g.gridx = 0; g.gridy = 5; g.gridwidth = 2;
        root.add(lbl_status, g);

        btn_choose.addActionListener(evt -> {
            JFileChooser chooser = new JFileChooser();
            if (chooser.showOpenDialog(this) == JFileChooser.APPROVE_OPTION) {
                txt_path.setText(chooser.getSelectedFile().getAbsolutePath());
                txt_hash.setText("");
                lbl_result.setText("");
            }
        });
        btn_hash.addActionListener(evt -> {
            try {
                Path file = selectedFile();
                String hash = FileHashUtil.sha256(file);
                txt_hash.setText(hash);
                lbl_status.setText("<html>Đã băm tệp " + file.getFileName() + ". "
                        + HistoryDao.tryInsertDigest("SHA-256", "FILE", file.getFileName().toString(), hash) + "</html>");
            } catch (Exception ex) {
                JOptionPane.showMessageDialog(this, ex.getMessage(), "Lỗi", JOptionPane.ERROR_MESSAGE);
            }
        });
        btn_save.addActionListener(evt -> {
            try {
                Path side = FileHashUtil.saveHash(selectedFile());
                lbl_status.setText("<html>Đã lưu " + side + "</html>");
            } catch (Exception ex) {
                JOptionPane.showMessageDialog(this, ex.getMessage(), "Lỗi", JOptionPane.ERROR_MESSAGE);
            }
        });
        btn_verify.addActionListener(evt -> {
            try {
                boolean ok = FileHashUtil.verify(selectedFile());
                lbl_result.setText(ok ? "MATCH" : "MISMATCH");
                lbl_result.setForeground(ok ? new Color(0, 128, 0) : Color.RED);
                lbl_status.setText(ok ? "Tệp KHÔNG bị thay đổi so với lúc Save Hash."
                        : "Tệp ĐÃ BỊ THAY ĐỔI so với lúc Save Hash!");
            } catch (Exception ex) {
                JOptionPane.showMessageDialog(this, ex.getMessage(), "Lỗi", JOptionPane.ERROR_MESSAGE);
            }
        });

        setContentPane(root);
        setSize(700, 320);
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> {
            try { UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName()); } catch (Exception ignored) {}
            new frm_FileHash().setVisible(true);
        });
    }
}
