package week_02;

import javax.swing.*;
import java.awt.*;

public class frm_Menu extends JFrame {
    private final JLabel lblSql = new JLabel("SQL Server: Chưa kết nối");

    public frm_Menu() {
        setTitle("LAB 2 - Mã hóa đối xứng hiện đại (week_02)");
        setDefaultCloseOperation(EXIT_ON_CLOSE);
        setSize(520, 420);
        setLocationRelativeTo(null);

        JPanel root = new JPanel(new BorderLayout(10, 10));
        root.setBorder(BorderFactory.createEmptyBorder(14, 16, 14, 16));

        JLabel title = new JLabel("LAB 2: MÃ HÓA ĐỐI XỨNG HIỆN ĐẠI", SwingConstants.CENTER);
        title.setFont(new Font("SansSerif", Font.BOLD, 16));
        root.add(title, BorderLayout.NORTH);

        JPanel grid = new JPanel(new GridLayout(4, 2, 10, 10));
        JButton btnDes = new JButton("2.1. DES");
        JButton btn3Des = new JButton("2.2. TripleDES");
        JButton btnAes = new JButton("2.3. AES-GCM + Auth");
        JButton btnRc4 = new JButton("2.4. RC4");
        JButton btnTwofish = new JButton("2.5. Twofish");
        JButton btnAesCtr = new JButton("2.6. Bài 01 - AES-CTR");
        JButton btnSql = new JButton("Kết nối SQL Server");
        JButton btnHist = new JButton("Xem Lịch sử");

        grid.add(btnDes);
        grid.add(btn3Des);
        grid.add(btnAes);
        grid.add(btnRc4);
        grid.add(btnTwofish);
        grid.add(btnAesCtr);
        grid.add(btnSql);
        grid.add(btnHist);
        root.add(grid, BorderLayout.CENTER);

        lblSql.setHorizontalAlignment(SwingConstants.CENTER);
        root.add(lblSql, BorderLayout.SOUTH);

        btnDes.addActionListener(e -> new frm_DES().setVisible(true));
        btn3Des.addActionListener(e -> new frm_TripleDES().setVisible(true));
        btnAes.addActionListener(e -> new frm_AES().setVisible(true));
        btnRc4.addActionListener(e -> new frm_RC4().setVisible(true));
        btnTwofish.addActionListener(e -> new frm_Twofish().setVisible(true));
        btnAesCtr.addActionListener(e -> new frm_AES_CTR().setVisible(true));
        btnSql.addActionListener(e -> new frm_KetNoiSQL(this::refreshSqlStatus).setVisible(true));
        btnHist.addActionListener(e -> new frm_LichSu().setVisible(true));

        refreshSqlStatus();
        setContentPane(root);
    }

    public void refreshSqlStatus() {
        if (DbConfig.isReady()) {
            lblSql.setForeground(new Color(0, 128, 0));
            lblSql.setText("SQL Server: Đã cấu hình kết nối");
        } else {
            lblSql.setForeground(new Color(160, 80, 0));
            lblSql.setText("SQL Server: Chưa kết nối");
        }
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> new frm_Menu().setVisible(true));
    }
}
