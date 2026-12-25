package week_02;

import javax.swing.*;
import java.awt.*;

public class frm_LichSu extends JFrame {
    private final JTable tbl = new JTable(HistoryDao.emptyModel());
    private final JLabel lblInfo = new JLabel("Sẵn sàng tải lịch sử từ dbo.crypto_history");

    public frm_LichSu() {
        setTitle("Lịch sử mã hóa / giải mã - LAB 2");
        setDefaultCloseOperation(DISPOSE_ON_CLOSE);
        setSize(760, 420);
        setLocationRelativeTo(null);

        JPanel top = new JPanel(new FlowLayout(FlowLayout.LEFT));
        JButton btnLoad = new JButton("Tải 100 dòng mới nhất");
        JButton btnSql = new JButton("Cấu hình SQL");
        top.add(btnLoad);
        top.add(btnSql);
        top.add(lblInfo);

        btnLoad.addActionListener(e -> reload());
        btnSql.addActionListener(e -> new frm_KetNoiSQL(this::reload).setVisible(true));

        add(top, BorderLayout.NORTH);
        add(new JScrollPane(tbl), BorderLayout.CENTER);
    }

    public void reload() {
        try {
            tbl.setModel(HistoryDao.loadLatest(100));
            lblInfo.setForeground(new Color(0, 128, 0));
            lblInfo.setText("Đã tải " + tbl.getRowCount() + " bản ghi.");
        } catch (Exception ex) {
            lblInfo.setForeground(Color.RED);
            lblInfo.setText("Lỗi SQL: " + ex.getMessage());
            JOptionPane.showMessageDialog(this, "Không tải được lịch sử:\n" + ex.getMessage(),
                    "Lỗi lịch sử SQL", JOptionPane.ERROR_MESSAGE);
        }
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(() -> new frm_LichSu().setVisible(true));
    }
}
