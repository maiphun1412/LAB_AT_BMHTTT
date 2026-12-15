package week_03;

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

    private JButton btn_rsa;
    private JButton btn_ecc;
    private JButton btn_rsaaes;
    private JButton btn_signature;
    private JButton btn_sql;
    private JButton btn_history;

    public frm_Menu() {
        initComponents();
        setLocationRelativeTo(null);
    }

    private void initComponents() {
        setTitle("LAB 3 - Mã hóa khóa công khai");
        setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);

        JPanel root = new JPanel(new BorderLayout(10, 12));
        root.setBorder(BorderFactory.createEmptyBorder(18, 22, 18, 22));

        JPanel top = new JPanel(new GridLayout(2, 1, 0, 6));
        JLabel title = new JLabel("LAB 3 - MÃ HÓA KHÓA CÔNG KHAI");
        title.setFont(new Font("Segoe UI", Font.BOLD, 20));
        JLabel sub = new JLabel("Chọn một bài để mở form tương ứng (bài 3.1 chạy RSADemo.java bằng Run File):");
        top.add(title);
        top.add(sub);
        root.add(top, BorderLayout.NORTH);

        JPanel grid = new JPanel(new GridLayout(2, 3, 12, 12));
        btn_rsa = new JButton("3.2 RSA (Swing)");
        btn_ecc = new JButton("3.3 ECC");
        btn_rsaaes = new JButton("3.4 RSA + AES");
        btn_signature = new JButton("3.5 Chữ ký ECDSA");
        btn_sql = new JButton("Kết nối SQL Server");
        btn_history = new JButton("Xem lịch sử");

        grid.add(btn_rsa);
        grid.add(btn_ecc);
        grid.add(btn_rsaaes);
        grid.add(btn_signature);
        grid.add(btn_sql);
        grid.add(btn_history);
        root.add(grid, BorderLayout.CENTER);

        btn_rsa.addActionListener(evt -> new frm_RSA().setVisible(true));
        btn_ecc.addActionListener(evt -> new frm_ECC().setVisible(true));
        btn_rsaaes.addActionListener(evt -> new frm_RSA_AES().setVisible(true));
        btn_signature.addActionListener(evt -> new frm_ECC_Signature().setVisible(true));
        btn_sql.addActionListener(evt -> new frm_KetNoiSQL().setVisible(true));
        btn_history.addActionListener(evt -> new frm_LichSu().setVisible(true));

        setContentPane(root);
        setSize(680, 230);
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> {
            try { UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName()); } catch (Exception ignored) {}
            new frm_Menu().setVisible(true);
        });
    }
}
