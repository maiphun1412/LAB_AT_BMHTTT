package week_05;

import java.awt.BorderLayout;
import java.awt.Font;
import java.awt.GridLayout;
import javax.swing.BorderFactory;
import javax.swing.JButton;
import javax.swing.JFrame;
import javax.swing.JLabel;
import javax.swing.JPanel;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;

public class frm_Menu extends JFrame {

    public frm_Menu() {
        initComponents();
        setLocationRelativeTo(null);
    }

    private void initComponents() {
        setTitle("LAB 5 - Hàm băm");
        setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);

        JPanel root = new JPanel(new BorderLayout(10, 12));
        root.setBorder(BorderFactory.createEmptyBorder(18, 22, 18, 22));

        JPanel top = new JPanel(new GridLayout(2, 1, 0, 6));
        JLabel title = new JLabel("LAB 5 - HÀM BĂM, CHỨNG CHỈ SỐ, BCRYPT");
        title.setFont(new Font("Segoe UI", Font.BOLD, 20));
        JLabel sub = new JLabel("Chọn bài để mở form tương ứng:");
        top.add(title); top.add(sub);
        root.add(top, BorderLayout.NORTH);

        JPanel grid = new JPanel(new GridLayout(3, 3, 12, 12));
        JButton btn_md5 = new JButton("5.1 MD5");
        JButton btn_sha = new JButton("5.2 SHA");
        JButton btn_file = new JButton("5.3 File Hash");
        JButton btn_ssl = new JButton("5.4 Chứng chỉ X.509");
        JButton btn_bcrypt = new JButton("5.5 BCrypt");
        JButton btn_sql = new JButton("Kết nối SQL Server");
        JButton btn_history = new JButton("Xem lịch sử băm");

        grid.add(btn_md5); grid.add(btn_sha); grid.add(btn_file);
        grid.add(btn_ssl); grid.add(btn_bcrypt); grid.add(btn_sql);
        grid.add(btn_history);
        root.add(grid, BorderLayout.CENTER);

        btn_md5.addActionListener(evt -> new frm_MD5().setVisible(true));
        btn_sha.addActionListener(evt -> new frm_SHA().setVisible(true));
        btn_file.addActionListener(evt -> new frm_FileHash().setVisible(true));
        btn_ssl.addActionListener(evt -> new frm_SSL().setVisible(true));
        btn_bcrypt.addActionListener(evt -> new frm_BCrypt().setVisible(true));
        btn_sql.addActionListener(evt -> new frm_KetNoiSQL().setVisible(true));
        btn_history.addActionListener(evt -> new frm_LichSu().setVisible(true));

        setContentPane(root);
        setSize(680, 270);
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> {
            try { UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName()); } catch (Exception ignored) {}
            new frm_Menu().setVisible(true);
        });
    }
}
