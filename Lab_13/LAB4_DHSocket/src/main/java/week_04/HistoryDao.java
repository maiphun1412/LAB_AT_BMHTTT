package week_04;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import javax.swing.table.DefaultTableModel;

public final class HistoryDao {

    private HistoryDao() {
    }

    public static void insert(String actor, String action, String result) throws SQLException {
        String sql = "INSERT INTO dbo.EventHistory(actor, action_name, result_status) VALUES (?, ?, ?)";
        try (Connection con = DbConfig.open(); PreparedStatement ps = con.prepareStatement(sql)) {
            ps.setString(1, actor);
            ps.setString(2, action.length() > 100 ? action.substring(0, 100) : action);
            ps.setString(3, result);
            ps.executeUpdate();
        }
    }

    public static String tryInsert(String actor, String action, String result) {
        if (!DbConfig.isReady()) {
            return "(Chưa kết nối SQL Server - chưa lưu lịch sử)";
        }
        try {
            insert(actor, action, result);
            return "(Đã lưu lịch sử SQL Server)";
        } catch (SQLException ex) {
            return "(Lỗi lưu lịch sử: " + ex.getMessage() + ")";
        }
    }

    public static DefaultTableModel emptyModel() {
        return new DefaultTableModel(new Object[] {"ID", "Thời gian", "Tác nhân", "Thao tác", "Kết quả"}, 0) {
            @Override
            public boolean isCellEditable(int row, int column) {
                return false;
            }
        };
    }

    public static DefaultTableModel loadLatest(int top) throws SQLException {
        DefaultTableModel model = emptyModel();
        String sql = "SELECT TOP (?) id, event_time, actor, action_name, result_status FROM dbo.EventHistory ORDER BY id DESC";
        try (Connection con = DbConfig.open(); PreparedStatement ps = con.prepareStatement(sql)) {
            ps.setInt(1, top);
            try (ResultSet rs = ps.executeQuery()) {
                while (rs.next()) {
                    model.addRow(new Object[] {rs.getLong(1), rs.getTimestamp(2), rs.getString(3),
                            rs.getString(4), rs.getString(5)});
                }
            }
        }
        return model;
    }
}
