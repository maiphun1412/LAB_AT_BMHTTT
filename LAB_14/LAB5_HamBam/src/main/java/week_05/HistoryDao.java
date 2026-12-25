package week_05;

import java.security.cert.X509Certificate;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import javax.swing.table.DefaultTableModel;

public final class HistoryDao {

    private HistoryDao() {
    }

    public static void insertDigest(String algorithm, String inputType, String fileName, String hashValue) throws SQLException {
        String sql = "INSERT INTO dbo.HashHistory(Algorithm, InputType, FileName, HashValue) VALUES (?, ?, ?, ?)";
        try (Connection con = DbConfig.open(); PreparedStatement ps = con.prepareStatement(sql)) {
            ps.setString(1, algorithm);
            ps.setString(2, inputType);
            ps.setString(3, fileName);
            ps.setString(4, hashValue);
            ps.executeUpdate();
        }
    }

    public static String tryInsertDigest(String algorithm, String inputType, String fileName, String hashValue) {
        if (!DbConfig.isReady()) {
            return "(Chưa kết nối SQL Server - chưa lưu lịch sử)";
        }
        try {
            insertDigest(algorithm, inputType, fileName, hashValue);
            return "(Đã lưu lịch sử SQL Server)";
        } catch (SQLException ex) {
            return "(Lỗi lưu lịch sử: " + ex.getMessage() + ")";
        }
    }

    public static String tryInsertCertificate(X509Certificate cert) {
        if (!DbConfig.isReady()) {
            return "(Chưa kết nối SQL Server - chưa lưu lịch sử)";
        }
        String sql = "INSERT INTO dbo.CertificateHistory(SubjectDN, SerialHex, Sha256Fingerprint) VALUES (?, ?, ?)";
        try (Connection con = DbConfig.open(); PreparedStatement ps = con.prepareStatement(sql)) {
            ps.setString(1, cert.getSubjectX500Principal().getName());
            ps.setString(2, cert.getSerialNumber().toString(16).toUpperCase());
            ps.setString(3, HashUtil.toHex(java.security.MessageDigest.getInstance("SHA-256").digest(cert.getEncoded())));
            ps.executeUpdate();
            return "(Đã lưu thông tin chứng chỉ vào SQL Server)";
        } catch (Exception ex) {
            return "(Lỗi lưu lịch sử: " + ex.getMessage() + ")";
        }
    }

    public static DefaultTableModel emptyModel() {
        return new DefaultTableModel(new Object[] {"Id", "Thời gian", "Thuật toán", "Loại", "Tên tệp", "Giá trị băm"}, 0) {
            @Override
            public boolean isCellEditable(int row, int column) {
                return false;
            }
        };
    }

    public static DefaultTableModel loadLatest(int top) throws SQLException {
        DefaultTableModel model = emptyModel();
        String sql = "SELECT TOP (?) Id, CreatedAt, Algorithm, InputType, FileName, HashValue FROM dbo.HashHistory ORDER BY Id DESC";
        try (Connection con = DbConfig.open(); PreparedStatement ps = con.prepareStatement(sql)) {
            ps.setInt(1, top);
            try (ResultSet rs = ps.executeQuery()) {
                while (rs.next()) {
                    model.addRow(new Object[] {rs.getLong(1), rs.getTimestamp(2), rs.getString(3), rs.getString(4),
                            rs.getString(5), rs.getString(6).trim()});
                }
            }
        }
        return model;
    }
}
